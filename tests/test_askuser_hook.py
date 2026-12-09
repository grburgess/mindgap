import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = str(Path(__file__).resolve().parents[1])
sys.path.insert(0, REPO)

from mindgap import runs  # noqa: E402


class AskUserHookTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "home"
        self.home.mkdir()
        self.env = dict(os.environ, PYTHONPATH=REPO, MINDGAP_HOME=str(self.home))

    def tearDown(self):
        self.tmp.cleanup()

    def _run(self, hook_input, post=False):
        cmd = [sys.executable, "-m", "mindgap.askuser_hook"]
        if post:
            cmd.append("--post")
        return subprocess.run(cmd, input=json.dumps(hook_input),
                              capture_output=True, text=True, env=self.env, timeout=15)

    def test_claude_askuserquestion_pre_and_post(self):
        env_s1 = dict(os.environ, MINDGAP_HOME=str(self.home), CLAUDE_CODE_SESSION_ID="S1")
        env_s1.pop("MINDGAP_SESSION_ID", None)
        env_s1.pop("ANTIGRAVITY_CONVERSATION_ID", None)
        with mock.patch.dict(os.environ, env_s1, clear=True):
            rid = runs.start("loop-system", "Test Run")

        pre = self._run({
            "session_id": "S1",
            "tool_name": "AskUserQuestion",
            "tool_use_id": "tu-1",
            "tool_input": {
                "questions": [{
                    "question": "Which option?",
                    "header": "Choice",
                    "multiSelect": False,
                    "options": [{"label": "A", "description": "Option A"},
                                {"label": "B", "description": "Option B"}],
                }]
            },
        })
        self.assertEqual(pre.returncode, 0, pre.stderr)
        self.assertEqual(pre.stdout, "")

        post = self._run({
            "session_id": "S1",
            "tool_name": "AskUserQuestion",
            "tool_use_id": "tu-1",
            "tool_input": {
                "questions": [{"question": "Which option?"}]
            },
            "tool_response": {"answers": {"Which option?": "A"}},
        }, post=True)
        self.assertEqual(post.returncode, 0, post.stderr)

        with mock.patch.dict(os.environ, {"MINDGAP_HOME": str(self.home)}):
            evts = runs.events(rid)
        kinds = [e["kind"] for e in evts]
        self.assertIn("question.ask", kinds)
        self.assertIn("question.answer", kinds)

    def test_antigravity_ask_question_pre_and_post_with_session_fallback(self):
        # Start run with no session env var (tests fallback to open run with session=None)
        env_clean = dict(os.environ, MINDGAP_HOME=str(self.home))
        env_clean.pop("MINDGAP_SESSION_ID", None)
        env_clean.pop("ANTIGRAVITY_CONVERSATION_ID", None)
        env_clean.pop("CLAUDE_CODE_SESSION_ID", None)
        with mock.patch.dict(os.environ, env_clean, clear=True):
            rid = runs.start("deep-research", "AGY Run")

        pre = self._run({
            "conversationId": "conv-77",
            "hookEventName": "PreToolUse",
            "toolName": "ask_question",
            "toolCallId": "tc-9",
            "toolInput": {
                "questions": [{
                    "question": "Pick scope?",
                    "is_multi_select": True,
                    "options": ["(Recommended) Fast", "Thorough"],
                }]
            },
        })
        self.assertEqual(pre.returncode, 0, pre.stderr)
        self.assertEqual(json.loads(pre.stdout), {"decision": "allow"})

        post = self._run({
            "conversationId": "conv-77",
            "hookEventName": "PostToolUse",
            "toolName": "ask_question",
            "toolCallId": "tc-9",
            "toolInput": {
                "questions": [{"question": "Pick scope?"}]
            },
            "toolResponse": {"answers": {"Pick scope?": "Thorough"}},
        }, post=True)
        self.assertEqual(post.returncode, 0, post.stderr)
        self.assertEqual(json.loads(post.stdout), {})

        with mock.patch.dict(os.environ, {"MINDGAP_HOME": str(self.home)}):
            evts = runs.events(rid)
        ask_evts = [e for e in evts if e["kind"] == "question.ask"]
        ans_evts = [e for e in evts if e["kind"] == "question.answer"]
        self.assertEqual(len(ask_evts), 1)
        self.assertTrue(ask_evts[0]["data"]["multiSelect"])
        self.assertEqual(ask_evts[0]["data"]["options"][0], "(Recommended) Fast")
        self.assertEqual(len(ans_evts), 1)
        self.assertEqual(ans_evts[0]["data"]["text"], "Thorough")

    def test_antigravity_destructive_mcp_guard(self):
        pre_rm = self._run({
            "conversationId": "conv-88",
            "hookEventName": "PreToolUse",
            "toolName": "mcp:mindgap:mindgap_remove_node",
            "toolCallId": "tc-rm",
            "toolInput": {"id": "some-node"},
        })
        self.assertEqual(pre_rm.returncode, 0)
        out = json.loads(pre_rm.stdout)
        self.assertEqual(out["decision"], "ask")

        pre_replace = self._run({
            "conversationId": "conv-88",
            "hookEventName": "PreToolUse",
            "toolName": "mcp:mindgap:mindgap_ingest",
            "toolCallId": "tc-rep",
            "toolInput": {"nodes": [], "replace": True},
        })
        self.assertEqual(pre_replace.returncode, 0)
        self.assertEqual(json.loads(pre_replace.stdout)["decision"], "ask")

        pre_safe = self._run({
            "conversationId": "conv-88",
            "hookEventName": "PreToolUse",
            "toolName": "mcp:mindgap:mindgap_ingest",
            "toolCallId": "tc-safe",
            "toolInput": {"nodes": [], "replace": False},
        })
        self.assertEqual(pre_safe.returncode, 0)
        self.assertEqual(json.loads(pre_safe.stdout)["decision"], "allow")


if __name__ == "__main__":
    unittest.main()
