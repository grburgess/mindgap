import json
import tempfile
import time
import unittest
from pathlib import Path

from mindgap import capture


def cfg(**over):
    base = {"enabled": True, "domain": {"keywords": ["roof", "parcel"]},
            "denylist_dirs": [], "allowlist_dirs": [], "min_transcript_bytes": 10}
    base.update(over)
    return base


def user(text):
    return json.dumps({"type": "user", "message": {"role": "user", "content": text}})


def assistant(text):
    return json.dumps({"type": "assistant", "message": {
        "role": "assistant", "content": [{"type": "text", "text": text}]}})


class GateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tx = Path(self.tmp.name) / "transcript.jsonl"
        self.tx.write_text((user("how does the roof segmentation model work?") + "\n") * 5)

    def tearDown(self):
        self.tmp.cleanup()

    def test_keyword_hits(self):
        self.assertTrue(capture.keyword_hits("a ROOF here", ["roof"]))
        self.assertFalse(capture.keyword_hits("nothing", ["roof"]))

    def test_keyword_hits_whole_words_only(self):
        self.assertFalse(capture.keyword_hits("concatenate", ["cat"]))
        self.assertFalse(capture.keyword_hits("a proofreader", ["roof"]))
        self.assertTrue(capture.keyword_hits("Cat flap", ["cat"]))
        self.assertTrue(capture.keyword_hits("two roofs", ["roof"]))
        self.assertTrue(capture.keyword_hits("do remote sensing", ["remote sensing"]))

    def test_message_text_skips_hooks_tools_and_meta(self):
        lines = [
            json.dumps({"type": "attachment", "attachment": {"content": "mindgap recall roof"}}),
            json.dumps({"type": "user", "message": {"role": "user", "content": [
                {"type": "tool_result", "content": "roof parcel"}]}}),
            json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [
                {"type": "tool_use", "name": "Bash", "input": {"command": "grep roof"}}]}}),
            json.dumps({"type": "user", "isMeta": True, "message": {"role": "user", "content": "roof"}}),
            "not json roof",
            user("hello"), assistant("hi there"),
        ]
        text = capture.message_text("\n".join(lines))
        self.assertIn("hello", text); self.assertIn("hi there", text)
        self.assertNotIn("roof", text)

    def test_keywords_only_in_hook_output_do_not_pass(self):
        self.tx.write_text("\n".join([
            json.dumps({"type": "attachment", "attachment": {"content": "mindgap recall roof " * 50}}),
            user("fix my zsh prompt"), assistant("done")]))
        ok, why = capture.pregate(str(self.tx), self.tmp.name, cfg(), env={})
        self.assertFalse(ok); self.assertEqual(why, "no-domain-keywords")

    def test_assistant_text_counts(self):
        self.tx.write_text("\n".join([user("x" * 20), assistant("the parcel boundary")]))
        ok, why = capture.pregate(str(self.tx), self.tmp.name, cfg(), env={})
        self.assertTrue(ok, why)

    def test_pass_when_on_domain(self):
        ok, why = capture.pregate(str(self.tx), self.tmp.name, cfg(), env={})
        self.assertTrue(ok, why)

    def test_disabled(self):
        ok, why = capture.pregate(str(self.tx), self.tmp.name, cfg(enabled=False), env={})
        self.assertFalse(ok); self.assertEqual(why, "disabled")

    def test_self_capture_env(self):
        ok, why = capture.pregate(str(self.tx), self.tmp.name, cfg(),
                                  env={"MINDGAP_CAPTURE": "1"})
        self.assertFalse(ok); self.assertEqual(why, "self-capture-session")

    def test_denylist(self):
        ok, why = capture.pregate(str(self.tx), self.tmp.name,
                                  cfg(denylist_dirs=[self.tmp.name]), env={})
        self.assertFalse(ok); self.assertEqual(why, "denylisted-dir")

    def test_allowlist_excludes(self):
        ok, why = capture.pregate(str(self.tx), self.tmp.name,
                                  cfg(allowlist_dirs=["/somewhere/else"]), env={})
        self.assertFalse(ok); self.assertEqual(why, "not-in-allowlist")

    def test_missing_transcript(self):
        ok, why = capture.pregate(str(self.tx) + ".nope", self.tmp.name, cfg(), env={})
        self.assertFalse(ok); self.assertEqual(why, "no-transcript")

    def test_too_small(self):
        ok, why = capture.pregate(str(self.tx), self.tmp.name,
                                  cfg(min_transcript_bytes=10_000_000), env={})
        self.assertFalse(ok); self.assertEqual(why, "transcript-too-small")

    def test_no_keywords(self):
        ok, why = capture.pregate(str(self.tx), self.tmp.name,
                                  cfg(domain={"keywords": ["zzz"]}), env={})
        self.assertFalse(ok); self.assertEqual(why, "no-domain-keywords")

    def test_lock_acquire_release_and_staleness(self):
        lp = Path(self.tmp.name) / "capture.lock"
        self.assertTrue(capture.acquire_lock(lp, ttl_s=300))   # fresh acquire
        self.assertFalse(capture.acquire_lock(lp, ttl_s=300))  # held
        capture.release_lock(lp)
        self.assertTrue(capture.acquire_lock(lp, ttl_s=300))   # released
        # make it stale:
        import os
        old = time.time() - 999
        os.utime(lp, (old, old))
        self.assertTrue(capture.acquire_lock(lp, ttl_s=300))   # stale -> reclaim

    def test_antigravity_transcript_parses_user_and_planner_and_skips_recall(self):
        lines = [
            json.dumps({
                "step_index": 0,
                "source": "SYSTEM",
                "type": "SYSTEM_MESSAGE",
                "content": "## mindgap recall (auto, on by default)\n- roof-node [concept]: roof parcel",
            }),
            json.dumps({
                "step_index": 1,
                "source": "USER_EXPLICIT",
                "type": "USER_INPUT",
                "content": "Let us discuss the parcel boundary segmentation.",
            }),
            json.dumps({
                "step_index": 2,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "content": "The roof model handles parcel edges.",
                "tool_calls": [{"name": "run_command", "args": {"CommandLine": "echo ignored"}}],
            }),
        ]
        text = capture.message_text("\n".join(lines))
        self.assertIn("parcel boundary segmentation", text)
        self.assertIn("The roof model handles parcel edges", text)
        self.assertNotIn("mindgap recall", text)
        self.assertNotIn("roof-node", text)
        self.tx.write_text("\n".join(lines))
        ok, why = capture.pregate(str(self.tx), self.tmp.name, cfg(), env={})
        self.assertTrue(ok, why)


if __name__ == "__main__":
    unittest.main()
