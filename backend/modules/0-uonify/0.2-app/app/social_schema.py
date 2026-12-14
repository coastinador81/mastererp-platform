"""Tablas de las redes sociales creadas por la propia API si aún no existen.

La migración 158 (SQL idéntico en /mnt/project-files/publicar/ y, cuando se publique, en mastererp-database) es
la vía normal. Mientras el puente de database no la lleve, la API crea estas tablas la primera vez que se usan,
como hace Estudio con sus piezas ocultas. Todo es IF NOT EXISTS: cuando llegue la 158, esto no cambia nada.
Todas caen en cascada desde users, así que la baja de cuenta las borra.
"""
import threading

DDL = """CREATE TABLE IF NOT EXISTS social_connections (
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    network text NOT NULL CONSTRAINT social_connections_network_check
        CHECK (network IN ('youtube', 'tiktok', 'facebook', 'instagram', 'threads', 'linkedin', 'x')),
    account_id text NOT NULL,
    account_name text NOT NULL DEFAULT '',
    access_encrypted text NOT NULL,
    refresh_encrypted text,
    expires_at timestamptz,
    private_only boolean NOT NULL DEFAULT false,
    status text NOT NULL DEFAULT 'connected' CONSTRAINT social_connections_status_check
        CHECK (status IN ('connected', 'reauthorize')),
    connected_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, network)
);

CREATE TABLE IF NOT EXISTS social_oauth_attempts (
    state_hash text PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    network text NOT NULL,
    session_hash text NOT NULL,
    browser_hash text NOT NULL,
    verifier_encrypted text NOT NULL,
    flow_status text NOT NULL DEFAULT 'pending' CONSTRAINT social_oauth_attempts_flow_check
        CHECK (flow_status IN ('pending', 'success', 'error')),
    error_code text,
    expires_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS social_oauth_attempts_user ON social_oauth_attempts (user_id, network);

CREATE TABLE IF NOT EXISTS social_publications (
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    network text NOT NULL,
    request_id uuid NOT NULL,
    source_kind text NOT NULL CONSTRAINT social_publications_source_check CHECK (source_kind IN ('estudio', 'drive')),
    source_id text NOT NULL,
    title text NOT NULL,
    caption text NOT NULL DEFAULT '',
    status text NOT NULL DEFAULT 'queued' CONSTRAINT social_publications_status_check
        CHECK (status IN ('queued', 'publishing', 'published', 'failed')),
    external_id text,
    url text,
    error_code text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (user_id, network, request_id)
);
"""

_ready: list = []  # bases ya preparadas en este proceso (una en producción)
_lock = threading.Lock()


def ensure_schema(database):
    if any(item is database for item in _ready):
        return
    with _lock:
        if any(item is database for item in _ready):
            return
        with database.connect() as connection:
            connection.execute("SELECT pg_advisory_xact_lock(hashtext('uonify_social_schema'))")
            for statement in filter(None, (part.strip() for part in DDL.split(';'))):
                connection.execute(statement)
        _ready.append(database)
