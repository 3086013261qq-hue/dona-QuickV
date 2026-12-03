"""Execute built policy/resumable code with synthetic upstreams, never a model.

Virtual-clock assertions use production seconds; real async timeout tests scale
those delays down. Unrelated application imports are isolated doubles.
"""
import ast
import asyncio
import importlib.util
import json
import subprocess
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
NEW = ROOT / '.local/release-011'
OLD = ROOT / '.local/release'
NS = types.SimpleNamespace


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Clock:
    def __init__(self): self.t = 0
    def __call__(self): return self.t


class Streams(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.modules = patch.dict(sys.modules, {
            'region_recent': NS(note_target=lambda *a: None),
            'dona_status': NS(limit=lambda *a, **k: None),
            'model_aliases': NS(routed_model_location=lambda m: (m, 'global')),
            'failure_status': NS(failure_details=lambda e: (getattr(e, 'code', None), 'http'),
                                 note_failure=lambda *a: None, note_retry_wait=lambda *a: None,
                                 note_running=lambda *a: None, finish_buffer=lambda *a: None,
                                 finish_exception=lambda *a: None),
            'logger': NS(stats=NS(add_retry=lambda: None)),
            'config': NS(DEFAULT_SETTINGS={'resumable_max_streams': 200, 'resumable_ttl_seconds': 1800,
                                          'resumable_enabled': True, 'fake_streaming': False}),
            'runtime_state': NS(app_state=NS(get_setting=lambda k, default=None: default)),
        })
        self.modules.start(); self.addCleanup(self.modules.stop)
        self.p = load('stream_policy_test', NEW / 'overlay/app/wait_policy.py')
        self.r = load('stream_resume_test', NEW / 'overlay/app/resumable.py')

    def budget(self, streaming=True, **settings):
        clock = Clock()
        budget = self.p.RequestBudget(streaming=streaming, policy={**self.p.DEFAULTS, **settings}, clock=clock)
        return budget, clock

    def content(self, text='synthetic'):
        return NS(candidates=[NS(content=NS(parts=[NS(text=text)]))])

    async def test_default_bounds_first_and_nonstream(self):
        self.assertEqual(self.p.effective_settings({})['stream_idle_timeout_seconds'], 300)
        for raw, wanted in [(29, 30), (601, 600), ('not-number', 300), (True, 300), (float('nan'), 300), (450, 450)]:
            self.assertEqual(self.p.effective_value('stream_idle_timeout_seconds', raw), wanted)
        self.assertEqual(self.p.DEFAULTS['request_timeout_seconds'], 120)
        self.assertEqual(self.p.DEFAULTS['stream_deadline_seconds'], 900)
        self.assertEqual(self.p.BOUNDS['retry_max'], (0, 2))
        self.assertEqual(self.p.DEFAULTS['retry_max'], 1)
        for streaming in (True, False):
            budget, clock = self.budget(streaming)
            seen = []
            async def wait(a, timeout): seen.append(timeout); return await a
            with patch.object(self.p.asyncio, 'wait_for', wait): await budget.wait(asyncio.sleep(0))
            self.assertEqual(seen, [120])

    async def test_sdk_content_resets_idle_heartbeat_does_not(self):
        budget, clock = self.budget(); seen = []
        async def gen():
            clock.t = 10; yield self.content()
            clock.t = 60; yield NS(candidates=[])
            clock.t = 80; yield self.content()
        async def start(**kw): return gen()
        async def wait(a, timeout): seen.append(timeout); return await a
        with patch.object(self.p.asyncio, 'wait_for', wait):
            chunks = [x async for x in self.p.timed_stream(NS(aio=NS(models=NS(generate_content_stream=start))), 'mock', [], {}, budget)]
        self.assertEqual(len(chunks), 3)
        self.assertEqual(seen[:5], [120, 120, 300, 250, 300])

    async def test_cookie_content_and_thought_resets_idle_only(self):
        budget, clock = self.budget(); seen = []
        async def gen():
            clock.t = 10; yield 'data: {"choices":[{"delta":{"reasoning_content":"synthetic"}}]}\n\n'
            clock.t = 60; yield 'data: {"id":"chatcmpl-keepalive","choices":[]}\n\n'
            clock.t = 80; yield 'data: {"choices":[{"delta":{"content":"synthetic"}}]}\n\n'
        async def start(*a, **kw): return NS(body_iterator=gen())
        async def wait(a, timeout): seen.append(timeout); return await a
        with patch.object(self.p.asyncio, 'wait_for', wait):
            reply = await self.p.BudgetedCookieUpstream(NS(execute_once=start), budget).execute_once(None, None)
            chunks = [x async for x in reply.body_iterator]
        self.assertEqual(len(chunks), 3)
        self.assertEqual(seen[:5], [120, 120, 300, 250, 300])

    async def test_round_cap_and_first_progress_budget(self):
        budget, clock = self.budget(); clock.t = 170
        self.assertEqual(budget.remaining(), 10)  # Pre-output 180s shared retry budget unchanged.
        budget.report_progress(); self.assertEqual(budget.remaining(), 730)
        clock.t = 850; seen = []
        async def wait(a, timeout): seen.append(timeout); return await a
        with patch.object(self.p.asyncio, 'wait_for', wait): await budget.wait(asyncio.sleep(0), idle_deadline=1150)
        self.assertEqual(seen, [50])

    async def test_real_async_gap_longer_than_first_limit_succeeds_and_closes(self):
        # Real asyncio timers: gap > first timeout and < new idle timeout.
        settings = {**self.p.DEFAULTS, 'request_timeout_seconds': .08,
                    'stream_idle_timeout_seconds': .5, 'request_deadline_seconds': .8, 'stream_deadline_seconds': 1.5}
        budget = self.p.RequestBudget(streaming=True, policy=settings)
        closed, calls = [], []
        async def gen():
            try:
                yield self.content('first')
                await asyncio.sleep(.16)
                yield self.content('second')
            finally: closed.append(True)
        async def start(**kw): calls.append(1); return gen()
        chunks = [c async for c in self.p.timed_stream(NS(aio=NS(models=NS(generate_content_stream=start))), 'mock', [], {}, budget)]
        self.assertEqual(len(chunks), 2); self.assertEqual(calls, [1]); self.assertEqual(closed, [True])

    async def test_real_async_first_idle_and_round_timeouts_cancel_producer(self):
        for case in ('first', 'idle', 'round'):
            with self.subTest(case=case):
                settings = {**self.p.DEFAULTS, 'request_timeout_seconds': .05,
                            'stream_idle_timeout_seconds': .08, 'request_deadline_seconds': 1,
                            'stream_deadline_seconds': .07 if case == 'round' else 1}
                budget = self.p.RequestBudget(streaming=True, policy=settings); closed = []
                async def gen():
                    try:
                        if case != 'first': yield self.content()
                        await asyncio.Event().wait()
                    finally: closed.append(True)
                async def start(**kw): return gen()
                with self.assertRaises(self.p.WaitError) as error:
                    async for _ in self.p.timed_stream(NS(aio=NS(models=NS(generate_content_stream=start))), 'mock', [], {}, budget): pass
                self.assertEqual(error.exception.code, 504); self.assertEqual(closed, [True])

    async def test_429_retry_after_max_two_extra_attempts(self):
        budget, clock = self.budget(False, retry_max=2); calls, sleeps = [], []
        async def fail(**kw):
            calls.append(clock.t); raise self.p.WaitError(429, 'synthetic rate limit', retryable=True, retry_after=7)
        async def sleep(seconds): sleeps.append(seconds); clock.t += seconds
        async def close(): pass
        client = NS(aio=NS(models=NS(generate_content=fail), aclose=close), close=lambda: None)
        with patch.object(self.p.asyncio, 'sleep', sleep):
            with self.assertRaises(self.p.WaitError) as error: await self.p.complete_call(client, 'mock', [], {}, budget=budget)
        self.assertEqual(error.exception.code, 429); self.assertEqual(calls, [0, 7, 14]); self.assertEqual(sleeps, [7, 7])
        budget, clock = self.budget(False, retry_max=2); budget.start_attempt(); clock.t = 175
        with self.assertRaises(self.p.WaitError) as error: budget.retry_delay(self.p.WaitError(429, 'mock', retryable=True, retry_after=7))
        self.assertEqual(error.exception.code, 429)  # Retry-After exceeding budget never sends another call.

    async def test_explicit_task_cancellation_closes_stream_without_retry(self):
        budget, clock = self.budget(); entered = asyncio.Event(); closed = []; calls = []
        async def gen():
            try:
                yield self.content()
                entered.set(); await asyncio.Event().wait()
            finally: closed.append(True)
        async def start(**kw): calls.append(1); return gen()
        async def consume():
            async for _ in self.p.timed_stream(NS(aio=NS(models=NS(generate_content_stream=start))), 'mock', [], {}, budget): pass
        task = asyncio.create_task(consume()); await entered.wait(); task.cancel()
        with self.assertRaises(asyncio.CancelledError): await task
        self.assertEqual(closed, [True]); self.assertEqual(calls, [1])

    async def test_long_stream_reconnect_cursor_no_duplicate_producer_or_text(self):
        store = self.r.resumable_store; produced = []; release = asyncio.Event()
        buf, created = await store.create_if_absent('synthetic-long-stream')
        self.assertTrue(created)
        async def producer():
            produced.append(1)
            yield 'data: {"choices":[{"delta":{"content":"first"}}]}\n\n'
            await release.wait()
            for i in range(64):
                yield 'data: ' + json.dumps({'choices': [{'delta': {'content': f'{i}:' + 'x' * 8192}}]}) + '\n\n'
        pump = asyncio.create_task(self.r.pump_stream(buf, producer())); store.register_pump(buf.id, pump)
        reader = self.r.sse_from_buffer(buf)
        first = await reader.__anext__(); self.assertIn('id: 0\n', first); await reader.aclose()
        same, created = await store.create_if_absent(buf.id, resume_from=1, replace_delivered=True)
        self.assertIs(same, buf); self.assertFalse(created)
        release.set()
        rest = [frame async for frame in self.r.sse_from_buffer(same, start_seq=1)]
        await pump
        self.assertEqual(produced, [1]); self.assertEqual(len(rest), 65)
        self.assertNotIn('"first"', ''.join(rest))
        ids = [int(frame.split('\n', 1)[0].split(':', 1)[1]) for frame in [first, *rest]]
        self.assertEqual(ids, list(range(66))); self.assertGreater(buf.byte_size, 512 * 1024)

    async def test_cancel_buffer_pump_stops_pending_upstream_and_drops_only_owned_buffer(self):
        store = self.r.resumable_store; buf = await store.create('synthetic-cancel'); closed = []
        entered = asyncio.Event()
        async def producer():
            try: entered.set(); await asyncio.Event().wait(); yield ''
            finally: closed.append(True)
        task = asyncio.create_task(self.r.pump_stream(buf, producer())); store.register_pump(buf.id, task)
        await entered.wait(); await store.cancel_pump(buf.id, expected_buffer=buf)
        self.assertTrue(task.cancelled()); self.assertEqual(closed, [True]); self.assertEqual(buf.status_code, 499)
        self.assertIsNone(await store.get(buf.id))

    async def test_concurrent_reconnects_share_buffer_and_preserve_partial_error(self):
        store = self.r.resumable_store
        results = await asyncio.gather(*(store.create_if_absent('one-turn') for _ in range(12)))
        self.assertEqual(sum(created for _, created in results), 1)
        buf = results[0][0]
        await buf.append('data: synthetic partial\n\n', is_model_output=True)
        buf.saw_midstream_error = True; await buf.finish('error', status_code=504)
        same, created = await store.create_if_absent('one-turn', replace_delivered=True, resume_from=1)
        self.assertIs(same, buf); self.assertFalse(created)


class Preservation(unittest.TestCase):
    def test_experimental_installer_only_changes_release_and_preserves_runtime_references(self):
        def parse(file):
            source = file.read_text(encoding='utf-8')
            start = source.index('const RELEASE = ') + len('const RELEASE = ')
            release, length = json.JSONDecoder().raw_decode(source[start:])
            return source[:start] + source[start + length:], release
        raw, original = parse(ROOT / 'install-0.6.5.cjs')
        file = NEW / 'install-quick-v-0.6.5-dona-0.1.1.cjs'
        outside, built = parse(file)
        self.assertEqual(raw, outside)
        for key in ['apk', 'assets', 'runtimeSource', 'reuseCoreFiles', 'reuseLinks', 'baseUrl']:
            self.assertEqual(original[key], built[key], key)
        subprocess.run(['node', '--check', str(file)], check=True, capture_output=True)

    def test_only_reviewed_policy_files_change_from_accepted_beta2(self):
        allowed = {'app/config.py', 'app/wait_policy.py', 'app/main.py', 'app/http_options.py'}
        changed = set()
        for old in (OLD / 'overlay').rglob('*'):
            if old.is_file() and '__pycache__' not in old.parts:
                relative = old.relative_to(OLD / 'overlay').as_posix()
                if old.read_bytes() != (NEW / 'overlay' / relative).read_bytes(): changed.add(relative)
        self.assertEqual(changed, allowed)
        for relative in ['plugin/index.js', 'plugin/lib/setup.cjs', 'plugin/lib/supervisor.cjs', 'plugin/lib/launch.cjs',
                         'plugin/public/style.css', 'extension/index.js', 'extension/failure-client.js', 'extension/dona-bridge.js']:
            self.assertEqual((OLD / 'payload' / relative).read_bytes(), (NEW / 'payload' / relative).read_bytes(), relative)
        self.assertEqual((ROOT / 'frontend/broadcast/dona-broadcast.js').read_bytes().replace(b'\r\n', b'\n'), (ROOT / '.local/beta-011/dona-broadcast.js').read_bytes())

    def test_retry_and_cancellation_functions_are_unmodified(self):
        def functions(folder):
            tree = ast.parse((folder / 'overlay/app/wait_policy.py').read_text(encoding='utf-8'))
            return {n.name: ast.dump(n) for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        old, new = functions(OLD), functions(NEW)
        modified = {name for name in old if old[name] != new[name]}
        self.assertEqual(modified, {'wait', 'timed_stream', 'execute_once', 'stream'})
        for file in ['resumable.py', 'routes/chat_api.py', 'api_helpers.py', 'upstreams/cookie_proxy.py']:
            self.assertEqual((OLD / 'overlay/app' / file).read_bytes(), (NEW / 'overlay/app' / file).read_bytes(), file)

    def test_sdk_transport_does_not_undercut_900s_budget_or_enable_retries(self):
        tree = ast.parse((NEW / 'overlay/app/http_options.py').read_text(encoding='utf-8'))
        constant = next(n.value.value for n in tree.body if isinstance(n, ast.Assign) and n.targets[0].id == 'DEFAULT_TIMEOUT_MS')
        self.assertEqual(constant, 900_000)
        source = ast.unparse(tree)
        self.assertIn('HttpRetryOptions(attempts=1)', source)
        self.assertIn('read=600.0', source)
        for file in (NEW / 'overlay').rglob('*.py'): compile(file.read_bytes(), str(file), 'exec')


if __name__ == '__main__': unittest.main(verbosity=2)
