import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO = str(Path(__file__).resolve().parents[1])
sys.path.insert(0, REPO)

from mindgap import db  # noqa: E402
from mindgap.recall_hook import tokens_from_cwd  # noqa: E402


class RecallHookTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "home"
        self.home.mkdir()
        (self.home / "capture.json").write_text(json.dumps({"enabled": True}))
        conn = db.connect(self.home / "mindgap.db")
        db.upsert_node(conn, {"id": "loop-system", "title": "Loop System",
                              "type": "concept", "body": "maker/verifier loops"})
        db.upsert_node(conn, {"id": "gl-2026-07-01-tail-metric",
                              "title": "Perf gates need a tail metric",
                              "type": "learning", "tags": ["global-learning"],
                              "body": "medians hide bimodal stutter"})
        # body-only token hit: must NOT surface (body LIKE noise filter).
        db.upsert_node(conn, {"id": "tree-geometry", "title": "Tree geometry",
                              "type": "concept",
                              "body": "the loop over segments runs per branch"})
        conn.close()
        self.env = dict(os.environ, PYTHONPATH=REPO,
                        MINDGAP_HOME=str(self.home))
        self.env.pop("MINDGAP_DB", None)

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, hook_input, timeout=15):
        t0 = time.time()
        proc = subprocess.run(
            [sys.executable, "-m", "mindgap.recall_hook"],
            input=json.dumps(hook_input), capture_output=True, text=True,
            env=self.env, timeout=timeout)
        return proc, time.time() - t0

    def test_cwd_match_in_digest_unrelated_learning_only_counted(self):
        proc, dt = self._run({"cwd": "/tmp/loop-system", "session_id": "S1"})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("loop-system [concept]", proc.stdout)
        # an off-folder learning is a count + query, not a body (2026-12-09:
        # music-video learnings opened a mindgap-repo session)
        self.assertNotIn("gl-2026-07-01-tail-metric", proc.stdout)
        self.assertIn("1 cross-project learning", proc.stdout)
        self.assertIn("--tag global-learning", proc.stdout)
        self.assertIn("mindgap find", proc.stdout)
        self.assertNotIn("tree-geometry", proc.stdout)
        self.assertLess(dt, 10)

    def test_recall_fires_activity_feed(self):
        proc, _ = self._run({"cwd": "/tmp/loop-system", "session_id": "S8"})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        events = [json.loads(l) for l in
                  (self.home / "activity.jsonl").read_text().splitlines()]
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["kind"], "read")
        # Session-stamped so usage_hook can tell this digest from another
        # session's; a bare "recall" actor is what the staleness bug fed on.
        self.assertEqual(events[0]["actor"], "recall:S8")
        self.assertIn("loop-system", events[0]["ids"])
        # only what the session was shown counts as read
        self.assertNotIn("gl-2026-07-01-tail-metric", events[0]["ids"])

    def test_no_cwd_match_still_points_at_global_learnings(self):
        proc, _ = self._run({"cwd": "/tmp/zzz-unrelated", "session_id": "S2"})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("loop-system [concept]", proc.stdout)
        self.assertNotIn("gl-2026-07-01-tail-metric", proc.stdout)
        self.assertIn("1 cross-project learning", proc.stdout)

    def test_folder_relevant_global_learning_shown_in_full(self):
        conn = db.connect(self.home / "mindgap.db")
        db.upsert_node(conn, {"id": "gl-2026-08-01-perf-gates",
                              "title": "Perf gates on the render path",
                              "type": "learning", "tags": ["global-learning", "renderer"],
                              "body": "frame-time p99"})
        conn.close()
        proc, _ = self._run({"cwd": "/tmp/renderer", "session_id": "S9"})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("gl-2026-08-01-perf-gates [learning]", proc.stdout)
        self.assertNotIn("gl-2026-07-01-tail-metric", proc.stdout)
        self.assertIn("1 cross-project learning", proc.stdout)

    def test_capture_nodes_matching_the_folder_are_skipped(self):
        conn = db.connect(self.home / "mindgap.db")
        db.upsert_node(conn, {"id": "capture-loop-system-t9", "title": "loop-system session reply",
                              "type": "capture", "tags": ["loop-system"], "body": "x"})
        conn.close()
        proc, _ = self._run({"cwd": "/tmp/loop-system", "session_id": "S10"})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("loop-system [concept]", proc.stdout)
        self.assertNotIn("capture-loop-system-t9", proc.stdout)

    def test_disabled_prints_nothing(self):
        (self.home / "capture.json").write_text(
            json.dumps({"enabled": True, "recall": {"enabled": False}}))
        proc, _ = self._run({"cwd": "/tmp/loop-system", "session_id": "S3"})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "")

    def test_denylisted_dir_prints_nothing(self):
        (self.home / "capture.json").write_text(json.dumps(
            {"enabled": True, "denylist_dirs": ["/tmp/secrets"]}))
        proc, _ = self._run({"cwd": "/tmp/secrets/loop-system", "session_id": "S4"})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "")

    def test_missing_db_prints_nothing(self):
        (self.home / "mindgap.db").unlink()
        for suffix in ("-wal", "-shm"):
            p = Path(str(self.home / "mindgap.db") + suffix)
            if p.exists():
                p.unlink()
        proc, _ = self._run({"cwd": "/tmp/loop-system", "session_id": "S5"})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "")

    def test_missing_session_id_records_an_unstamped_actor(self):
        # No id to stamp -> stay bare rather than write "recall:". usage_hook
        # matches neither, so the session loses its bump but mis-credits no one.
        proc, _ = self._run({"cwd": "/tmp/loop-system"})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        events = [json.loads(l) for l in
                  (self.home / "activity.jsonl").read_text().splitlines()]
        self.assertEqual(events[0]["actor"], "recall")

    def test_garbage_stdin_exits_zero(self):
        proc = subprocess.run(
            [sys.executable, "-m", "mindgap.recall_hook"],
            input="not json", capture_output=True, text=True,
            env=self.env, timeout=15)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "")

    def test_tokens_from_cwd(self):
        self.assertEqual(tokens_from_cwd("/a/b/loop-system"),
                         ["loop-system", "loop", "system"])
        self.assertEqual(tokens_from_cwd("/a/b/src"), [])
        self.assertEqual(tokens_from_cwd(""), [])

    def test_antigravity_input_and_json_inject_steps_output(self):
        proc, _ = self._run({
            "conversationId": "conv-42",
            "workspacePaths": ["/tmp/loop-system"],
            "hookEventName": "SessionStart",
            "mode": "AGENT",
        })
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertIn("injectSteps", out)
        self.assertEqual(len(out["injectSteps"]), 1)
        sys_msg = out["injectSteps"][0]["systemMessage"]
        msg = sys_msg["systemMessage"] if isinstance(sys_msg, dict) else sys_msg
        self.assertIn("loop-system [concept]", msg)
        self.assertIn("1 cross-project learning", msg)
        events = [json.loads(l) for l in
                  (self.home / "activity.jsonl").read_text().splitlines()]
        self.assertEqual(events[-1]["actor"], "recall:conv-42")

    def test_antigravity_disabled_emits_empty_json_object(self):
        (self.home / "capture.json").write_text(
            json.dumps({"enabled": True, "recall": {"enabled": False}}))
        proc, _ = self._run({
            "conversationId": "conv-43",
            "workspacePaths": ["/tmp/loop-system"],
            "hookEventName": "SessionStart",
        })
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout), {})


if __name__ == "__main__":
    unittest.main()
