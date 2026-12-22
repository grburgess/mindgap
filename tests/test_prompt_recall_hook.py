import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = str(Path(__file__).resolve().parents[1])
sys.path.insert(0, REPO)

from mindgap import db  # noqa: E402
from mindgap import prompt_recall_hook as prh  # noqa: E402
from mindgap.prompt_recall_hook import prompt_tokens  # noqa: E402


class PromptRecallHookTest(unittest.TestCase):
    """SessionStart recall only knows the folder, and ranks by recency: a closed
    decision with 49 newer folder matches never reaches the session (bench,
    2026-09-24). This hook ranks by the words of the PROMPT instead."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "home"
        self.home.mkdir()
        (self.home / "capture.json").write_text(json.dumps({"enabled": True}))
        conn = db.connect(self.home / "mindgap.db")
        db.upsert_node(conn, {"id": "decision-widget-cache-program-closed",
                              "title": "DECISION: the WIDGET cache program is closed by measurement",
                              "type": "decision", "tags": ["widget", "cache-layer"],
                              "body": "a perfect cache buys only 1%"})
        # newer, matches only ONE prompt word: must rank below the two-word hit
        for i in range(8):
            db.upsert_node(conn, {"id": f"widget-note-{i}", "title": f"WIDGET note {i}",
                                  "type": "finding", "tags": ["widget"], "body": "x"})
        db.upsert_node(conn, {"id": "learning-oow-gt-inflates-deficit",
                              "title": "Out-of-window GT inflates the FN deficit",
                              "type": "learning", "tags": ["global-learning"],
                              "body": "uncropped GT"})
        conn.close()
        self.env = dict(os.environ, PYTHONPATH=REPO, MINDGAP_HOME=str(self.home))
        self.env.pop("MINDGAP_DB", None)

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, hook_input):
        return subprocess.run(
            [sys.executable, "-m", "mindgap.prompt_recall_hook"],
            input=json.dumps(hook_input), capture_output=True, text=True,
            env=self.env, timeout=15)

    def test_prompt_words_outrank_recency(self):
        proc = self._run({"cwd": "/tmp/widget_app", "session_id": "S1",
                          "prompt": "Should we add a cache layer to WIDGET?"})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = [l for l in proc.stdout.splitlines() if l.startswith("- ")]
        self.assertTrue(lines, proc.stdout)
        self.assertIn("decision-widget-cache-program-closed", lines[0])

    def test_stems_match_across_inflections(self):
        proc = self._run({"cwd": "/tmp/other_app", "session_id": "S2",
                          "prompt": "Why is the deficit inflated here?"})
        self.assertIn("learning-oow-gt-inflates-deficit", proc.stdout)

    def test_single_word_hits_do_not_flood(self):
        # one shared word with a two-content-word prompt is not enough
        proc = self._run({"cwd": "/tmp/x", "session_id": "S3",
                          "prompt": "widget deployment schedule"})
        self.assertNotIn("widget-note-", proc.stdout)

    def test_fires_activity_with_its_own_actor(self):
        self._run({"cwd": "/tmp/widget_app", "session_id": "S4",
                   "prompt": "cache layer for widget"})
        evt = json.loads((self.home / "activity.jsonl").read_text().splitlines()[-1])
        # distinct from "recall:<sid>" so usage_hook never double-credits it
        self.assertEqual(evt["actor"], "prompt-recall:S4")

    def test_one_content_word_prompt_prints_nothing(self):
        # a single shared word is noise, never recall
        proc = self._run({"cwd": "/tmp/x", "session_id": "S7", "prompt": "widget"})
        self.assertEqual(proc.stdout, "")

    def test_no_match_prints_nothing(self):
        proc = self._run({"cwd": "/tmp/x", "session_id": "S5", "prompt": "hello there"})
        self.assertEqual(proc.stdout, "")

    def test_disabled_prints_nothing(self):
        (self.home / "capture.json").write_text(json.dumps(
            {"enabled": True, "recall": {"enabled": True, "prompt": False}}))
        proc = self._run({"cwd": "/tmp/widget_app", "session_id": "S6",
                          "prompt": "cache layer for widget"})
        self.assertEqual(proc.stdout, "")

    def test_garbage_stdin_exits_zero(self):
        proc = subprocess.run([sys.executable, "-m", "mindgap.prompt_recall_hook"],
                              input="nope", capture_output=True, text=True,
                              env=self.env, timeout=15)
        self.assertEqual((proc.returncode, proc.stdout), (0, ""))

    def test_main_uses_bm25_arm(self):
        # rank() orders by field-weighted score: a 2-word title hit on a decision
        # (2+2+1=5.0) beats a 3-word tag-only hit (1.5*3=4.5). rank_bm25 orders by
        # words hit first, so the 3-word node wins. With max_prompt=1 the hook's
        # single line shows which arm main() used (frozen rule, 24-query A/B).
        conn = db.connect(self.home / "mindgap.db")
        db.upsert_node(conn, {"id": "decision-ocelot-quokka", "type": "decision",
                              "title": "Ocelot quokka ruling", "tags": [], "body": "x"})
        db.upsert_node(conn, {"id": "note-z1", "type": "finding", "title": "Unrelated",
                              "tags": ["ocelot", "quokka", "wombat"], "body": "x"})
        prompt = "ocelot quokka wombat"
        self.assertEqual(prh.rank(conn, prompt, "", 1)[0]["id"], "decision-ocelot-quokka")
        self.assertEqual(prh.rank_bm25(conn, prompt, "", 1)[0]["id"], "note-z1")
        conn.close()
        (self.home / "capture.json").write_text(json.dumps(
            {"enabled": True, "recall": {"enabled": True, "prompt": True, "max_prompt": 1}}))
        proc = self._run({"cwd": "/tmp/x", "session_id": "S8", "prompt": prompt})
        lines = [l for l in proc.stdout.splitlines() if l.startswith("- ")]
        self.assertEqual(len(lines), 1, proc.stdout)
        self.assertIn("note-z1", lines[0])

    def test_prompt_tokens(self):
        self.assertEqual(prompt_tokens("Should we add a cache layer to WIDGET?"),
                         ["cache", "layer", "widget"])

    def test_urls_contribute_no_tokens(self):
        # a pasted link is an address, not the subject: its host/path words
        # ("claude", "blog", "via") matched unrelated nodes (2026-12-09)
        self.assertEqual(
            prompt_tokens("summarize https://claude.dev/blog/agent-harnesses/?via=daily please"),
            ["summarize"])

    def test_read_is_a_stopword(self):
        self.assertNotIn("read", prompt_tokens("read the widget cache notes"))

    def test_url_and_instruction_verb_do_not_recall_unrelated_node(self):
        # repro of 2026-12-09: matched only on "read" + "claude" (from the URL),
        # the latter hitting a path inside a status tag
        conn = db.connect(self.home / "mindgap.db")
        db.upsert_node(conn, {"id": "gl-character-takes", "title": "Animate a character from the original face",
                              "type": "learning",
                              "tags": ["global-learning", "status:promoted→~/.claude/skills/read/fix-log.md"],
                              "body": "x"})
        conn.close()
        proc = self._run({"cwd": "/tmp/elsewhere", "session_id": "S1",
                          "prompt": "read this article on harnesses https://claude.dev/blog/x"})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("gl-character-takes", proc.stdout)

    def test_id_type_prefix_is_not_a_topic_word(self):
        # 2026-12-09: "make sure the new system is installed" recalled
        # system-ha-lcars-ui on "system" (its type, repeated as the id prefix)
        # plus "installed" in its title
        conn = db.connect(self.home / "mindgap.db")
        db.upsert_node(conn, {"id": "system-ha-lcars-ui", "title": "LCARS UI layer (installed 2026-08-03)",
                              "type": "system", "tags": ["home-assistant", "system"], "body": "x"})
        db.upsert_node(conn, {"id": "concept-install-system-design", "title": "Install system design",
                              "type": "concept", "tags": [], "body": "x"})
        conn.close()
        proc = self._run({"cwd": "/tmp/elsewhere", "session_id": "S1",
                          "prompt": "make sure the new system is installed"})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("system-ha-lcars-ui", proc.stdout)
        # positive control: "system" in a TITLE still counts
        self.assertIn("concept-install-system-design", proc.stdout)

    def test_capture_nodes_are_not_recalled(self):
        # 2026-12-22: session captures (one per reply, untagged, chatty) were 5 of 6
        # prompt-recall hits in a diffuse_muse session; they crowd out real nodes
        conn = db.connect(self.home / "mindgap.db")
        db.upsert_node(conn, {"id": "capture-t1", "title": "Widget cache layer buttons moved",
                              "type": "capture", "body": "widget cache layer"})
        conn.close()
        proc = self._run({"cwd": "/tmp/widget_app", "session_id": "S1",
                          "prompt": "Should we add a cache layer to WIDGET?"})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("capture-t1", proc.stdout)
        self.assertIn("decision-widget-cache-program-closed", proc.stdout)

    def test_antigravity_pre_invocation_emits_ephemeral_message(self):
        proc = self._run({
            "conversationId": "conv-99",
            "workspacePaths": ["/tmp/widget_app"],
            "hookEventName": "PreInvocation",
            "lastUserInput": "Should we add a cache layer to WIDGET?",
        })
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertIn("injectSteps", out)
        msg = out["injectSteps"][0]["ephemeralMessage"]
        self.assertIn("decision-widget-cache-program-closed", msg)
        evt = json.loads((self.home / "activity.jsonl").read_text().splitlines()[-1])
        self.assertEqual(evt["actor"], "prompt-recall:conv-99")

    def test_antigravity_no_match_emits_empty_json_object(self):
        proc = self._run({
            "conversationId": "conv-100",
            "workspacePaths": ["/tmp/x"],
            "hookEventName": "PreInvocation",
            "lastUserInput": "hello there",
        })
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout), {})


if __name__ == "__main__":
    unittest.main()
