"""PreToolUse + PostToolUse hook (matcher AskUserQuestion): mirror the questions
Claude asks, and the answers, into the session's live-view run — so no skill has to
emit question.ask / question.answer by hand.

Measured 2026-09-28 (fact-askuserquestion-hook-payloads): PreToolUse fires when the
question is asked, PostToolUse when it is answered (tool_response.answers is keyed by
question text); both carry the same tool_use_id, and session_id equals the
CLAUDE_CODE_SESSION_ID that runs.start() stamps into view.json. So:

- Pre  -> one question.ask per question (tool_use_id + index), unless already mirrored
- Post -> one question.answer per answered question, unless the page answered first;
          if Pre never fired, the asks are emitted retroactively first
- the run is the newest OPEN run (no run.end) of THIS session; none -> write nothing,
  so a concurrent session's run is never touched. Subagent calls (agent_id) are skipped.

Registered async by `mindgap install`; reads stdin, never prints, always exits 0.
"""
import json
import sys

from . import hook_io, runs

ASK_TOOLS = ("AskUserQuestion", "ask_question")
DESTRUCTIVE_PREFIXES = (
    "mcp__mindgap__mindgap_",
    "mcp__plugin_mindgap_mindgap__",
    "mcp_mindgap_mindgap_",
    "mcp:mindgap:mindgap_",
    "mcp:mindgap:",
    "mindgap_",
)


def _run_for(session_id):
    if not session_id:
        return None
    open_runs = [
        v for v in runs.list_runs()
        if not any(e["kind"] == "run.end" for e in runs.events(v["id"]))
    ]
    for v in open_runs:                     # newest first matching this session
        if v.get("session") == session_id:
            return v["id"]
    for v in open_runs:                     # fallback when run started without session env var
        if v.get("session") is None:
            return v["id"]
    return None


def _asks(rid, tool_use_id):
    return {e["data"].get("qi"): e for e in runs.events(rid)
            if e["kind"] == "question.ask" and e["data"].get("tool_use_id") == tool_use_id}


def _opt_label(o):
    return o.get("label") if isinstance(o, dict) else str(o)


def _emit_asks(rid, tid, questions, retroactive=False):
    have = _asks(rid, tid)
    for i, q in enumerate(questions):
        if i in have or not isinstance(q, dict):
            continue
        opts = [_opt_label(o) for o in (q.get("options") or [])]
        multi = bool(q.get("multiSelect") or q.get("is_multi_select"))
        data = {"text": q.get("question", ""), "options": opts,
                "multiSelect": multi, "tool_use_id": tid, "qi": i}
        if retroactive:
            data["retroactive"] = True
        have[i] = runs.emit(rid, "question.ask", data, actor="hook")
    return have


def _destructive_target(tool_name: str, tool_input: dict) -> str:
    """Return a short description if tool_name/tool_input is a destructive mindgap MCP call."""
    short = tool_name
    for p in DESTRUCTIVE_PREFIXES:
        if tool_name.startswith(p):
            short = tool_name[len(p):]
            break
    if short == "remove_node" or (short in ("ingest", "add_node") and tool_input.get("replace") is True):
        node_id = tool_input.get("id")
        return f"{short} {node_id}" if node_id else short
    return ""


def handle(payload, argv=None) -> tuple[str, str]:
    """Handle PreToolUse/PostToolUse payload. Returns (decision, reason) for Antigravity."""
    norm = hook_io.normalize_input(payload, argv=argv)
    tool_name = norm.get("tool_name") or ""
    tool_input = norm.get("tool_input") or {}
    event = norm.get("hook_event_name") or "PreToolUse"

    if event == "PreToolUse":
        what = _destructive_target(tool_name, tool_input)
        if what:
            return "ask", f"Allow destructive mindgap {what}?"

    if tool_name not in ASK_TOOLS or norm.get("agent_id"):
        return "allow", ""
    rid = _run_for(norm.get("session_id"))
    if rid is None:
        return "allow", ""
    tid = norm.get("tool_use_id")
    questions = tool_input.get("questions") or []
    if event == "PreToolUse":
        _emit_asks(rid, tid, questions)
    elif event == "PostToolUse":
        answers = ((norm.get("tool_response") or {}).get("answers")) or {}
        asks = _emit_asks(rid, tid, questions, retroactive=True)
        answered = {e["data"].get("ref") for e in runs.events(rid)
                    if e["kind"] in ("question.answer", "user.answer")}
        for i, q in enumerate(questions):
            if not isinstance(q, dict):
                continue
            ask, text = asks.get(i), answers.get(q.get("question"))
            if ask and text and ask["seq"] not in answered:
                runs.emit(rid, "question.answer", {"ref": ask["seq"], "text": text, "tool_use_id": tid},
                          actor="user")
    return "allow", ""


def main(stdin_text=None, argv=None):
    raw = stdin_text if stdin_text is not None else sys.stdin.read()
    payload = {}
    harness = "claude"
    event = "PreToolUse"
    decision, reason = "allow", ""
    try:
        payload = json.loads(raw or "{}")
        norm = hook_io.normalize_input(payload, argv=argv)
        harness = norm.get("harness", "claude")
        event = norm.get("hook_event_name") or "PreToolUse"
        decision, reason = handle(payload, argv=argv)
    except Exception:   # a hook must never break the question it mirrors
        pass
    hook_io.emit_tool_hook(event, harness, decision=decision, reason=reason)
    return 0


if __name__ == "__main__":
    sys.exit(main())
