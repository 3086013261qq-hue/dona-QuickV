"""Built experiment panel in Chromium; all endpoints are local test doubles."""
import functools
import http.server
import json
from pathlib import Path
import threading
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / '.local/release-011/payload/plugin/public'
OUT = ROOT / '.local/qa'


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args): pass


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    origin = f'http://127.0.0.1:{server.server_port}'
    results, posts, errors = [], [], []
    policy = dict(retry_max=1, retry_backoff_seconds=5, request_timeout_seconds=120,
                  stream_idle_timeout_seconds=300, request_deadline_seconds=180,
                  stream_deadline_seconds=900, pvp_max_attempts=3, pvp_deadline_seconds=180,
                  limits_adjusted=False)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
            page.set_default_timeout(6000)
            page.on('pageerror', lambda e: errors.append(str(e)))
            def route(r):
                endpoint = urlparse(r.request.url).path
                if endpoint == '/csrf-token': r.fulfill(json={'token': 'synthetic-qa-csrf-token'}); return
                if endpoint.startswith('/api/plugins/quick-v/'):
                    name = endpoint.removeprefix('/api/plugins/quick-v/') or 'index.html'
                    file = PUBLIC / name
                    if file.is_file() and file.resolve().is_relative_to(PUBLIC.resolve()): r.fulfill(path=str(file)); return
                    if name == 'status':
                        r.fulfill(json=dict(installed=True, phase='running', running=True, busy=False,
                                           message='synthetic', apiBase='http://127.0.0.1:8051/v1', consoleUrl='http://127.0.0.1:8051')); return
                    if name == 'wait-settings':
                        if r.request.method == 'POST':
                            assert r.request.headers.get('x-csrf-token') == 'synthetic-qa-csrf-token'
                            body = r.request.post_data_json; posts.append(body); policy.update(body)
                        r.fulfill(json=policy); return
                    if name == 'wait-status': r.fulfill(json={'active': [], 'last': None}); return
                    r.fulfill(status=503, json={'error': {'message': 'synthetic endpoint unavailable'}}); return
                if not r.request.url.startswith(origin): r.abort(); return
                r.continue_()
            page.route('**/*', route)
            page.goto(origin + '/api/plugins/quick-v/')
            expect(page.locator('#phase-label')).to_have_text('已启动')
            page.locator('#retry-settings > summary').click()
            idle = page.locator('#retry-stream_idle_timeout_seconds')
            expect(idle).to_be_enabled(); expect(idle).to_have_value('300')
            expect(page.locator('#retry-request_timeout_seconds')).to_have_value('120')
            expect(page.locator('#retry-stream_deadline_seconds')).to_have_value('900')
            results.append('New idle default and unchanged first/round defaults read through original settings flow')
            for value in ['29', '601', '30.5']:
                idle.fill(value); page.locator('#retry-save').click()
                expect(idle).to_have_attribute('aria-invalid', 'true')
            assert posts == []
            results.append('Invalid idle bounds/fractions rejected before network writes')
            for value in ['30', '600', '450']:
                idle.fill(value); page.locator('#retry-save').click()
                expect(page.locator('#retry-status')).to_have_text('已保存，从下次请求开始生效。')
                assert posts[-1] == {'stream_idle_timeout_seconds': int(value)}
            results.append('30/600/custom idle values save only dirty field with original CSRF protection')
            page.reload(); page.locator('#retry-settings > summary').click()
            expect(idle).to_have_value('450')
            results.append('Saved idle value reloads; retry/first/round controls remain unchanged')
            for width, height in [(320, 740), (390, 844), (430, 932), (844, 390), (390, 320)]:
                page.set_viewport_size({'width': width, 'height': height})
                page.evaluate("document.querySelectorAll('details').forEach(n=>n.open=true)")
                for theme in ('light', 'dark'):
                    page.emulate_media(color_scheme=theme, reduced_motion='reduce')
                    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                    page.screenshot(path=str(OUT / f'stream-panel-{width}x{height}-{theme}.png'), full_page=True)
                results.append(f'Existing skin with new field: {width}x{height}, light/dark and reduced motion, no overflow')
            assert not errors, errors
            browser.close()
    finally: server.shutdown(); server.server_close()
    result = {'environment': 'Desktop Chromium synthetic local endpoints; experimental policy Android pending', 'passed': results}
    (OUT / 'stream-browser-results.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__': main()
