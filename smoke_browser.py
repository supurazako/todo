"""Public HTTPS verification without production data changes or disclosure."""
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

keys = dict(line.split('=', 1) for line in Path('/home/sprzk/.config/chronos-todo/app.env').read_text().splitlines())
BASE = 'https://task.supurazako.com'


def open_menu(page):
    if page.locator('#menu').is_visible():
        page.locator('#menu').click()


def owner_login(page):
    open_menu(page)
    page.locator('#ownerLogin').click()
    page.locator('#key').fill(keys['TODO_OWNER_KEY'])
    page.locator('#loginForm button').click()
    page.locator('#addForm').wait_for(state='visible')


with sync_playwright() as p:
    browser = p.chromium.launch()
    for role in ['anonymous', 'owner']:
        context = browser.new_context(viewport={'width': 390, 'height': 844})
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))

        # TODO page
        response = page.goto(BASE + '/#todo')
        assert response.status == 200 and 'noindex' in response.headers['x-robots-tag']
        page.locator('#workspace').wait_for(state='visible')
        assert page.locator('#login').is_hidden()
        if role == 'owner':
            owner_login(page)
        expect(page.locator('#addForm')).to_be_visible() if role == 'owner' else expect(page.locator('#addForm')).to_be_hidden()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')

        if role == 'anonymous':
            for method, path in [('POST', '/api/todos'), ('PATCH', '/api/todos/1'), ('DELETE', '/api/todos/1'),
                                 ('POST', '/api/finance'), ('PUT', '/api/finance/1'), ('DELETE', '/api/finance/1'),
                                 ('POST', '/api/recurring'), ('DELETE', '/api/recurring/1'),
                                 ('POST', '/api/recurring/1/completion')]:
                status = page.evaluate(
                    "async ({method,path}) => (await fetch(path,{method,headers:{'Content-Type':'application/json'},body:JSON.stringify({})})).status",
                    {'method': method, 'path': path})
                assert status == 401, (method, path, status)

        # Daily page
        page.goto(BASE + '/#daily')
        page.locator('#dailyView').wait_for(state='visible')
        expect(page.locator('#dailyCount')).to_be_attached()
        expect(page.locator('#dailyForm')).to_be_visible() if role == 'owner' else expect(page.locator('#dailyForm')).to_be_hidden()
        if role != 'owner':
            assert page.locator('#dailyList input').count() == 0
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')

        # Finance page
        page.goto(BASE + '/#finance')
        expect(page.locator('#income')).not_to_have_text('—')
        expect(page.locator('#newEntry')).to_be_visible() if role == 'owner' else expect(page.locator('#newEntry')).to_be_hidden()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')

        # Books page
        page.goto(BASE + '/#books')
        page.locator('#booksView').wait_for(state='visible')
        expect(page.locator('#bookCount')).to_contain_text('冊')
        assert page.locator('#books button').count() == 0
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')

        # Logout gate (owner) and desktop layout
        if role == 'owner':
            open_menu(page)
            page.locator('#logout').click()
            expect(page.locator('#addForm')).to_be_hidden()
            page.wait_for_timeout(1000)
            assert page.evaluate("async()=> (await (await fetch('/api/todos')).json()).role") == 'viewer'
        page.set_viewport_size({'width': 1440, 'height': 1000})
        page.goto(BASE + '/#todo')
        page.locator('#workspace').wait_for(state='visible')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert not errors, errors
        print(f'{role}: public read on all pages, role gates, mobile/desktop layout PASS')
        context.close()
    browser.close()
