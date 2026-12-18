"""Conexiones reutilizadas de la API (17-12-2026): una transacción por `with`, nada se arrastra a la siguiente."""
import psycopg
import pytest
from app import database_pool as database_module
from app.database import Database
from app.database_pool import PooledDatabase


def _pid(c):
    return c.execute('SELECT pg_backend_pid() AS pid').fetchone()['pid']


def test_without_pool_each_connect_is_a_new_connection(environment):
    config, _, _ = environment
    db = Database(config.database)
    with db.connect() as a:
        first = _pid(a)
    with db.connect() as b:
        assert _pid(b) != first


def test_pool_reuses_and_commits(environment):
    config, _, _ = environment
    db = PooledDatabase(config.database, pool_size=2)
    with db.connect() as c:
        first = _pid(c)
        c.execute('CREATE TABLE pool_probe (v int)')
        c.execute('INSERT INTO pool_probe VALUES (1)')
    with db.connect() as c:
        assert _pid(c) == first
        assert c.execute('SELECT count(*) AS n FROM pool_probe').fetchone()['n'] == 1


def test_error_rolls_back_and_connection_comes_back_clean(environment):
    config, _, _ = environment
    db = PooledDatabase(config.database, pool_size=2)
    with db.connect() as c:
        c.execute('CREATE TABLE pool_probe (v int)')
    with pytest.raises(RuntimeError):
        with db.connect() as c:
            c.execute('INSERT INTO pool_probe VALUES (1)')
            c.execute("SET LOCAL statement_timeout = '50ms'")
            raise RuntimeError('fallo')
    with db.connect() as c:
        assert c.execute('SELECT count(*) AS n FROM pool_probe').fetchone()['n'] == 0
        assert c.execute('SHOW statement_timeout').fetchone()['statement_timeout'] != '50ms'
    with pytest.raises(psycopg.errors.UndefinedTable):
        with db.connect() as c:
            c.execute('SELECT * FROM no_existe')
    with db.connect() as c:
        assert c.execute('SELECT 1 AS one').fetchone()['one'] == 1


def test_broken_or_closed_connection_is_not_reused(environment):
    config, _, _ = environment
    db = PooledDatabase(config.database, pool_size=2)
    with db.connect() as c:
        first = _pid(c)
    with Database(config.database).connect() as admin:
        admin.execute('SELECT pg_terminate_backend(%s)', (first,))
    db._idle[-1] = (db._idle[-1][0], db._idle[-1][1], db._idle[-1][2] - database_module.IDLE_CHECK_SECONDS - 1)
    with db.connect() as c:
        assert _pid(c) != first
    with pytest.raises(RuntimeError):
        with db.connect() as c:
            c.close()
            raise RuntimeError('cerrada a mano')
    assert all(not item[0].closed for item in db._idle)


def test_pool_keeps_at_most_pool_size_idle(environment):
    config, _, _ = environment
    db = PooledDatabase(config.database, pool_size=1)
    with db.connect() as a, db.connect() as b:
        assert _pid(a) != _pid(b)
    assert len(db._idle) == 1
    for item in db._idle:
        item[0].close()
