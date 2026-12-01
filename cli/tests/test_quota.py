"""What this machine asks of Cesium ion: the ledger, the budget and the remembered yes.

Cesium ion counts each yes from GET /v1/assets/2275207/endpoint against the month's quota. Before
this ledger a cell cost three of them (preflight, claim, render) and the app's page asked once
every ten minutes for as long as it was open. These tests hold the counts down.
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock

from rutor import app, config
from rutor.errors import RutorError
from rutor.renderer import google, quota
from tests.test_google_render import DRAWING, TOKEN, _installed, _picture, _sheet

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


class _OwnHome(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._saved = os.environ.get("PIXELBYGGET_HOME")
        os.environ["PIXELBYGGET_HOME"] = self._tmp.name

    def tearDown(self) -> None:
        if self._saved is None:
            os.environ.pop("PIXELBYGGET_HOME", None)
        else:
            os.environ["PIXELBYGGET_HOME"] = self._saved
        self._tmp.cleanup()


class LedgerTests(_OwnHome):
    def test_an_empty_ledger_has_the_whole_month_left(self) -> None:
        found = quota.usage(NOW)
        self.assertTrue(found["estimate"])
        self.assertEqual(found["requests_month"], 0)
        self.assertEqual(found["left_month"], quota.DEFAULT_MONTHLY)
        self.assertIsNone(found["days_until_used_up"])
        self.assertIsNone(quota.warning(found))

    def test_today_and_the_month_are_counted_apart(self) -> None:
        quota.record("render", now=NOW - timedelta(days=3), endpoint=1, images=40, ms=40 * 3000)
        quota.record("check", now=NOW - timedelta(hours=1), endpoint=1)
        quota.record("render", now=NOW, endpoint=1, images=60, ms=60 * 2000, restarts=1)
        # Last month does not count.
        quota.record("render", now=NOW - timedelta(days=15), endpoint=7, images=7)
        found = quota.usage(NOW)
        self.assertEqual(found["requests_month"], 3)
        self.assertEqual(found["requests_today"], 2)
        self.assertEqual(found["checks_month"], 1)
        self.assertEqual(found["images_month"], 100)
        self.assertEqual(found["images_today"], 60)
        self.assertAlmostEqual(found["images_per_request"], 100 / 3)
        self.assertEqual(found["average_ms"], 2400)
        self.assertEqual(found["restarts_month"], 1)
        self.assertEqual(found["left_month"], quota.DEFAULT_MONTHLY - 3)

    def test_the_days_left_follow_the_pace_of_the_month(self) -> None:
        # 9.5 days into December, 950 requests: 100 a day, 50 left, half a day to go.
        quota.record("render", now=NOW - timedelta(days=1), endpoint=950, images=950)
        found = quota.usage(NOW)
        self.assertEqual(found["requests_per_day"], 100.0)
        self.assertEqual(found["days_until_used_up"], 0.5)
        self.assertFalse(found["lasts_the_month"])

    def test_warnings_at_50_75_90_and_95_percent(self) -> None:
        quota.set_budget(monthly=100)
        said = []
        for spent in (49, 1, 25, 15, 5):
            quota.record("render", now=NOW, endpoint=spent)
            said.append(quota.warning(quota.usage(NOW)))
        self.assertIsNone(said[0])
        self.assertIn("passed 50%", said[1] or "")
        self.assertIn("passed 75%", said[2] or "")
        self.assertIn("passed 90%", said[3] or "")
        self.assertIn("passed 95%", said[4] or "")
        self.assertIn("estimate", said[4] or "")

    def test_a_used_up_budget_refuses_before_anything_is_asked(self) -> None:
        quota.set_budget(monthly=2)
        quota.record("render", now=NOW, endpoint=2)
        with self.assertRaises(RutorError) as caught:
            quota.gate(now=NOW)
        self.assertEqual(caught.exception.code, 6)
        self.assertIn("Nothing was asked of Cesium ion", caught.exception.message)

    def test_a_daily_budget_is_kept_apart_from_the_month(self) -> None:
        quota.set_budget(monthly=1000, daily=3)
        quota.record("render", now=NOW - timedelta(days=1), endpoint=3)
        self.assertEqual(quota.gate(now=NOW), 3)
        quota.record("render", now=NOW, endpoint=3)
        with self.assertRaises(RutorError):
            quota.gate(now=NOW)
        quota.set_budget(clear_daily=True)
        self.assertEqual(quota.gate(now=NOW), 994)

    def test_a_broken_line_is_skipped_not_fatal(self) -> None:
        quota.record("render", now=NOW, endpoint=1, images=5)
        with quota.ledger_path().open("a", encoding="utf-8") as handle:
            handle.write("not json\n{\"at\": 3}\n")
        self.assertEqual(quota.usage(NOW)["images_month"], 5)

    def test_the_ledger_never_holds_the_token(self) -> None:
        quota.record("check", now=NOW, endpoint=1)
        quota.remember_yes("a.secret-token.c", now=NOW)
        for path in (quota.ledger_path(), quota.yes_path()):
            self.assertNotIn("secret-token", path.read_text(encoding="utf-8"))


class RememberedYesTests(_OwnHome):
    def test_a_working_token_is_asked_about_once_a_day(self) -> None:
        ask = Mock(return_value=(200, ""))
        env = {"CESIUM_ION_TOKEN": "a.b.c"}
        # preflight, claim, claim again, preflight: before the ledger each of these asked.
        for _ in range(4):
            self.assertIsNone(google.token_refused(env, ask))
        self.assertEqual(ask.call_count, 1)
        self.assertEqual(quota.usage()["checks_month"], 1)

    def test_a_day_old_yes_is_asked_again(self) -> None:
        quota.remember_yes("a.b.c", now=datetime.now(timezone.utc) - timedelta(hours=quota.YES_HOURS, minutes=1))
        ask = Mock(return_value=(200, ""))
        self.assertIsNone(google.token_refused({"CESIUM_ION_TOKEN": "a.b.c"}, ask))
        self.assertEqual(ask.call_count, 1)

    def test_another_token_is_asked_about(self) -> None:
        quota.remember_yes("a.b.c")
        ask = Mock(return_value=(401, "INVALID_TOKEN"))
        self.assertIn("refused the token", google.token_refused({"CESIUM_ION_TOKEN": "d.e.f"}, ask) or "")
        self.assertEqual(ask.call_count, 1)

    def test_a_refusal_ends_the_yes(self) -> None:
        quota.remember_yes("a.b.c")
        quota.forget_yes()
        ask = Mock(return_value=(403, ""))
        self.assertIn("did not let this token", google.token_refused({"CESIUM_ION_TOKEN": "a.b.c"}, ask) or "")
        self.assertFalse(quota.yes_fresh("a.b.c"))

    def test_a_used_up_quota_is_said_and_nothing_locked(self) -> None:
        with self.assertRaises(RutorError) as caught:
            google.token_refused({"CESIUM_ION_TOKEN": "a.b.c"}, Mock(return_value=(429, "")))
        self.assertEqual(caught.exception.code, 4)
        self.assertIn("quota is used up", caught.exception.message)

    def test_no_budget_left_asks_nobody(self) -> None:
        quota.set_budget(monthly=0)
        ask = Mock(return_value=(200, ""))
        with self.assertRaises(RutorError) as caught:
            google.token_refused({"CESIUM_ION_TOKEN": "a.b.c"}, ask)
        self.assertEqual(caught.exception.code, 6)
        ask.assert_not_called()


class AppPageTests(_OwnHome):
    """The page asks for the state every two seconds. Cesium ion was asked every ten minutes."""

    def test_an_hour_of_an_open_page_asks_cesium_once(self) -> None:
        config.write_cesium_token("a.b.c")
        clock = [0.0]
        builder = Mock()
        builder.job_state.return_value = {"phase": "idle"}
        known = app._Known(builder, clock=lambda: clock[0])
        asked: list[str] = []

        def ask(token: str) -> tuple[int, str]:
            asked.append(token)
            return 200, ""

        real = google._ask_ion
        google._ask_ion = ask  # type: ignore[assignment]
        try:
            for second in range(0, 3600, 2):
                clock[0] = float(second)
                self.assertTrue(known.cesium("google")["ok"])
        finally:
            google._ask_ion = real  # type: ignore[assignment]
        # Six an hour before: one for each time the ten-minute answer ran out.
        self.assertEqual(asked, ["a.b.c"])

    def test_the_page_has_a_word_for_a_used_up_quota(self) -> None:
        page = (Path(app.__file__).parent / "app_page" / "app.js").read_text(encoding="utf-8")
        self.assertIn("quota:", page)
        quota.set_budget(monthly=0)
        self.assertEqual(app.cesium("a.b.c", ask=Mock(return_value=(200, ""))), {"set": True, "ok": False, "problem": "quota"})
        self.assertEqual(app.cesium("x.y.z", ask=Mock(return_value=(429, ""))), {"set": True, "ok": False, "problem": "quota"})


class _JobsNode:
    """Stands in for node running render.mjs --jobs: one line per job, then the worker's counts."""

    def __init__(self, picture: bytes, fail: set[str] | None = None, code: int = 0) -> None:
        self.picture = picture
        self.fail = fail or set()
        self.code = code
        self.calls: list[list[str]] = []

    def __call__(self, argv: list[str], env: dict[str, str]) -> tuple[int, str, str]:
        del env
        self.calls.append(list(argv))
        if argv[1:] == ["--version"]:
            return 0, "v22.23.4\n", ""
        if "--camera" in argv:
            Path(argv[argv.index("--out") + 1]).write_bytes(self.picture)
            counts = {"endpoint": 1, "images": 1, "renderMs": 3000, "uptimeMs": 4000}
            return self.code, json.dumps({"cesium": "1.147.0", "tiles": 9, "counts": counts}) + "\n", ""
        jobs = json.loads(Path(argv[argv.index("--jobs") + 1]).read_text(encoding="utf-8"))
        lines = []
        for job in jobs:
            if job["id"] in self.fail:
                lines.append({"job": job["id"], "ok": False, "code": 4, "error": "the tiles did not finish loading"})
                continue
            Path(job["out"]).write_bytes(self.picture)
            lines.append({"job": job["id"], "ok": True, "ms": 2500, "cesium": "1.147.0", "tiles": 9})
        done = len(jobs) - len(self.fail)
        lines.append({"worker": {"endpoint": 1, "images": done, "failed": len(self.fail), "renderMs": 2500 * done}})
        return (4 if self.fail else 0), "\n".join(json.dumps(line) for line in lines) + "\n", ""


@unittest.skipUnless(DRAWING, "needs numpy and pillow")
class RenderLedgerTests(_OwnHome):
    def setUp(self) -> None:
        super().setUp()
        self.root = Path(self._tmp.name)
        self.renderer = _installed(self.root / "google-render")
        self.env = {"CESIUM_ION_TOKEN": TOKEN, "PATH": "/usr/bin"}

    def test_one_cell_is_counted_and_its_yes_kept(self) -> None:
        node = _JobsNode(_picture())
        out = self.root / "work" / "10_12.src.png"
        said = google.render_google(_sheet(), 10, 12, out, run=node, env=self.env, which=lambda _n: "/usr/bin/node", render_dir=self.renderer)
        self.assertNotIn("counts", said)
        argv = node.calls[-1]
        self.assertEqual(argv[argv.index("--max-sessions") + 1], str(quota.DEFAULT_MONTHLY))
        found = quota.usage()
        self.assertEqual((found["requests_month"], found["images_month"], found["runs_month"]), (1, 1, 1))
        # The render showed that ion says yes to this token: the claim after it asks nobody.
        ask = Mock(side_effect=AssertionError("asked"))
        self.assertIsNone(google.token_refused(self.env, ask))

    def test_many_cells_are_one_node_and_one_request(self) -> None:
        node = _JobsNode(_picture())
        cells = [(10, 12), (11, 12), (10, 13), (11, 13), (40, 30)]
        outs = [self.root / "work" / f"{c}_{r}.src.png" for c, r in cells]
        answers = google.render_google_many(
            _sheet(), cells, outs, run=node, env=self.env, which=lambda _n: "/usr/bin/node", render_dir=self.renderer
        )
        self.assertEqual(sum(1 for argv in node.calls if "--jobs" in argv), 1)
        self.assertTrue(all(isinstance(answer, dict) for answer in answers))
        self.assertTrue(all(out.is_file() for out in outs))
        self.assertFalse(any(out.with_name(out.stem + ".google.png").exists() for out in outs))
        found = quota.usage()
        self.assertEqual(found["requests_month"], 1)
        self.assertEqual(found["images_month"], 5)
        self.assertEqual(found["images_per_request"], 5.0)

    def test_a_cell_that_fails_does_not_take_the_others_with_it(self) -> None:
        node = _JobsNode(_picture(), fail={"11_12"})
        cells = [(10, 12), (11, 12)]
        outs = [self.root / "work" / f"{c}_{r}.src.png" for c, r in cells]
        answers = google.render_google_many(
            _sheet(), cells, outs, run=node, env=self.env, which=lambda _n: "/usr/bin/node", render_dir=self.renderer
        )
        self.assertIsInstance(answers[0], dict)
        self.assertIsInstance(answers[1], RutorError)
        self.assertEqual(answers[1].code, 4)  # type: ignore[union-attr]
        self.assertEqual(quota.usage()["failed_month"], 1)

    def test_no_budget_left_starts_no_render(self) -> None:
        quota.set_budget(monthly=0)
        node = _JobsNode(_picture())
        with self.assertRaises(RutorError) as caught:
            google.render_google(
                _sheet(), 10, 12, self.root / "w" / "10_12.src.png", run=node, env=self.env, which=lambda _n: "/usr/bin/node", render_dir=self.renderer
            )
        self.assertEqual(caught.exception.code, 6)
        self.assertFalse(any("render.mjs" in " ".join(argv) for argv in node.calls))

    def test_a_refused_token_ends_the_yes(self) -> None:
        quota.remember_yes(TOKEN)
        node = _JobsNode(_picture(), code=3)
        with self.assertRaises(RutorError):
            google.render_google(
                _sheet(), 10, 12, self.root / "w" / "10_12.src.png", run=node, env=self.env, which=lambda _n: "/usr/bin/node", render_dir=self.renderer
            )
        self.assertFalse(quota.yes_fresh(TOKEN))


class QuotaCommandTests(_OwnHome):
    def test_rutor_quota_prints_the_estimate_and_sets_the_budget(self) -> None:
        import contextlib
        import io

        from rutor.__main__ import main

        quota.record("render", endpoint=2, images=150)
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            self.assertEqual(main(["quota", "--monthly", "4", "--daily", "3"]), 0)
        text = printed.getvalue()
        self.assertIn("estimate", text)
        self.assertIn("quota: budget_month 4", text)
        self.assertIn("quota: budget_day 3", text)
        self.assertIn("quota: images_per_request 75.00", text)
        self.assertIn("warning: quota: about 50%", text)
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            self.assertEqual(main(["quota", "--json"]), 0)
        self.assertEqual(json.loads(printed.getvalue())["left_month"], 2)


if __name__ == "__main__":
    unittest.main()
