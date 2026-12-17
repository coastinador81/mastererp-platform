from pathlib import Path
from threading import Lock
import hashlib
import time
import psycopg
from psycopg.pq import TransactionStatus
from psycopg.rows import dict_row

# 17-12-2026 (pruebas de ai-dev): abrir una conexión cuesta ~80 ms de CPU en el servidor (scram-sha-256) y la
# consulta ~1 ms; con 2 núcleos, 12 lecturas a la vez salían en fila (0,5 → 3,7 s). La API reutiliza conexiones
# ya abiertas. Cada `with database.connect() as c` sigue siendo UNA transacción: al salir se confirma (o se
# deshace si hubo error) y la conexión vuelve limpia; si queda rota o a medias, se cierra y no se reutiliza.
IDLE_CHECK_SECONDS = 30
MAX_AGE_SECONDS = 600


class _Pooled:
    __slots__ = ('database', 'connection')

    def __init__(self, database):
        self.database = database
        self.connection = None

    def __enter__(self):
        self.connection = self.database._take()
        return self.connection

    def __exit__(self, kind, error, trace):
        connection, self.connection = self.connection, None
        reusable = True
        try:
            if connection.closed:
                reusable = False
            elif kind is None:
                connection.commit()
            else:
                connection.rollback()
        except Exception:
            reusable = False
            if kind is None:
                self.database._discard(connection)
                raise
        self.database._give_back(connection, reusable)
        return False


class Database:
    def __init__(self, config, pool_size=0):
        self.config = config
        self.pool_size = max(0, int(pool_size or 0))
        self._idle = []  # (conexión, abierta_en, devuelta_en)
        self._born = {}
        self._lock = Lock()

    def _open(self):
        return psycopg.connect(**self.config, row_factory=dict_row, connect_timeout=5)

    def connect(self):
        if not self.pool_size:
            return self._open()
        return _Pooled(self)

    def _take(self):
        now = time.monotonic()
        while True:
            with self._lock:
                item = self._idle.pop() if self._idle else None
            if item is None:
                connection = self._open()
                with self._lock:
                    self._born[id(connection)] = now
                return connection
            connection, born, returned = item
            if connection.closed or connection.broken or now - born > MAX_AGE_SECONDS:
                self._discard(connection)
                continue
            if now - returned > IDLE_CHECK_SECONDS:
                try:
                    connection.execute('SELECT 1')
                    connection.rollback()
                except psycopg.Error:
                    self._discard(connection)
                    continue
            return connection

    def _give_back(self, connection, reusable):
        clean = (reusable and not connection.closed and not connection.broken
                 and connection.info.transaction_status == TransactionStatus.IDLE)
        if clean:
            with self._lock:
                born = self._born.get(id(connection), time.monotonic())
                if len(self._idle) < self.pool_size:
                    self._idle.append((connection, born, time.monotonic()))
                    return
        self._discard(connection)

    def _discard(self, connection):
        with self._lock:
            self._born.pop(id(connection), None)
        try:
            connection.close()
        except Exception:
            pass

    def migrate(self):
        with self.connect() as connection:
            connection.execute('SELECT pg_advisory_xact_lock(71072026)')
            connection.execute('CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY, checksum text NOT NULL)')
            for path in sorted((Path(__file__).parent.parent / 'migrations').glob('*.sql')):
                sql = path.read_text()
                checksum = hashlib.sha256(sql.encode()).hexdigest()
                previous = connection.execute('SELECT checksum FROM schema_migrations WHERE name=%s', (path.name,)).fetchone()
                if previous:
                    if previous['checksum'] != checksum:
                        raise RuntimeError('Una migración aplicada ha cambiado')
                    continue
                connection.execute(sql)
                connection.execute('INSERT INTO schema_migrations VALUES (%s,%s)', (path.name, checksum))
