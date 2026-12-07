"""Browser integration checks against a temporary local server.

Run: python prototype/tests/browser_smoke.py
Uses installed Chrome on macOS or a Playwright Chromium installation elsewhere.
No connection to the user's normal browser profile is made.
"""
from datetime import date, timedelta
import functools
import json
import os
import threading
import unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = ROOT / 'prototype/tests/artifacts'
DEMO_COUNT = len(json.loads((ROOT / 'data/v1/histories/person-09.json').read_text()))


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(QuietHandler, directory=str(ROOT / 'prototype')))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f'http://127.0.0.1:{cls.server.server_port}'
        cls.pw = sync_playwright().start()
        chrome = Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
        executable = os.environ.get('BROWSER_EXECUTABLE') or (str(chrome) if chrome.exists() else None)
        cls.browser = cls.pw.chromium.launch(headless=True, executable_path=executable)
        ARTIFACTS.mkdir(exist_ok=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close(); cls.pw.stop(); cls.server.shutdown(); cls.server.server_close()

    def setUp(self):
        self.context = self.browser.new_context(viewport={'width': 1440, 'height': 1100}, reduced_motion='reduce')
        self.page = self.context.new_page()
        self.errors = []
        self.page.on('pageerror', lambda error: self.errors.append(str(error)))

    def tearDown(self):
        self.context.close()
        self.assertEqual(self.errors, [], 'Unexpected JavaScript error')

    def load(self, query=''):
        self.page.goto(self.url + '/' + query)
        self.page.wait_for_function('st.history !== null && !st.loading')

    def topic_group(self):
        return self.page.locator('#list-topic .card.topic').first

    def test_comparison_and_independent_dismiss_undo(self):
        self.load()
        expect(self.page.locator('#clock')).to_contain_text(f'{DEMO_COUNT} of {DEMO_COUNT}')
        expect(self.page.locator('#topic-summary')).to_contain_text(f'{DEMO_COUNT} notifications')
        expect(self.page.locator('#topic-summary')).to_contain_text('0 dismissed')
        before = self.page.evaluate('cards("app").map(c => c.list.map(n => n.id))')
        group = self.topic_group()
        group.locator('.head').click()
        group.get_by_role('button', name='Dismiss all').click()
        self.assertEqual(before, self.page.evaluate('cards("app").map(c => c.list.map(n => n.id))'))
        visible = self.page.evaluate('cards("topic").flatMap(c => c.list).length')
        self.assertLess(visible, DEMO_COUNT)
        expect(self.page.locator('#topic-summary')).to_contain_text(f'{DEMO_COUNT - visible} dismissed')
        expect(self.page.locator('#app-summary')).to_contain_text('0 dismissed')
        self.page.get_by_role('button', name='Undo', exact=True).click()
        self.assertEqual(self.page.evaluate('cards("topic").flatMap(c => c.list).length'), DEMO_COUNT)

    def test_flags_independent_and_keyboard_focus_retained(self):
        self.load()
        group = self.topic_group()
        head = group.locator('.head')
        head.focus(); self.page.keyboard.press('Enter')
        self.assertEqual(self.page.evaluate('document.activeElement.dataset.act'), 'open')
        flag = group.get_by_role('button', name='Flag', exact=True).first
        flag.click()
        self.assertEqual(self.page.evaluate('[...st.flagged].filter(k => k.startsWith("app|")).length'), 0)
        self.assertEqual(self.page.evaluate('document.activeElement.dataset.act'), 'flag')
        expect(group.get_by_role('button', name='Flagged', exact=True)).to_have_attribute('aria-pressed', 'true')

    def test_cross_app_example_keeps_all_original_notifications(self):
        self.load()
        self.page.locator('#example').click()
        opened = self.page.locator('#list-topic .card.topic .head[aria-expanded="true"]')
        self.assertGreater(opened.count(), 0)
        self.assertGreater(self.page.locator('#list-app .head[aria-expanded="true"]').count(), 0)
        for pane in ['app', 'topic']:
            self.assertEqual(self.page.evaluate('(pane) => cards(pane).flatMap(c => c.list).length', pane), DEMO_COUNT)
        self.page.locator('#comparison').screenshot(path=str(ARTIFACTS / 'cross-app-example.png'))

    def test_explain_detach_restore_and_regroup(self):
        self.load()
        group = self.topic_group(); group.locator('.head').click()
        group.get_by_role('button', name='Why grouped?', exact=True).click()
        expect(group.locator('.why')).to_contain_text('automatic grouping time')
        move = group.get_by_role('button', name='Not related').first
        item_id = move.get_attribute('data-id')
        move.click()
        self.assertTrue(self.page.evaluate('(id) => st.moved.has(id)', item_id))
        solo = self.page.locator(f'[data-k="topic|solo:{item_id}"]')
        solo.click()
        self.page.get_by_role('button', name='Restore original group', exact=True).click()
        self.assertFalse(self.page.evaluate('(id) => st.moved.has(id)', item_id))
        self.page.locator(f'[data-act="regroup"][data-id="{item_id}"]').click()
        expect(self.page.locator('#move-dialog')).to_be_visible()
        self.page.get_by_role('button', name='Move here').click()
        self.assertTrue(self.page.evaluate('(id) => !!st.overrides[id]', item_id))
        self.assertEqual(self.page.evaluate('cards("topic").flatMap(c => c.list).length'), DEMO_COUNT)
        self.page.get_by_role('button', name='Undo', exact=True).click()
        self.assertFalse(self.page.evaluate('(id) => !!st.overrides[id]', item_id))

    def test_replay_reset_speed_and_all_days(self):
        self.load('?speed=not-a-number')
        self.assertEqual(self.page.evaluate('st.speed'), 10)
        self.page.get_by_role('button', name='Reset history').click()
        expect(self.page.locator('#clock')).to_contain_text(f'0 of {DEMO_COUNT}')
        self.page.locator('#speed').select_option('3')
        self.page.locator('#play').click()
        self.page.wait_for_function('st.shown > 0')
        self.page.locator('#play').click()
        self.assertIsNone(self.page.evaluate('st.timer'))
        self.page.locator('#showall').click()
        for d in self.page.evaluate('st.index.histories.map(d => d.history_id)'):
            self.page.locator('#history').select_option(d)
            self.page.wait_for_function('(history) => st.history.history_id === history && !st.loading', arg=d)
            self.assertEqual(self.page.evaluate('cards("topic").flatMap(c => c.list).length'), self.page.evaluate('st.items.length'))

    def test_study_recovery_task_timing_and_log_download(self):
        self.load('?mode=study&cond=topic&history=person-09&pid=TEST01&show=all')
        self.assertEqual(self.page.locator('.phone').count(), 1)
        self.page.locator('#taskLabel').fill('lookup 1')
        self.page.locator('#taskStart').click()
        self.topic_group().locator('.head').click()
        self.topic_group().get_by_role('button', name='Flag', exact=True).first.click()
        session = self.page.evaluate('st.session')
        previous = self.page.evaluate('st.log.length')
        self.page.reload(); self.page.wait_for_function('st.history !== null && !st.loading')
        self.assertEqual(session, self.page.evaluate('st.session'))
        self.assertGreater(self.page.evaluate('st.log.length'), previous)
        self.assertEqual(self.page.evaluate('st.flagged.size'), 1)
        self.page.locator('#taskEnd').click()
        end = self.page.evaluate('st.log.findLast(e => e.act === "task_end")')
        self.assertGreater(end['duration_ms'], 0)
        self.assertEqual(len(end['flagged']), 1)
        with self.page.expect_download() as info:
            self.page.locator('#download').click()
        download = info.value
        file = ARTIFACTS / download.suggested_filename
        download.save_as(file)
        log = json.loads(file.read_text())
        self.assertEqual(log['schema_version'], 2)
        self.assertEqual(log['events'][-1]['act'], 'download')
        self.page.goto(self.url + '/?mode=study&cond=app&history=person-10&pid=TEST01&show=all')
        self.page.wait_for_function('st.history !== null && !st.loading')
        self.assertNotEqual(session, self.page.evaluate('st.session'))
        self.assertEqual(self.page.evaluate('st.flagged.size'), 0)

    def test_failed_day_load_keeps_previous_day_and_recovers(self):
        self.load()
        self.page.route('**/data/person-10.json', lambda route: route.fulfill(status=503, body='unavailable'))
        self.page.locator('#history').select_option('person-10')
        expect(self.page.locator('#load-status')).to_contain_text('503')
        self.assertEqual(self.page.locator('#history').input_value(), 'person-09')
        self.assertEqual(self.page.evaluate('st.history.history_id'), 'person-09')
        self.page.unroute('**/data/person-10.json')
        self.page.locator('#history').select_option('person-10')
        self.page.wait_for_function('st.history.history_id === "person-10" && !st.loading')

    def test_missing_index_has_actionable_error(self):
        self.page.route('**/data/index.json', lambda route: route.fulfill(status=404))
        self.page.goto(self.url)
        expect(self.page.locator('#load-status')).to_contain_text('Could not load the dataset')
        expect(self.page.locator('#play')).to_be_disabled()

    def test_storage_unavailable_and_html_safely_highlighted(self):
        self.page.add_init_script('Storage.prototype.setItem = function(){throw new Error("blocked")};')
        self.load()
        expect(self.page.locator('#storage-status')).to_contain_text('storage unavailable')
        actual = self.page.evaluate('highlight("<img src=x onerror=alert(1)> & amp", ["amp", "img"])')
        self.assertNotIn('<img', actual)
        self.assertIn('&amp;', actual)

    def test_stale_load_does_not_replace_latest_selection(self):
        self.load()
        self.page.evaluate('async () => { const a = loadHistory("person-10"); const b = loadHistory("person-09"); await Promise.all([a,b]); }')
        self.assertEqual(self.page.evaluate('st.history.history_id'), 'person-09')

    def test_shared_reference_is_visible_in_group_explanation(self):
        self.load('?history=person-42')
        self.page.evaluate('''() => {
            const group = cards("topic").find(c => c.list.some(n => (n.semantic.why?.references || []).includes("n81")));
            if (!group) throw new Error("Expected the N81 reference group");
            const key = "topic|" + group.k;
            st.open.add(key); st.why.add(key); render();
        }''')
        expect(self.page.locator('#list-topic .why')).to_contain_text('Reference: n81')

    def test_multiday_replay_uses_elapsed_time(self):
        self.load('?history=person-46')
        minutes = self.page.evaluate('st.items.map(n => n.min)')
        self.assertEqual(minutes, sorted(minutes))
        self.assertGreater(max(minutes), 1440)
        self.assertIn('Day 2', self.page.locator('#clock').inner_text())
        first_date = date.fromisoformat(self.page.evaluate('st.history.date'))
        second_date = (first_date + timedelta(days=1)).strftime('%A, %b %-d')
        expect(self.page.locator('#screen-topic .date')).to_have_text(second_date)
        expect(self.page.locator('#persona')).to_contain_text(second_date)
        self.page.locator('#restart').click()
        expect(self.page.locator('#screen-topic .date')).to_have_text(first_date.strftime('%A, %b %-d'))
        self.page.evaluate('reset(); st.sim = 1440; tick();')
        self.assertTrue(self.page.evaluate('st.items.slice(0, st.shown).every(n => n.min <= st.sim)'))
        self.assertTrue(self.page.evaluate('st.items.slice(st.shown).every(n => n.min > st.sim)'))
        expect(self.page.locator('#screen-topic .date')).to_have_text(second_date)
        self.page.evaluate('tick()')  # No arrival: the clock must still keep the correct date.
        expect(self.page.locator('#screen-topic .date')).to_have_text(second_date)

    def test_desktop_and_mobile_layout(self):
        self.load('?history=person-09')
        self.page.screenshot(path=str(ARTIFACTS / 'desktop.png'), full_page=True)
        for width in [390, 320]:
            self.page.set_viewport_size({'width': width, 'height': 844})
            self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
        self.page.set_viewport_size({'width': 390, 'height': 844})
        self.page.screenshot(path=str(ARTIFACTS / 'mobile.png'), full_page=True)
        self.page.goto(self.url + '/?mode=study&cond=topic&pid=MOBILE&show=all')
        self.page.wait_for_function('st.history !== null && !st.loading')
        expect(self.page.locator('.bar')).not_to_be_visible()
        self.page.locator('.stime').click(click_count=3, delay=80)
        expect(self.page.locator('.bar')).to_be_visible()


if __name__ == '__main__':
    unittest.main(verbosity=2)
