"""Stop hook: remind Claude to update the behaviour docs when a turn changed a tagger script or
the plugin's code but not the docs that describe it.

CLAUDE.md asks for the README tables and, for a plugin, MANIFEST.toml's long_description to change
in the same change as the behaviour. The hook reads this turn's Edit, Write and MultiEdit calls
from the transcript, since the last prompt the user typed. For each repo root they touched (a
folder holding tools/run_tests.py, so each worktree is judged on its own), a changed
tagger-scripts/*.ptsp needs README.md edited too, and a changed .py file under plugins/<id>/ needs
README.md or plugins/<id>/MANIFEST.toml. Only the root README.md counts. If a root's docs weren't
edited, the hook blocks the stop once, naming the files; when Claude continues because of it
(stop_hook_active), the next stop goes through, so Claude can answer that the behaviour didn't
change.

Docs edited in an earlier turn, or in a shell command, don't count, and edits made in a shell
command aren't seen at all. An unreadable transcript, or a line it can't parse, is skipped.
"""

import json
import sys
from pathlib import Path

EDIT_TOOLS = {"Edit", "Write", "MultiEdit"}
README = ("README.md",)


def repo_root(path):
    return next(
        (d for d in path.parents if (d / "tools" / "run_tests.py").is_file()), None
    )


def hook_input():
    """The Stop hook's JSON from stdin, or None."""
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def is_prompt(entry):
    """A message the user typed, not a tool result or a message Claude Code added."""
    if entry.get("type") != "user" or entry.get("isMeta"):
        return False
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, str):
        return True
    return isinstance(content, list) and not any(
        isinstance(item, dict) and item.get("type") == "tool_result" for item in content
    )


def edited_paths(entry):
    if entry.get("type") != "assistant":
        return
    content = (entry.get("message") or {}).get("content")
    for item in content if isinstance(content, list) else []:
        if not isinstance(item, dict) or item.get("type") != "tool_use":
            continue
        tool_input = item.get("input")
        if item.get("name") in EDIT_TOOLS and isinstance(tool_input, dict):
            file_path = tool_input.get("file_path")
            if isinstance(file_path, str):
                yield file_path


def turn_edits(transcript):
    """The files the Edit tools changed since the user's last prompt."""
    edits = []
    with open(transcript, encoding="utf-8", errors="replace") as lines:
        for line in lines:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if not isinstance(entry, dict):
                continue
            if is_prompt(entry):
                edits = []
            edits.extend(edited_paths(entry))
    return edits


def undocumented(paths):
    """{root: [changed behaviour file, ...]} for each root whose docs this turn left alone."""
    changed = {}
    for file_path in paths:
        if "\0" in file_path:  # resolve() raises on it on POSIX, but not on Windows
            continue
        path = Path(file_path).resolve()
        root = repo_root(path)
        if root is not None:
            changed.setdefault(root, set()).add(path.relative_to(root).parts)
    missing = {}
    for root, parts in changed.items():
        for part in sorted(parts):
            name = part[-1].lower()
            if (
                len(part) == 2
                and part[0] == "tagger-scripts"
                and name.endswith(".ptsp")
            ):
                docs = {README}
            elif len(part) >= 3 and part[0] == "plugins" and name.endswith(".py"):
                docs = {README, ("plugins", part[1], "MANIFEST.toml")}
            else:
                continue
            if not docs & parts:
                missing.setdefault(root, []).append("/".join(part))
    return missing


def main():
    data = hook_input()
    if data is None or data.get("stop_hook_active") is True:
        return 0
    transcript = data.get("transcript_path")
    if not isinstance(transcript, str):
        return 0
    try:
        missing = undocumented(turn_edits(transcript))
    except OSError:
        return 0
    if not missing:
        return 0
    files = "; ".join(f"{', '.join(v)} in {root}" for root, v in missing.items())
    reason = (
        f"This turn changed {files} without editing README.md or the plugin's "
        "MANIFEST.toml. CLAUDE.md: behaviour is documented in the README tables and "
        "MANIFEST.toml long_description, updated in the same change. If the behaviour "
        "changed, update them now; if it didn't, say so in a line and stop."
    )
    print(json.dumps({"decision": "block", "reason": reason}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
