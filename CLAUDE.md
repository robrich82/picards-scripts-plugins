# picards-scripts-plugins

Tagger scripts and a plugin for MusicBrainz Picard 3. README.md covers install, tests, lint and versions; read it first.

## Commands

```sh
python tools/run_tests.py [pytest args]   # or `mise run test`; never bare pytest: it lives in the .picard/venv this builds
python tools/run_tests.py --coverage      # also measures coverage (slower); fails below 100%, so any subset of tests fails
mise run lint                             # ruff check, ruff format --check, check_min_python.py
mise run typecheck                        # ty check; needs one run_tests.py first: reads .picard/venv and .picard/src
uv run python tools/check_min_python.py [file...]  # flags stdlib APIs newer than a file's per-file-target-version
```

## Gotchas

- `.picard/src` in every worktree is a metabrainz/picard clone, and gh run from there targets upstream, so name `robrich82/picards-scripts-plugins` in every gh call that acts on a repo: `-R` where the command's `--help` lists it (`pr`, `issue`, `run`, …), the positional argument for `gh repo view`/`edit`, and the path for `gh api` (`repos/robrich82/picards-scripts-plugins/...`, never `{owner}/{repo}`). `gh auth` and `gist` take no repo.
- `per-file-target-version` in `pyproject.toml` lists the files that run on an older Python than the test venv's 3.14: the `py39` ones (`tools/run_tests.py`, `tools/install.py`, `tools/ci_changes.py`, `.claude/hooks/`) run on the system Python before the venv exists, the plugin (`py310`) runs on Picard's own Python, and `tools/release_plugin.py` (`py311`, for `tomllib`) on the release job's runner Python. Ruff's target version catches newer syntax, and `tools/check_min_python.py` newer stdlib APIs (README's "Lint, format and type check"). Ruff's `FA102` catches an `X | Y` union in a `py39` file's annotations; nothing catches one evaluated at runtime (`isinstance(x, A | B)`, a type alias): check those by hand. A new file of either kind goes in that list.
- Edit `.ptsp` and `.py` files with Edit/Write, not a shell command. The PostToolUse hooks in `.claude/settings.json` only see those tools: they check `.ptsp` edits with Picard's parser (this needs the venv from one `run_tests.py` run) and run `ruff format`, import sorting, a report-only `ruff check` (F401 and F841 are left to `mise run lint`; the hook's docstring says why) and `tools/check_min_python.py` on `.py` edits.
- Don't run the `mise run install-*` tasks / `tools/install.py` unless asked: they write the user's real Picard config and plugin folder.
- Behaviour is documented in the README tables and, for the plugin, `MANIFEST.toml` `long_description`. Update them in the same change; a Stop hook blocks a turn's end once when its Edit/Write calls changed a tagger script or a plugin `.py` file but not those docs. In self-review of such a change, dispatch the `behaviour-docs-reviewer` agent with the base ref.
- In self-review of a change to `CLAUDE.md` or `.claude/`, or to what they describe (a `PICARD_REF` bump, `pyproject.toml`, `tools/`), dispatch the `instruction-drift-reviewer` agent with the base ref.
- A `PICARD_REF` bump can move two Python pins that nothing updates for you: `requires-python` in `pyproject.toml` follows the Python the new release's `.github/workflows/package-windows.yml` and `package-macos.yml` build with, and `plugins/**` = `py310` follows that release's own `requires-python`.
- For Picard's API, script functions and plugin rules, `.picard/src` at `PICARD_REF` overrides context7 and the online docs, which may describe another release.
- Never create a tag Picard reads as a version (`v1.2.3`, `2.0`, `release-1.2`…) or a GitHub release by hand; see README's "Releasing the plugin".
- Tagger scripts run in filename order (04 before 05 matters). A script that writes a new tag needs it added to `WRITTEN` in `tests/test_tagger_scripts.py`.
