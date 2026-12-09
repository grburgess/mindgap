"""mindgap CLI. See docs/superpowers/specs/2026-06-12-mindmap-design.md."""
import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from . import config, db, mine


def _url_entry(spec):
    # KIND=URL; label defaults to URL host + path tail.
    kind, _, url = spec.partition("=")
    p = urlparse(url)
    tail = p.path.rstrip("/").split("/")[-1]
    label = f"{p.netloc}/{tail}" if tail else p.netloc
    return {"label": label, "url": url, "kind": kind}


def _link_ends(link):
    # neighbors()/graph() links use source/target keys
    return link.get("source", link.get("src")), link.get("target", link.get("dst"))


def cmd_add(args):
    conn = db.connect()
    node = {"title": args.title, "created_by": args.by}
    if args.id:
        node["id"] = args.id
    if args.type:
        node["type"] = args.type
    if args.body_file:
        node["body"] = open(args.body_file).read()
    elif args.body is not None:
        node["body"] = args.body
    if args.tags:
        node["tags"] = [t.strip() for t in args.tags.split(",") if t.strip()]
    if args.url:
        node["urls"] = [_url_entry(u) for u in args.url]
    row = db.upsert_node(conn, node)
    conn.commit()
    print(row["id"])


def cmd_link(args):
    conn = db.connect()
    db.add_edge(conn, args.src, args.dst, rel=args.rel, weight=args.weight,
                created_by=args.by)
    conn.commit()
    print(f"{args.src} -{args.rel}-> {args.dst}")


def cmd_ingest(args):
    raw = sys.stdin.read() if args.file == "-" else open(args.file).read()
    payload = json.loads(raw)
    created_by = args.by or payload.get("created_by") or "manual"
    conn = db.connect()
    result = db.ingest(conn, payload, created_by)
    conn.commit()
    print(f"ingested {result['nodes']} nodes, {result['edges']} edges")


def cmd_find(args):
    conn = db.connect()
    rows = db.search(conn, q=args.query, type=args.type, tag=args.tag)
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        for r in rows:
            sup = f"\t[superseded by {', '.join(r['superseded_by'])}]" if r["superseded_by"] else ""
            print(f"{r['id']}\t{r['title']} [{r['type']}]{sup}")


def _node_or_die(conn, node_id):
    node = db.get_node(conn, node_id)
    if node is None:
        print(f"no such node: {node_id}", file=sys.stderr)
        sys.exit(1)
    return node


def cmd_show(args):
    conn = db.connect()
    node = _node_or_die(conn, args.id)
    nb = db.neighbors(conn, args.id)
    if args.json:
        print(json.dumps({"node": node, "neighbors": nb}, indent=2))
        return
    print(f"{node['title']} ({node['id']}) [{node['type']}]")
    if node["tags"]:
        print("tags: " + ", ".join(node["tags"]))
    if node["body"]:
        print(node["body"])
    for u in node["urls"]:
        print(f"url: [{u['label']}]({u['url']}) ({u['kind']})")
    titles = {n["id"]: n["title"] for n in nb["nodes"]}
    for link in nb["links"]:
        src, dst = _link_ends(link)
        if src == args.id:
            print(f"- {link['rel']} -> {dst} ({titles.get(dst, dst)})")
        elif dst == args.id:
            print(f"- {link['rel']} <- {src} ({titles.get(src, src)})")


def cmd_context(args):
    conn = db.connect()
    for node in db.search(conn, q=args.query):
        print(f"## {node['title']} ({node['id']}) [{node['type']}]")
        if node["tags"]:
            print("tags: " + ", ".join(node["tags"]))
        if node["body"]:
            print()
            print(node["body"])
        if node["urls"]:
            print()
            for u in node["urls"]:
                print(f"- [{u['label']}]({u['url']})")
        nb = db.neighbors(conn, node["id"], depth=args.depth)
        titles = {n["id"]: n["title"] for n in nb["nodes"]}
        if nb["links"]:
            print()
            for link in nb["links"]:
                src, dst = _link_ends(link)
                if src == node["id"]:
                    print(f"- {link['rel']} -> {dst} ({titles.get(dst, dst)})")
                elif dst == node["id"]:
                    print(f"- {link['rel']} <- {src} ({titles.get(src, src)})")
        print()


def cmd_rm(args):
    conn = db.connect()
    db.delete_node(conn, args.id)
    conn.commit()
    print(f"removed {args.id}")


def cmd_unlink(args):
    conn = db.connect()
    db.delete_edge(conn, args.src, args.dst, rel=args.rel)
    conn.commit()
    print(f"unlinked {args.src} {args.dst}")


def cmd_export(args):
    conn = db.connect()
    g = db.graph(conn)
    payload = {
        "nodes": g["nodes"],
        "edges": [
            {"src": l["source"], "dst": l["target"], "rel": l["rel"],
             "weight": l["weight"], "created_by": l["created_by"]}
            for l in g["links"]
        ],
    }
    if args.out:
        out = args.out
    else:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        out = str(config.snapshots_dir() / f"{stamp}.json")
    with open(out, "w") as f:
        json.dump(payload, f, indent=2)
    print(out)


def cmd_sync(args):
    from . import vault
    conn = db.connect()
    rep = vault.sync(conn, Path(args.vault).expanduser())
    print(vault.format_report(rep))


def cmd_stats(args):
    conn = db.connect()
    print(json.dumps(db.stats(conn), indent=2))


def cmd_lint(args):
    from . import lint, capture
    conn = db.connect()
    cfg = capture.load_config().get("lint", {})
    rep = lint.report(conn,
                      stale_days=cfg.get("stale_days", 60),
                      below_confidence=cfg.get("stale_below_confidence", 0.7))
    if args.json:
        print(json.dumps(rep, indent=2))
        return
    print(f"orphans: {len(rep['orphans'])}")
    for r in rep["orphans"]:
        print(f"  {r['id']} [{r['type']}] {r['title']}")
    print(f"dangling stubs: {len(rep['dangling_stubs'])}")
    for r in rep["dangling_stubs"]:
        print(f"  {r['id']} {r['title']}")
    print(f"near-duplicate candidates: {len(rep['duplicate_candidates'])}")
    for r in rep["duplicate_candidates"]:
        print(f"  {r['a']} ~ {r['b']} ({r['ratio']})")
    print(f"stale capture nodes: {len(rep['stale_capture'])}")
    for r in rep["stale_capture"]:
        print(f"  {r['id']} (conf {r['confidence']}) {r['title']}")


def cmd_mine(args):
    conn = db.connect()
    if args.mine_cmd == "enrich":
        out = mine.enrich(conn, args.seed, k=args.k)
        if args.json:
            print(json.dumps(out, indent=2)); return
        if out["note"]:
            print(f"# {out['note']}")
        for r in out["results"]:
            print(f"{r['score']:.4f}\t{r['id']}\t{r['title']} [{r['type']}]")
    elif args.mine_cmd == "learn":
        out = mine.learn(conn, top=args.top, emit=not args.no_emit)
        if args.json:
            print(json.dumps(out, indent=2)); return
        for q in out["queue"]:
            print(f"{q['score']:.4f}\t{q['id']}\t{q['title']} [{q['type']}] — {', '.join(q['reasons'])}")
        if out["emitted"]:
            print(f"# wrote {out['emitted']}")
    elif args.mine_cmd == "connect":
        if args.apply:
            out = mine.connect_apply(conn, json.load(open(args.apply)))
        else:
            out = mine.connect_candidates(conn, k=args.k)
        print(json.dumps(out, indent=2))


def cmd_supersede(args):
    from . import supersede
    conn = db.connect()
    try:
        if args.sup_cmd == "candidates":
            out = supersede.candidates(conn, all_=args.all)
            if args.json:
                print(json.dumps(out, indent=2)); return
            for c in out:
                print(f"{c['newer']} > {c['older']}\t{', '.join(c['reasons'])}")
            print(f"# {len(out)} candidate pairs")
        elif args.sup_cmd == "judge":
            print(json.dumps(supersede.judge(conn, run_id=args.run_id, all_=args.all)))
        elif args.sup_cmd == "write":
            pairs = json.loads(args.pairs)
            if not isinstance(pairs, list):
                raise ValueError("--pairs must be a JSON list")
            print(json.dumps(supersede.write(conn, args.run_id, pairs), indent=2))
        elif args.sup_cmd == "revert":
            print(json.dumps(supersede.revert(conn, args.run_id)))
    except ValueError as e:  # JSONDecodeError is a ValueError
        sys.exit(f"mindgap supersede: {e}")


def cmd_serve(args):
    from .server import run
    run(args.port, not args.no_open)


def migrate(legacy=None) -> int:
    """Copy a legacy repo data/ DB + snapshots into ~/.mindgap. Idempotent; copy, not move.
    Returns the number of files copied."""
    import shutil
    from pathlib import Path
    legacy = legacy or config.legacy_data_dir()
    if not (legacy / "mindmap.db").exists():
        cwd_legacy = Path.cwd() / "data"  # pip/pipx users running install.sh from inside a clone
        if (cwd_legacy / "mindmap.db").exists():
            legacy = cwd_legacy
    copied = 0
    legacy_names = ("mindmap.db", "mindgap.db")
    src_db = next((legacy / n for n in legacy_names if (legacy / n).exists()), legacy / "mindmap.db")
    dst_db = config.db_path()
    if src_db.exists() and not dst_db.exists():
        for suffix in ("", "-wal", "-shm"):
            s = src_db.with_name(src_db.name + suffix)
            if s.exists():
                shutil.copy2(s, dst_db.with_name(dst_db.name + suffix)); copied += 1
    src_snaps = legacy / "snapshots"
    if src_snaps.is_dir():
        dst_snaps = config.snapshots_dir()
        for f in src_snaps.glob("*.json"):
            d = dst_snaps / f.name
            if not d.exists():
                shutil.copy2(f, d); copied += 1
    return copied


def cmd_migrate(args):
    n = migrate()
    print(f"migrated {n} file(s) into {config.data_dir()}" if n
          else f"nothing to migrate (db at {config.db_path()} already present or no legacy data/)")


def init_db(force=False) -> int:
    """Create the schema (db.connect) and seed from the packaged seed.json if empty.
    Returns the number of nodes seeded (0 if the db already had nodes and not force)."""
    conn = db.connect()
    n = conn.execute("SELECT COUNT(*) FROM nodes").fetchone()[0]
    if n and not force:
        return 0
    payload = json.loads(config.seed_path().read_text())
    res = db.ingest(conn, payload, payload.get("created_by", "seed"))
    conn.commit()
    if isinstance(res, dict) and "nodes" in res:
        return res["nodes"]
    return conn.execute("SELECT COUNT(*) FROM nodes").fetchone()[0]


def install_capture_preset() -> bool:
    """Copy the packaged capture.json preset to the user capture config if absent."""
    from . import capture
    dst = capture.config_path()
    if dst.exists():
        return False
    src = capture.preset_path()
    if not src.exists():
        return False
    dst.write_text(src.read_text())
    return True


def cmd_init(args):
    n = init_db(force=args.force)
    if install_capture_preset():
        print(f"installed capture preset -> {__import__('mindgap.capture', fromlist=['x']).config_path()}")
    print(f"seeded {config.db_path()} ({n} nodes)" if n
          else f"db at {config.db_path()} already initialized")


def install_symlinks(bin_dir=None) -> list:
    """Symlink the source-mode launcher scripts (bin/mindgap*) into bin_dir
    (default ~/.local/bin), pointing at this checkout. Idempotent.
    Returns the names linked; none for a package install (uv tool / pipx),
    which puts its own launchers on PATH and has no bin/ dir to link."""
    bin_dir = Path(bin_dir) if bin_dir else Path.home() / ".local" / "bin"
    src_bin = config.PKG_DIR.parent / "bin"
    if not src_bin.is_dir():
        return []
    bin_dir.mkdir(parents=True, exist_ok=True)
    linked = []
    for script in sorted(src_bin.iterdir()):
        if not os.access(script, os.X_OK):
            continue
        dst = bin_dir / script.name
        if dst.is_symlink() or dst.exists():
            dst.unlink()
        dst.symlink_to(script.resolve())
        linked.append(script.name)
    return linked


def prune_dangling_launchers(bin_dir=None) -> list:
    """Remove symlinks in bin_dir that point into this checkout's bin/ dir but no
    longer resolve to anything -- leftovers from a renamed or removed launcher
    (e.g. bin/mindmap, before the mindmap -> mindgap rename) that
    install_symlinks itself never touches because it only adds current names.
    Returns the names removed."""
    bin_dir = Path(bin_dir) if bin_dir else Path.home() / ".local" / "bin"
    src_bin = str((config.PKG_DIR.parent / "bin").resolve())
    pruned = []
    if not bin_dir.is_dir():
        return pruned
    for entry in sorted(bin_dir.iterdir()):
        if not entry.is_symlink() or entry.exists():
            continue  # not a symlink, or resolves fine -- leave it alone
        raw_target = os.readlink(entry)
        if os.path.dirname(os.path.abspath(str(bin_dir / raw_target))) == src_bin:
            entry.unlink()
            pruned.append(entry.name)
    return pruned


def prune_skill_symlinks(skills_dir=None) -> list:
    """Remove ~/.claude/skills/<name> symlinks resolving into a */mindgap-plugin/skills/
    dir (the retired pre-plugin route; the plugin now owns those skills). Real dirs and
    foreign symlinks are left alone. Idempotent. Returns the names removed."""
    skills_dir = Path(skills_dir) if skills_dir else Path.home() / ".claude" / "skills"
    pruned = []
    if not skills_dir.is_dir():
        return pruned
    for entry in sorted(skills_dir.iterdir()):
        if not entry.is_symlink():
            continue
        parent = entry.resolve(strict=False).parent
        if parent.name == "skills" and parent.parent.name == "mindgap-plugin":
            entry.unlink()
            pruned.append(entry.name)
    return pruned


# Hooks that are on by default. Recall at session start (folder) and at every prompt (the
# question's words): the 2026-09-24 bench showed the first alone ranks important old nodes out.
# The AskUserQuestion mirror (live-view) is async and scoped to that one tool; it writes
# only when this session has an open live-view run. (event, script, matcher, async)
DEFAULT_HOOKS = [("SessionStart", "mindgap-recall-hook", None, False),
                 ("UserPromptSubmit", "mindgap-prompt-recall-hook", None, False),
                 ("PreToolUse", "mindgap-askuser-hook", "AskUserQuestion", True),
                 ("PostToolUse", "mindgap-askuser-hook", "AskUserQuestion", True)]

# Opt-in only (README § Self-learning capture): spends model calls on every session exit.
# `mindgap install --enable-capture` adds this on top of DEFAULT_HOOKS.
CAPTURE_HOOK = ("SessionEnd", "mindgap-capture-hook", None, False)


def _runs_hook(command, script) -> bool:
    """Does this hook command run `script` (e.g. mindgap-recall-hook), either via its
    launcher or as `<python> -m mindgap.recall_hook`?"""
    parts = command.split()
    if not parts:
        return False
    module = "mindgap." + script.removeprefix("mindgap-").replace("-", "_")
    return Path(parts[0]).name == script or (len(parts) >= 3 and parts[1:3] == ["-m", module])


def install_hooks(settings_path=None, bin_dir=None, include_capture=False) -> list:
    """Register DEFAULT_HOOKS (plus CAPTURE_HOOK if include_capture) in Claude Code's
    user settings. Idempotent: an event that already runs the hook (its launcher at
    any path, or `python -m mindgap.<module>`) is left alone while that command still
    exists; a dangling one is repointed. Every other key is preserved. Backs
    the file up once to settings.json.bak. Returns the events added."""
    settings_path = Path(settings_path) if settings_path else Path.home() / ".claude" / "settings.json"
    bin_dir = Path(bin_dir) if bin_dir else Path.home() / ".local" / "bin"
    data = json.loads(settings_path.read_text()) if settings_path.exists() else {}
    hooks = data.setdefault("hooks", {})
    added = []
    wanted = DEFAULT_HOOKS + [CAPTURE_HOOK] if include_capture else DEFAULT_HOOKS
    for event, script, matcher, is_async in wanted:
        groups = hooks.setdefault(event, [])
        # An existing entry for this hook, as its launcher or `python -m mindgap.<module>`.
        mine = [(g, h) for g in groups for h in g.get("hooks", []) if _runs_hook(h.get("command", ""), script)]
        target = str(bin_dir / script)
        if any(h["command"] == target or Path(h["command"].split()[0]).exists() for _, h in mine):
            continue
        for g, h in mine:   # dangling, e.g. a pipx venv left behind by a move to uv
            g["hooks"].remove(h)
        hooks[event] = groups = [g for g in groups if g.get("hooks")]
        hook = {"type": "command", "command": target}
        if is_async:
            hook["async"] = True
        groups.append({"matcher": matcher, "hooks": [hook]} if matcher else {"hooks": [hook]})
        added.append(event)
    if added:
        settings_path.parent.mkdir(parents=True, exist_ok=True)
        bak = settings_path.with_name(settings_path.name + ".bak")
        if settings_path.exists() and not bak.exists():
            bak.write_text(settings_path.read_text())
        settings_path.write_text(json.dumps(data, indent=2) + "\n")
    return added


def _read_json_or_empty(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        raw = path.read_text(encoding="utf-8")
        return json.loads(raw) if raw.strip() else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _write_json_with_backup(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    bak = path.with_name(path.name + ".bak")
    if path.exists() and path.read_text(encoding="utf-8", errors="ignore").strip() and not bak.exists():
        bak.write_text(path.read_text(encoding="utf-8", errors="ignore"), encoding="utf-8")
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _antigravity_hook_spec(bin_dir: Path, include_capture: bool = False) -> dict:
    spec = {
        "SessionStart": [
            {"type": "command", "command": str(bin_dir / "mindgap-recall-hook")}
        ],
        "PreInvocation": [
            {"type": "command", "command": str(bin_dir / "mindgap-prompt-recall-hook")}
        ],
        "PreToolUse": [
            {
                "matcher": "ask_question|mcp_mindgap_.*|mcp__mindgap__.*",
                "hooks": [{"type": "command", "command": str(bin_dir / "mindgap-askuser-hook")}],
            }
        ],
        "PostToolUse": [
            {
                "matcher": "ask_question",
                "hooks": [{"type": "command", "command": f"{bin_dir / 'mindgap-askuser-hook'} --post"}],
            }
        ],
    }
    if include_capture:
        spec["Stop"] = [
            {"type": "command", "command": str(bin_dir / "mindgap-capture-hook")}
        ]
    return spec


def install_antigravity(config_dir=None, bin_dir=None, include_capture=False, skills_dir=None) -> list:
    """Register mindgap hooks, MCP server, and skills in Antigravity's global
    ~/.gemini/config/ directory. Idempotent; preserves unrelated keys and backs up
    existing files once to *.bak. Returns the config files updated."""
    config_dir = Path(config_dir) if config_dir else Path.home() / ".gemini" / "config"
    bin_dir = Path(bin_dir) if bin_dir else Path.home() / ".local" / "bin"
    skills_dir = (
        Path(skills_dir)
        if skills_dir is not None
        else config.PKG_DIR.parent / "mindgap-plugin" / "skills"
    )
    updated = []

    # 1. Lifecycle hooks (~/.gemini/config/hooks.json)
    hooks_path = config_dir / "hooks.json"
    hooks_data = _read_json_or_empty(hooks_path)
    wanted_spec = _antigravity_hook_spec(bin_dir, include_capture=include_capture)
    existing_spec = hooks_data.get("mindgap")
    if isinstance(existing_spec, dict) and "enabled" in existing_spec:
        wanted_spec = {"enabled": existing_spec["enabled"], **wanted_spec}
    if existing_spec != wanted_spec:
        hooks_data["mindgap"] = wanted_spec
        _write_json_with_backup(hooks_path, hooks_data)
        updated.append("hooks.json")

    # 2. Global MCP server (~/.gemini/config/mcp_config.json)
    mcp_path = config_dir / "mcp_config.json"
    mcp_data = _read_json_or_empty(mcp_path)
    servers = mcp_data.setdefault("mcpServers", {})
    existing_mcp = servers.get("mindgap")
    target_mcp = str(bin_dir / "mindgap-mcp")
    mcp_cmd = existing_mcp.get("command", "") if isinstance(existing_mcp, dict) else ""
    if not (mcp_cmd == target_mcp or (mcp_cmd and Path(mcp_cmd.split()[0]).exists())):
        servers["mindgap"] = {"command": target_mcp, "args": []}
        _write_json_with_backup(mcp_path, mcp_data)
        updated.append("mcp_config.json")

    # 3. Global skills entry (~/.gemini/config/skills.json) when source skills dir exists
    if skills_dir.is_dir():
        skills_path = config_dir / "skills.json"
        skills_data = _read_json_or_empty(skills_path)
        entries = skills_data.setdefault("entries", [])
        resolved_skills = str(skills_dir.resolve())
        if not any(isinstance(e, dict) and e.get("path") == resolved_skills for e in entries):
            entries.append({"path": resolved_skills})
            _write_json_with_backup(skills_path, skills_data)
            updated.append("skills.json")

    return updated


# Pre docs/MIGRATION.md layout -> $MINDGAP_HOME/learning/<skill>/. (skill, src-rel, dst-rel).
# meta-trainer's code lives in its own repo, but its ledgers are the same
# $MINDGAP_HOME/learning/ concern this repo documents and migrates for the others.
LEGACY_LEDGER_MOVES = [
    ("loop-system", "references/global-learnings.md", "global-learnings.md"),
    ("loop-system", "references/lessons.md", "lessons.md"),
    ("loop-system", "claude_comments", "claude_comments"),
    ("meta-trainer", "references/global-learnings.md", "global-learnings.md"),
    ("meta-trainer", "references/lessons.md", "lessons.md"),
    ("arxiv-explainer", "LESSONS.md", "LESSONS.md"),
]


def migrate_skill_ledgers(skills_dir=None, global_dir=None) -> dict:
    """Move legacy skill-ledger files/dirs (pre docs/MIGRATION.md layout, under
    ~/.claude/skills/<skill>/...) into $MINDGAP_HOME/learning/<skill>/. Never
    overwrites: a destination that already exists is left alone and reported as
    a conflict (docs/MIGRATION.md § Fork detection) instead of silently clobbering
    whatever a from-scratch $MINDGAP_HOME/learning ledger has accumulated since.
    Returns {"moved": [...], "conflicts": [...]}."""
    skills_dir = Path(skills_dir) if skills_dir else Path.home() / ".claude" / "skills"
    global_dir = Path(global_dir) if global_dir else config.learning_dir()
    moved, conflicts = [], []

    def _move(src, dst):
        if not src.exists():
            return
        if dst.exists():
            conflicts.append(f"{src} (destination {dst} already exists -- merge by hand)")
            return
        dst.parent.mkdir(parents=True, exist_ok=True)
        src.rename(dst)
        moved.append(f"{src} -> {dst}")

    for skill, rel_src, rel_dst in LEGACY_LEDGER_MOVES:
        _move(skills_dir / skill / rel_src, global_dir / skill / rel_dst)
    _move(skills_dir / "loop-system-workspace", global_dir / "loop-system" / "workspace")

    return {"moved": moved, "conflicts": conflicts}


def check_legacy_pip_package(path=None) -> list:
    """Scan every installed distribution across ALL of sys.path (importlib.metadata,
    not `pip show` -- which answers only 'what's first on sys.path', not 'is there a
    second one elsewhere': see gl-2026-09-09-pip-show-answers-precedence-not-install)
    for the pre-rename 'mindmap' package name. Informational only -- never uninstalls.
    Returns the dist-info locations found, if any."""
    import importlib.metadata as md
    found = []
    for dist in md.distributions(**({"path": path} if path is not None else {})):
        name = (dist.metadata.get("Name") or "").strip().lower()
        if name == "mindmap":
            loc = getattr(dist, "_path", None)
            found.append(str(loc) if loc else name)
    return found


def cmd_install(args):
    bin_dir = Path.home() / ".local" / "bin"
    linked = install_symlinks(bin_dir)
    if linked:
        print(f"linked {', '.join(linked)} -> {bin_dir}")
    if str(bin_dir) not in os.environ.get("PATH", "").split(os.pathsep):
        print(f"note: add {bin_dir} to PATH")
    pruned = prune_dangling_launchers(bin_dir)
    if pruned:
        print(f"removed stale launcher symlink(s) from a previous name: {', '.join(pruned)}")
    skill_links = prune_skill_symlinks()
    if skill_links:
        print(f"removed retired skill symlink(s) (plugin owns them now): {', '.join(skill_links)}")

    n = migrate()
    if n:
        print(f"migrated {n} legacy file(s) into {config.data_dir()}")

    ledgers = migrate_skill_ledgers()
    if ledgers["moved"]:
        print(f"migrated {len(ledgers['moved'])} legacy skill-ledger file(s)/dir(s) "
              f"into {config.learning_dir()}")
    for c in ledgers["conflicts"]:
        print(f"note: legacy ledger left in place (destination already exists, merge by hand): {c}")

    legacy_pkg = check_legacy_pip_package()
    if legacy_pkg:
        print("note: found an old 'mindmap' pip package (pre-rename) still installed:")
        for loc in legacy_pkg:
            print(f"      {loc}")
        print("      dead weight, not a conflict -- 'mindgap' is a different package name "
              "and can't be shadowed by it. Safe to remove with the pip/python that owns that path.")

    seeded = init_db()
    print(f"seeded {config.db_path()} ({seeded} nodes)" if seeded
          else f"db at {config.db_path()} already initialized")
    if install_capture_preset():
        print(f"installed capture preset -> {__import__('mindgap.capture', fromlist=['x']).config_path()}")

    enable_capture = getattr(args, "enable_capture", False)
    if not getattr(args, "no_hooks", False):
        added = install_hooks(bin_dir=bin_dir, include_capture=enable_capture)
        print(f"registered Claude Code hooks: {', '.join(added)}" if added
              else "Claude Code recall hooks already registered")
        agy_updated = install_antigravity(bin_dir=bin_dir, include_capture=enable_capture)
        print(f"configured Antigravity (~/.gemini/config): {', '.join(agy_updated)}" if agy_updated
              else "Antigravity hooks/MCP/skills already configured")
        if not enable_capture:
            print("note: SessionEnd/Stop auto-capture (learnings -> graph on every session exit) is "
                  "NOT enabled -- it spends model calls, so it's opt-in. Enable it with:")
            print("      mindgap install --enable-capture")

    print()
    print("mindgap serve   # web UI at http://localhost:8765")


def _loops_local():
    return Path.cwd() / "self-learning-loop"


def loop_new(template, name=None, topics=None, src=None):
    src = Path(src) if src else config.loops_dir() / template
    if not (src / "GOAL.md").exists():
        raise SystemExit(f"no GOAL.md in template: {src}")
    name = name or template
    dst = _loops_local() / name
    if dst.exists():
        raise SystemExit(f"already exists: {dst}")
    dst.mkdir(parents=True)
    topics = topics or "<EDIT: the topics / domain this loop should track>"
    for f in sorted(src.glob("*.md")):
        text = f.read_text().replace("{{TOPICS}}", topics).replace("{{NAME}}", name)
        (dst / f.name).write_text(text)
    state = dst / "STATE.md"
    if not state.exists():
        state.write_text(f"# State · {name}\n\n(empty — loop-system fills this on the first pass)\n")
    return dst


def loop_export(name, out=None):
    src = _loops_local() / name
    if not (src / "GOAL.md").exists():
        raise SystemExit(f"no GOAL.md in {src}")
    out = Path(out) if out else Path.cwd() / f"{name}-template"
    out.mkdir(parents=True, exist_ok=True)
    for f in sorted(src.glob("*.md")):
        if f.name == "STATE.md":
            continue
        (out / f.name).write_text(f.read_text())
    return out


def cmd_loop(args):
    if args.loop_cmd == "list":
        ld = config.loops_dir()
        print("bundled templates:")
        for d in (sorted(ld.glob("*/")) if ld.is_dir() else []):
            print(f"  {d.name}")
        local = _loops_local()
        if local.is_dir():
            print("local loops:")
            for d in sorted(local.glob("*/")):
                if (d / "GOAL.md").exists():
                    print(f"  {d.name}")
    elif args.loop_cmd == "new":
        dst = loop_new(args.template, name=args.name, topics=args.topics)
        print(f"created {dst}\nnext: tell Claude  \"continue the {dst.name} loop\"")
    elif args.loop_cmd == "export":
        out = loop_export(args.name, out=args.out)
        print(f"exported template -> {out}")
    elif args.loop_cmd == "import":
        nm = args.name or Path(args.path).name.replace("-template", "")
        dst = loop_new(nm, name=nm, topics=args.topics, src=args.path)
        print(f"imported -> {dst}\nnext: tell Claude  \"continue the {dst.name} loop\"")


def cmd_run(args):
    from . import runs
    try:
        if args.run_cmd == "start":
            rid = runs.start(args.skill, args.title, run_id=args.id)
            url = f"http://localhost:{args.port}/runs/{rid}"
            print(f"{rid}\nlive view: {url}")
            from . import iterm
            if iterm.enabled():
                iterm.open_url(url, split=True)
        elif args.run_cmd == "emit":
            raw = sys.stdin.read() if args.data == "-" else (args.data or "{}")
            evt = runs.emit(args.run_id, args.kind, json.loads(raw), actor=args.actor,
                            phase=args.phase, subject=args.subject)
            print(evt["seq"])
        elif args.run_cmd == "bind":
            runs.bind_workflow(args.run_id, args.transcript_dir)
            print(f"bound {args.transcript_dir}")
        elif args.run_cmd == "inbox":
            for line in runs.follow_inbox(args.run_id, once=args.once):
                print(line, flush=True)
        elif args.run_cmd == "report":
            print(runs.report(args.run_id))
        elif args.run_cmd == "list":
            for v in runs.list_runs():
                print(f"{v['id']}\t{v['skill']}\t{v['title']}")
    except ValueError as e:
        sys.exit(f"mindgap run: {e}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="mindgap",
                                 description="Local knowledge graph")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("add", help="add/upsert a node")
    p.add_argument("--title", required=True)
    p.add_argument("--id")
    p.add_argument("--type")
    p.add_argument("--body")
    p.add_argument("--body-file")
    p.add_argument("--tags", help="comma-separated")
    p.add_argument("--url", action="append", metavar="KIND=URL")
    p.add_argument("--by", default="manual")
    p.set_defaults(func=cmd_add)

    p = sub.add_parser("link", help="add an edge")
    p.add_argument("src")
    p.add_argument("dst")
    p.add_argument("--rel", default="relates_to")
    p.add_argument("--weight", type=float, default=1.0)
    p.add_argument("--by", default="manual")
    p.set_defaults(func=cmd_link)

    p = sub.add_parser("ingest", help="ingest JSON payload")
    p.add_argument("file", help="path or - for stdin")
    p.add_argument("--by")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("find", help="search nodes")
    p.add_argument("query")
    p.add_argument("--type")
    p.add_argument("--tag")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_find)

    p = sub.add_parser("show", help="show node + neighbors")
    p.add_argument("id")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("context", help="markdown digest for agents")
    p.add_argument("query")
    p.add_argument("--depth", type=int, default=1)
    p.set_defaults(func=cmd_context)

    p = sub.add_parser("rm", help="delete node")
    p.add_argument("id")
    p.set_defaults(func=cmd_rm)

    p = sub.add_parser("unlink", help="delete edge")
    p.add_argument("src")
    p.add_argument("dst")
    p.add_argument("--rel")
    p.set_defaults(func=cmd_unlink)

    p = sub.add_parser("export", help="JSON snapshot")
    p.add_argument("--out")
    p.set_defaults(func=cmd_export)

    p = sub.add_parser("sync", help="two-way sync with an Obsidian vault (backs up the DB first)")
    p.add_argument("--vault", default="~/mindgap_vault", help="vault dir (default ~/mindgap_vault)")
    p.set_defaults(func=cmd_sync)

    p = sub.add_parser("stats", help="counts")
    p.set_defaults(func=cmd_stats)

    p = sub.add_parser("lint", help="graph health report (orphans/stubs/dups/stale)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_lint)

    p = sub.add_parser("mine", help="analytic mining: enrich / learn / connect")
    msub = p.add_subparsers(dest="mine_cmd", required=True)
    me = msub.add_parser("enrich", help="RWR-ranked relevant subgraph for a seed")
    me.add_argument("seed")
    me.add_argument("--k", type=int, default=12)
    me.add_argument("--json", action="store_true")
    ml = msub.add_parser("learn", help="ranked learning frontier + frontier.json for loops")
    ml.add_argument("--top", type=int, default=20)
    ml.add_argument("--no-emit", action="store_true")
    ml.add_argument("--json", action="store_true")
    mc = msub.add_parser("connect", help="latent-link suggestions (read-only)")
    mc.add_argument("--k", type=int, default=15)
    mc.add_argument("--apply", help="path to a pre-adjudicated decisions.json to commit")
    p.set_defaults(func=cmd_mine)

    p = sub.add_parser("supersede", help="automatic supersession: candidates / judge / write / revert")
    ssub = p.add_subparsers(dest="sup_cmd", required=True)
    sc = ssub.add_parser("candidates", help="deterministic candidate pairs since the watermark (advances it)")
    sc.add_argument("--all", action="store_true", help="ignore the watermark (backfill)")
    sc.add_argument("--json", action="store_true")
    sj = ssub.add_parser("judge", help="spawn the detached claude judge on fresh candidates")
    sj.add_argument("--run-id")
    sj.add_argument("--all", action="store_true", help="ignore the watermark (backfill)")
    sw = ssub.add_parser("write", help="INSERT OR IGNORE judged supersedes edges for a run")
    sw.add_argument("--run-id", required=True)
    sw.add_argument("--pairs", required=True, help='JSON list of {"newer","older","reason"}')
    sr = ssub.add_parser("revert", help="delete exactly the edges written by RUN_ID")
    sr.add_argument("run_id")
    p.set_defaults(func=cmd_supersede)

    p = sub.add_parser("serve", help="web UI")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-open", action="store_true")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("migrate", help="copy legacy repo data/ DB+snapshots into ~/.mindgap (one-time)")
    p.set_defaults(func=cmd_migrate)

    p = sub.add_parser("init", help="create ~/.mindgap DB and seed it from the bundled seed.json")
    p.add_argument("--force", action="store_true", help="re-seed even if the db already has nodes")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("install", help="symlink launchers into ~/.local/bin, migrate legacy data, seed the db, "
                                        "register the recall hooks in ~/.claude/settings.json")
    p.add_argument("--no-hooks", action="store_true", help="skip registering Claude Code hooks")
    p.add_argument("--enable-capture", action="store_true",
                   help="also register the SessionEnd auto-capture hook (opt-in: spends model calls)")
    p.set_defaults(func=cmd_install)

    p = sub.add_parser("loop", help="scaffold / share knowledge loops from bundled templates")
    lsub = p.add_subparsers(dest="loop_cmd", required=True)
    lsub.add_parser("list", help="list bundled templates + local loops")
    n = lsub.add_parser("new", help="scaffold a loop from a bundled template")
    n.add_argument("template"); n.add_argument("--name"); n.add_argument("--topics")
    e = lsub.add_parser("export", help="export a local loop as a shareable template (strips STATE)")
    e.add_argument("name"); e.add_argument("--out")
    i = lsub.add_parser("import", help="scaffold a loop from an exported template dir")
    i.add_argument("path"); i.add_argument("--name"); i.add_argument("--topics")
    p.set_defaults(func=cmd_loop)

    p = sub.add_parser("run", help="live-view run log: start / emit events / bind a Workflow / follow the page inbox / report")
    rsub = p.add_subparsers(dest="run_cmd", required=True)
    r = rsub.add_parser("start", help="create a run; prints its id + live-view URL")
    r.add_argument("--skill", required=True); r.add_argument("--title", required=True)
    r.add_argument("--id"); r.add_argument("--port", type=int, default=8765)
    r = rsub.add_parser("emit", help="append one event (data: JSON string, or - for stdin)")
    r.add_argument("run_id"); r.add_argument("kind"); r.add_argument("--data")
    r.add_argument("--phase"); r.add_argument("--subject"); r.add_argument("--actor", default="orchestrator")
    r = rsub.add_parser("bind", help="tail a running Workflow's transcriptDir into the run")
    r.add_argument("run_id"); r.add_argument("transcript_dir")
    r = rsub.add_parser("inbox", help="page->agent messages, one JSON line each; --once exits after the first burst")
    r.add_argument("run_id")
    r.add_argument("--once", action="store_true",
                   help="block until a message arrives, print that burst, exit (for Bash run_in_background)")
    r = rsub.add_parser("report", help="write the self-contained report.html")
    r.add_argument("run_id")
    rsub.add_parser("list", help="list runs, newest first")
    p.set_defaults(func=cmd_run)

    args = ap.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
