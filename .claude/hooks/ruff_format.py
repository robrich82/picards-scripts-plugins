"""PostToolUse hook: ruff-format an edited .py file, sort its imports and report what `ruff check`
finds, with the repo's pinned Ruff and its rules.

Only import sorting is auto-fixed: a full `ruff check --fix` would delete an import added one edit
before the code that uses it. For the same reason the report leaves out unused imports and
variables (F401, F841), which `mise run lint` still catches, and RUF100, which would then call
every `# noqa: F401` unused. One hook runs all three steps, not one hook each: Claude Code runs a
tool's hooks in parallel, so a separate check could read the file before the format wrote it.

Ruff runs from the edited file's repo when _hook_common.trusted() allows it. When uv or Ruff can't
run, Claude is told the first step the file missed (the later ones don't run); only Ruff rejecting
the file or finding a problem in it is reported as an error. Edits made through a shell command
are not seen.
"""

import json
import subprocess
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent))
import _hook_common as common

# What the file missed when a step can't run, and the step's Ruff arguments. The check exits 1 with
# its findings; --quiet drops Ruff's warnings, its error count and its closing hint to run --fix,
# which would delete the unused imports this check leaves alone.
STEPS = [
    ("formatted", ["format"]),
    ("import-sorted", ["check", "--fix", "--select", "I"]),
    (
        "lint-checked",
        ["check", "--no-fix", "--quiet", "--output-format", "concise"]
        + ["--ignore", "F401,F841,RUF100"],
    ),
]


def repo_root(path):
    return next(
        (d for d in path.parents if (d / "tools" / "run_tests.py").is_file()), None
    )


def edited_path():
    """The edited file from the hook JSON on stdin, or None."""
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
        file_path = data["tool_input"]["file_path"]
    except (ValueError, KeyError, TypeError):
        return None
    return Path(file_path).resolve() if isinstance(file_path, str) else None


def note(text):
    """Tell Claude something without blocking (exit 0 with additionalContext)."""
    output = {"hookEventName": "PostToolUse", "additionalContext": text}
    print(json.dumps({"hookSpecificOutput": output}))
    return 0


def ruff(uv, root, *args, timeout):
    # --frozen: run from uv.lock as it is, never re-lock it as a side effect of formatting.
    return common.run(
        [uv, "run", "--frozen", "--quiet", "--project", str(root), "ruff", *args],
        # Defence in depth: keep Claude's cwd out of uv's and Ruff's lookups.
        cwd=str(root),
        encoding="utf-8",
        errors="backslashreplace",
        timeout=timeout,
    )


def head(text, limit=2000):
    """The start of text, which the check orders by line: whole lines within limit, then a line
    saying the rest was left out."""
    if len(text) <= limit:
        return text
    cut = text.rfind("\n", 0, limit) + 1 or limit
    return text[:cut] + "... more left out: run `mise run lint` for the rest.\n"


def last_line(result):
    return ((result.stderr or result.stdout).strip().splitlines() or ["no output"])[-1]


def main():
    path = edited_path()
    if path is None or path.suffix not in (".py", ".pyi") or not path.is_file():
        return 0
    root = repo_root(path)
    if root is None:
        return 0
    if any(path.is_relative_to(root / ".picard" / d) for d in ("src", "venv")):
        return 0  # Picard's upstream source and the test venv
    if not common.trusted(root):
        return note(
            f"{path.name} was not formatted: "
            f"{common.untrusted_reason(root)}, so its uv project was not run."
        )
    uv = common.find_uv()
    if uv is None:
        return note(
            f"{path.name} was not formatted: uv is not on PATH (`mise install`)."
        )
    step = "formatted"
    try:
        # uv and Ruff both exit 2 on failure, so check Ruff starts before blaming the file.
        # 30 + 3 * 10 + common.KILL_TIME, under the 75 in settings.json.
        started = ruff(uv, root, "--version", timeout=30)
        if started.returncode:
            return note(
                f"{path.name} was not formatted: Ruff didn't start ({last_line(started)})."
            )
        for label, args in STEPS:
            step = label  # for the except clauses below
            result = ruff(uv, root, *args, str(path), timeout=10)
            if result.returncode:
                sys.stderr.write(head(result.stdout + result.stderr))
                return 2  # PostToolUse: stderr goes back to Claude
    except subprocess.TimeoutExpired:
        return note(f"{path.name} was not {step}: Ruff timed out.")
    except OSError as error:
        return note(f"{path.name} was not {step}: uv did not start ({error}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
