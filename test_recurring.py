import pytest
from test_app import settings, client, login, ORIGIN


def add(client, **kw):
    payload = {'title': 'ストレッチ'}
    payload.update(kw)
    return client.post('/api/recurring', json=payload, headers=ORIGIN)


def test_daily_list_and_public_read(client):
    login(client)
    created = add(client, start_on='2026-11-27')
    assert created.status_code == 201
    ident = created.json['id']
    client.post('/api/logout', json={}, headers=ORIGIN)
    r = client.get('/api/recurring?date=2026-11-27')
    assert r.status_code == 200
    assert r.json['role'] == 'viewer' and r.json['completed'] == 0
    assert [(t['id'], t['interval_days'], t['completed']) for t in r.json['tasks']] == [(ident, 1, False)]
    # Before the start date the task is not scheduled.
    assert client.get('/api/recurring?date=2026-11-26').json['tasks'] == []


def test_intervals_drive_scheduling(client):
    login(client)
    two = add(client, title='2日ごと', interval_days=2, start_on='2026-11-27').json['id']
    week = add(client, title='毎週', interval_days=7, start_on='2026-11-27').json['id']
    def ids(day):
        return {t['id'] for t in client.get(f'/api/recurring?date={day}').json['tasks']}
    assert ids('2026-11-27') == {two, week}
    assert ids('2026-11-28') == set()
    assert ids('2026-11-29') == {two}
    assert ids('2026-12-04') == {week}
    assert ids('2027-11-27') == set()
    assert ids('2027-11-28') == {two}  # 366 days: divisible by 2, not by 7


def test_completion_is_per_date_and_reversible(client):
    login(client)
    ident = add(client, start_on='2026-11-27').json['id']
    today = {'date': '2026-11-27', 'completed': True}
    assert client.post(f'/api/recurring/{ident}/completion', json=today, headers=ORIGIN).status_code == 200
    r = client.get('/api/recurring?date=2026-11-27').json
    assert r['tasks'][0]['completed'] is True and r['completed'] == 1
    assert r['tasks'][0]['completions'] == 1
    # Same day twice is idempotent, not double counted.
    client.post(f'/api/recurring/{ident}/completion', json=today, headers=ORIGIN)
    assert client.get('/api/recurring?date=2026-11-27').json['tasks'][0]['completions'] == 1
    # Next day is unfinished again.
    assert client.get('/api/recurring?date=2026-11-28').json['tasks'][0]['completed'] is False
    # Undo.
    client.post(f'/api/recurring/{ident}/completion',
                json={'date': '2026-11-27', 'completed': False}, headers=ORIGIN)
    assert client.get('/api/recurring?date=2026-11-27').json['tasks'][0]['completed'] is False
    assert client.get('/api/recurring?date=2026-11-27').json['tasks'][0]['completions'] == 0


def test_completion_rejected_for_unscheduled_day_and_bad_input(client):
    login(client)
    ident = add(client, interval_days=2, start_on='2026-11-27').json['id']
    assert client.post(f'/api/recurring/{ident}/completion',
                       json={'date': '2026-11-28', 'completed': True}, headers=ORIGIN).status_code == 400
    assert client.post(f'/api/recurring/{ident}/completion',
                       json={'date': '2026-11-27'}, headers=ORIGIN).status_code == 400
    assert client.post(f'/api/recurring/{ident}/completion',
                       json={'date': '2026-11-27', 'completed': 'yes'}, headers=ORIGIN).status_code == 400
    assert client.post('/api/recurring/999/completion',
                       json={'date': '2026-11-27', 'completed': True}, headers=ORIGIN).status_code == 404


@pytest.mark.parametrize('payload', [
    {'title': ''}, {'title': 'x' * 501}, {'title': 'x', 'interval_days': 0},
    {'title': 'x', 'interval_days': 366}, {'title': 'x', 'interval_days': True},
    {'title': 'x', 'interval_days': '1'}, {'title': 'x', 'start_on': '2026-02-30'},
    {'title': 'x', 'start_on': '2026-1-1'}, {'title': 'x', 'extra': 1},
])
def test_validation(client, payload):
    login(client)
    assert client.post('/api/recurring', json=payload, headers=ORIGIN).status_code == 400


def test_update_and_delete(client):
    login(client)
    ident = add(client, start_on='2026-11-27').json['id']
    assert client.patch(f'/api/recurring/{ident}',
                        json={'title': '改名', 'interval_days': 3}, headers=ORIGIN).status_code == 200
    t = client.get('/api/recurring?date=2026-11-27').json['tasks'][0]
    assert t['title'] == '改名' and t['interval_days'] == 3
    assert client.get('/api/recurring?date=2026-11-30').json['tasks'][0]['id'] == ident
    client.post(f'/api/recurring/{ident}/completion',
               json={'date': '2026-11-27', 'completed': True}, headers=ORIGIN)
    assert client.delete(f'/api/recurring/{ident}', json={}, headers=ORIGIN).status_code == 200
    assert client.get('/api/recurring?date=2026-11-27').json['tasks'] == []
    assert client.patch(f'/api/recurring/{ident}', json={'title': 'x'}, headers=ORIGIN).status_code == 404
    assert client.delete(f'/api/recurring/{ident}', json={}, headers=ORIGIN).status_code == 404


def test_reader_and_public_cannot_write(client):
    login(client)
    ident = add(client, start_on='2026-11-27').json['id']
    login(client, 'viewer-key')
    for method, path, payload in [
        ('post', '/api/recurring', {'title': 'x'}),
        ('patch', f'/api/recurring/{ident}', {'title': 'x'}),
        ('delete', f'/api/recurring/{ident}', {}),
        ('post', f'/api/recurring/{ident}/completion', {'date': '2026-11-27', 'completed': True}),
    ]:
        assert getattr(client, method)(path, json=payload, headers=ORIGIN).status_code == 403
    client.post('/api/logout', json={}, headers=ORIGIN)
    assert client.post('/api/recurring', json={'title': 'x'}, headers=ORIGIN).status_code == 401
    assert client.delete(f'/api/recurring/{ident}', json={}, headers=ORIGIN).status_code == 401
    assert len(client.get('/api/recurring?date=2026-11-27').json['tasks']) == 1


def test_isolated_from_plain_todos(client):
    login(client)
    add(client, start_on='2026-11-27')
    assert client.get('/api/todos').json['todos'] == []
    assert len(client.get('/api/recurring?date=2026-11-27').json['tasks']) == 1
