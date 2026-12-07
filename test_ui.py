"""Own-app widget smoke tests using synthetic sessions, no external UI control."""
import tkinter as tk
import unittest
from unittest.mock import patch

import test_engine
from app import App
from engine import display_date


class InterfaceTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_engine.SearchTests("test_roles_tool_filter_and_metadata")
        self.fixture.setUp()
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = App(self.root, self.fixture.index)
        self.cancel_timers()
        # Deterministic completion, exercising the same result dispatch path.
        self.app.worker = lambda kind, fn, token=None: self.app.events.put((kind, token, fn()))

    def cancel_timers(self):
        for timer in self.root.tk.call("after", "info"):
            self.root.after_cancel(timer)

    def tearDown(self):
        self.cancel_timers()
        self.root.destroy()
        self.fixture.tearDown()

    def test_selection_and_jump_to_late_message(self):
        messages = [("assistant", f"普通消息 {i}") for i in range(270)]
        messages[3] = ("user", "needle 第一处")
        messages[250] = ("assistant", "needle 最后面的独有命中")
        self.fixture.write_rollout(self.fixture.active, test_engine.B, messages)
        self.fixture.index.refresh()
        app = self.app
        app.show_results(self.fixture.index.search("needle"))
        app.select()
        app.poll()
        self.assertEqual(len(app.session_hits), 2)
        self.assertEqual(str(app.hit_choice.cget("state")), "readonly")
        app.hit_choice.current(1)
        app.jump_message_hit()
        app.poll()
        self.assertGreater(app.detail_offset, 200)
        self.assertIn("独有命中", app.text.get("1.0", "end"))
        self.assertTrue(app.hit_locations)
        app.move_message_hit(1)
        app.poll()
        self.assertEqual(app.hit_choice.current(), 0)
        self.assertEqual(app.detail_offset, 0)

    def test_empty_result_clears_hit_navigation(self):
        app = self.app
        app.show_results(self.fixture.index.search("alpha"))
        app.select()
        app.poll()
        self.assertTrue(app.session_hits)
        app.show_results(self.fixture.index.search("no-such-unique-keyword"))
        self.assertFalse(app.session_hits)
        self.assertIsNone(app.current)
        self.assertEqual(str(app.hit_choice.cget("state")), "disabled")
        self.assertFalse(app.text.get("1.0", "end").strip())

    def test_default_search_and_reset_use_recent_order(self):
        app = self.app
        self.assertEqual(app.sort.get(), "按最近更新")
        app.query.set("资金")
        app.run_search()
        app.poll()
        self.assertEqual(list(app.tree.get_children()), [test_engine.B, test_engine.A])

        newest = app.rows[test_engine.B]
        self.assertIn(display_date(newest["updated"]), app.tree.item(test_engine.B, "text"))
        app.sort.set("按相关度")
        app.reset_filters()
        app.poll()
        self.assertEqual(app.sort.get(), "按最近更新")
        self.assertEqual(list(app.tree.get_children()), [test_engine.B, test_engine.A])

    def test_cached_results_appear_before_background_refresh_and_then_update(self):
        app = self.app
        self.fixture.write_rollout(self.fixture.active, test_engine.B, [("user", "background-new-content")])
        pending = []
        immediate_worker = app.worker

        def hold_refresh(kind, fn, token=None):
            if kind == "refresh":
                self.assertTrue(app.rows, "Cached results must appear before refresh starts")
                pending.append((kind, fn, token))
            else:
                immediate_worker(kind, fn, token)

        app.worker = hold_refresh
        app.query.set("资金")
        app.startup()
        app.poll()
        self.assertTrue(app.auto_refresh.get())
        self.assertTrue(app.refreshing)
        self.assertEqual(list(app.tree.get_children()), [test_engine.B, test_engine.A])
        # Searching and the periodic timer remain usable while refresh is pending.
        app.query.set("background-new-content")
        app.run_search()
        app.poll()
        self.assertFalse(app.rows)
        app.tick()
        self.assertEqual(len(pending), 1)
        immediate_worker(*pending.pop())
        app.poll()
        self.assertFalse(app.refreshing)
        self.assertEqual(list(app.tree.get_children()), [test_engine.B])

    def test_exclude_archived_filter_keeps_unknown_and_reset_restores_all(self):
        app = self.app
        app.archive.set("排除已归档")
        app.run_search()
        app.poll()
        self.assertEqual(set(app.rows), {test_engine.B, "orphan-id"})
        app.archive.set("仅普通")
        app.run_search()
        app.poll()
        self.assertEqual(set(app.rows), {test_engine.B})
        app.reset_filters()
        app.poll()
        self.assertEqual(set(app.rows), {test_engine.A, test_engine.B, test_engine.C, test_engine.D, "orphan-id"})

    def test_unknown_status_explains_missing_metadata(self):
        app = self.app
        app.archive.set("状态未知")
        app.run_search()
        app.poll()
        app.select()
        app.poll()
        self.assertIn("没有对应记录", app.detail_info.get())

    def test_open_continuation_result_uses_real_chat_id(self):
        part = self.fixture.home / "sessions" / f"rollout-2026-10-30-{test_engine.B}_{test_engine.D}.jsonl"
        self.fixture.write_rollout(part, test_engine.B, [("user", "continued-chat-needle")])
        self.fixture.index.refresh()
        app = self.app
        app.show_results(self.fixture.index.search("continued-chat-needle"))
        app.select()
        app.poll()
        self.assertEqual(app.detail_title.get(), "活跃会话")
        with patch("app.os.startfile", create=True) as launch:
            app.open_codex()
            launch.assert_called_once_with("codex://threads/" + test_engine.B)

    def test_periodic_refresh_updates_new_content_and_can_be_disabled(self):
        app = self.app
        self.fixture.write_rollout(self.fixture.active, test_engine.B, [("user", "periodic-new-content")])
        app.query.set("periodic-new-content")
        app.auto_refresh.set(False)
        app.tick()
        app.run_search()
        app.poll()
        self.assertFalse(app.rows)
        app.auto_refresh.set(True)
        app.tick()
        app.poll()
        self.assertEqual(list(app.tree.get_children()), [test_engine.B])

    def test_periodic_refresh_waits_ten_minutes_after_completion(self):
        app = self.app
        app.last_refresh = 1000
        with patch("app.time.monotonic", return_value=1599), patch.object(app, "refresh") as refresh:
            app.tick()
            refresh.assert_not_called()
        with patch("app.time.monotonic", return_value=1600), patch.object(app, "refresh") as refresh:
            app.tick()
            refresh.assert_called_once()

    def test_first_startup_indexes_and_manual_refresh_finds_new_content(self):
        app = self.app
        with app.index.connect() as db:
            db.execute("DELETE FROM messages")
            db.execute("DELETE FROM sessions")
            db.execute("DELETE FROM cache_metadata")
        app.startup()
        app.poll()
        self.assertTrue(app.index.has_index())
        self.assertTrue(app.rows)
        self.fixture.write_rollout(self.fixture.active, test_engine.B, [("user", "fresh-startup-content")])
        app.query.set("fresh-startup-content")
        app.run_search()
        app.poll()
        self.assertFalse(app.rows)
        app.refresh()
        app.poll()
        self.assertEqual(list(app.tree.get_children()), [test_engine.B])


if __name__ == "__main__":
    unittest.main(verbosity=2)
