"""Dual-harness hook I/O adapter for Claude Code and Antigravity.

Claude Code hooks receive snake_case JSON on stdin ({session_id, cwd, prompt,
transcript_path, tool_name, tool_input, tool_response, hook_event_name}) and
read plain-text stdout for SessionStart / UserPromptSubmit (empty stdout for
PreToolUse / PostToolUse / SessionEnd).

Antigravity hooks receive camelCase protojson on stdin ({conversationId,
workspacePaths, lastUserInput, transcriptPath, toolCall: {name, args},
stepIdx, fullyIdle, terminationReason}) and require JSON on stdout:
- SessionStart:  {"injectSteps": [{"systemMessage": {"systemMessage": "..."}}]} or {}
- PreInvocation: {"injectSteps": [{"ephemeralMessage": "..."}]} or {}
- PreToolUse:    {"decision": "allow" | "ask" | "deny", "reason": "..."}
- PostToolUse:   {}
- Stop:          {} (any decision other than "continue" allows termination)
"""
import json
import sys

ANTIGRAVITY_KEYS = (
    "conversationId",
    "workspacePaths",
    "lastUserInput",
    "transcriptPath",
    "artifactDirectoryPath",
    "toolCall",
    "toolName",
    "toolInput",
    "hookEventName",
    "invocationNum",
    "terminationReason",
    "fullyIdle",
)


def detect_harness(payload: dict) -> str:
    """Return 'antigravity' when payload carries camelCase Antigravity keys, else 'claude'."""
    if not isinstance(payload, dict):
        return "claude"
    if any(k in payload for k in ANTIGRAVITY_KEYS):
        return "antigravity"
    return "claude"


def normalize_input(payload: dict, argv=None) -> dict:
    """Normalize a Claude Code or Antigravity hook stdin payload into a common dict."""
    if not isinstance(payload, dict):
        return {"harness": "claude"}
    harness = detect_harness(payload)
    out = dict(payload)
    out["harness"] = harness

    # Session / conversation ID
    out["session_id"] = payload.get("session_id") or payload.get("conversationId") or ""

    # Working directory
    cwd = payload.get("cwd") or ""
    if not cwd:
        wps = payload.get("workspacePaths")
        if isinstance(wps, list) and wps and isinstance(wps[0], str):
            cwd = wps[0]
    out["cwd"] = cwd

    # User prompt text
    out["prompt"] = payload.get("prompt") or payload.get("lastUserInput") or ""

    # Transcript path
    out["transcript_path"] = (
        payload.get("transcript_path") or payload.get("transcriptPath") or ""
    )

    # Tool call fields (supports Claude tool_name/tool_input, Antigravity toolCall.{name,args}, and camelCase toolName/toolInput)
    tc = payload.get("toolCall") if isinstance(payload.get("toolCall"), dict) else {}
    out["tool_name"] = (
        payload.get("tool_name")
        or payload.get("toolName")
        or tc.get("name")
        or ""
    )
    if isinstance(payload.get("tool_input"), dict):
        out["tool_input"] = payload["tool_input"]
    elif isinstance(payload.get("toolInput"), dict):
        out["tool_input"] = payload["toolInput"]
    elif isinstance(tc.get("args"), dict):
        out["tool_input"] = tc["args"]
    else:
        out["tool_input"] = {}

    if isinstance(payload.get("tool_response"), dict):
        out["tool_response"] = payload["tool_response"]
    elif isinstance(payload.get("toolResponse"), dict):
        out["tool_response"] = payload["toolResponse"]

    if "tool_use_id" not in out or not out["tool_use_id"]:
        if payload.get("toolCallId"):
            out["tool_use_id"] = str(payload["toolCallId"])
        elif "stepIdx" in payload:
            out["tool_use_id"] = f"step-{payload['stepIdx']}"
        else:
            out["tool_use_id"] = None

    # Hook event name inference
    if payload.get("hookEventName") and not out.get("hook_event_name"):
        out["hook_event_name"] = payload["hookEventName"]
    argv = argv if argv is not None else sys.argv[1:]
    if not out.get("hook_event_name"):
        if "--post" in argv or "error" in payload or "tool_response" in payload or "toolResponse" in payload:
            out["hook_event_name"] = "PostToolUse"
        elif tc or "--pre" in argv:
            out["hook_event_name"] = "PreToolUse"

    return out


def emit_session_start(digest: str, harness: str) -> None:
    """Print SessionStart hook output for the active harness."""
    if harness == "antigravity":
        if digest:
            print(json.dumps({
                "injectSteps": [
                    {"systemMessage": {"systemMessage": digest}}
                ]
            }))
        else:
            print("{}")
    elif digest:
        print(digest)


def emit_prompt_recall(digest: str, harness: str) -> None:
    """Print UserPromptSubmit / PreInvocation hook output for the active harness."""
    if harness == "antigravity":
        if digest:
            print(json.dumps({
                "injectSteps": [
                    {"ephemeralMessage": digest}
                ]
            }))
        else:
            print("{}")
    elif digest:
        print(digest)


def emit_tool_hook(event: str, harness: str, decision: str = "allow", reason: str = "") -> None:
    """Print PreToolUse / PostToolUse hook output for the active harness."""
    if harness != "antigravity":
        return
    if event == "PostToolUse":
        print("{}")
    else:
        res = {"decision": decision}
        if reason:
            res["reason"] = reason
        print(json.dumps(res))


def emit_stop(harness: str) -> None:
    """Print SessionEnd / Stop hook output for the active harness."""
    if harness == "antigravity":
        print("{}")


def should_run_stop(hook_input: dict) -> bool:
    """Return True if a SessionEnd / Stop hook should run (skips non-idle or canceled Antigravity stops)."""
    if hook_input.get("harness") != "antigravity":
        return True
    if not hook_input.get("fullyIdle", True):
        return False
    if hook_input.get("terminationReason") == "USER_CANCELED":
        return False
    return True
