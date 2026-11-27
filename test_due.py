import pytest
from test_app import settings, client, login, ORIGIN

DUE = {'task': '期日つき', 'due_on': '2026-12-01'}

def test_owner_due_create_list_sort_and_clear(client, settings):
    login(client)
    a = client.post('/api/todos', json=DUE, headers=ORIGIN)
    assert a.status_code == 201
    ident = a.json['id']
    client.post('/api/todos', json={'task': '期日なし'}, headers=ORIGIN)
    client.post('/api/todos', json={'task': '早い期日', 'due_on': '2026-11-20'}, headers=ORIGIN)
    rows = client.get('/api/todos').json['todos']
    assert [r['task'] for r in rows] == ['早い期日', '期日つき', '期日なし']
    assert rows[0]['due_on'] == '2026-11-20' and rows[2]['due_on'] is None
    assert client.patch(f'/api/todos/{ident}', json={'due_on': '2026-12-31'}, headers=ORIGIN).status_code == 200
    assert [r['due_on'] for r in client.get('/api/todos').json['todos'] if r['id'] == ident] == ['2026-12-31']
    assert client.patch(f'/api/todos/{ident}', json={'due_on': None}, headers=ORIGIN).status_code == 200
    assert [r['due_on'] for r in client.get('/api/todos').json['todos'] if r['id'] == ident] == [None]
    assert client.patch(f'/api/todos/{ident}', json={'due_on': ''}, headers=ORIGIN).status_code == 200
    # Completing preserves the due date.
    client.post('/api/todos', json=DUE, headers=ORIGIN)
    target = [r for r in client.get('/api/todos').json['todos'] if r['task'] == '期日つき'][0]['id']
    client.patch(f'/api/todos/{target}', json={'status': 'completed'}, headers=ORIGIN)
    done = [r for r in client.get('/api/todos').json['todos'] if r['id'] == target][0]
    assert done['status'] == 'completed' and done['due_on'] == '2026-12-01'

@pytest.mark.parametrize('value', ['2026-02-30', '2026-2-3', '20261201', '2026-12-01T00:00:00', 'tomorrow', 20261201])
def test_due_validation(client, value):
    login(client)
    assert client.post('/api/todos', json={'task': 'x', 'due_on': value}, headers=ORIGIN).status_code == 400
    assert client.get('/api/todos').json['todos'] == []

def test_unknown_fields_rejected(client):
    login(client)
    assert client.post('/api/todos', json={'task': 'x', 'due': '2026-12-01'}, headers=ORIGIN).status_code == 400
    a = client.post('/api/todos', json={'task': 'x'}, headers=ORIGIN).json['id']
    assert client.patch(f'/api/todos/{a}', json={'due': '2026-12-01'}, headers=ORIGIN).status_code == 400

def test_public_cannot_set_due(client):
    login(client)
    ident = client.post('/api/todos', json=DUE, headers=ORIGIN).json['id']
    client.post('/api/logout', json={}, headers=ORIGIN)
    assert client.post('/api/todos', json=DUE, headers=ORIGIN).status_code == 401
    assert client.patch(f'/api/todos/{ident}', json={'due_on': '2026-12-02'}, headers=ORIGIN).status_code == 401
    mine = [r for r in client.get('/api/todos').json['todos'] if r['id'] == ident][0]
    assert mine['due_on'] == '2026-12-01'

def test_due_column_migrated(client, settings):
    import sqlite3
    with sqlite3.connect(settings['DATABASE']) as con:
        assert 'due_on' in {row[1] for row in con.execute('PRAGMA table_info(todo_items)')}
