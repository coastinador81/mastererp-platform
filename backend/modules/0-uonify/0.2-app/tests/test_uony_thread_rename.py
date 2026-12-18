"""Renombrar hilos (pruebas del dueño, 17-12-2026): PATCH /api/uony/threads/{id}, solo los del propio usuario."""
from conftest import client_for, login
from test_uony import ready


def test_rename_own_thread_and_never_another_users(environment):
    config, google, db = environment
    with client_for(config, google) as client:
        ready(client, google, db)
        with db.connect() as c:
            user = c.execute('SELECT id FROM users').fetchone()['id']
            c.execute("INSERT INTO uony_threads(user_id,id,title) VALUES(%s,'mi-hilo','Antes')", (user,))
        res = client.patch('/api/uony/threads/mi-hilo', json={'title': '  Vídeo   Kheled  '})
        assert res.status_code == 200 and res.json() == {'id': 'mi-hilo', 'title': 'Vídeo Kheled'}
        assert client.patch('/api/uony/threads/mi-hilo', json={'title': ''}).status_code in (400, 422)
        assert client.patch('/api/uony/threads/mi-hilo', json={'title': 'x', 'extra': 1}).status_code in (400, 422)
        assert client.patch('/api/uony/threads/no-existe', json={'title': 'Otro'}).status_code == 404
        assert client.patch('/api/uony/threads/mi-hilo', json={'title': 'X'}, headers={'Origin': 'null'}).status_code == 403
        google.subject = 'second'; google.email = 'second@example.test'; login(client, google)
        assert client.patch('/api/uony/threads/mi-hilo', json={'title': 'Robado'}).status_code in (403, 404)
        with db.connect() as c:
            assert c.execute("SELECT title FROM uony_threads WHERE id='mi-hilo'").fetchone()['title'] == 'Vídeo Kheled'
