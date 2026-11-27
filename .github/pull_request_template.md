<!--
Title format: <type>(<scope>): <summary>   e.g. fix(upload): resume after 409 on iOS Safari
Types: feat, fix, perf, refactor, test, docs, chore, ci
-->

## What changed

<!-- One or two sentences on what this PR does, from the user's or guest's point of view. -->

**Type:** <!-- feature / fix / refactor / docs / chore / ci -->
**Stage:** <!-- stage 1 (upload) / stage 2 (player) / ... -->
**Closes:** <!-- #issue, or "none" -->

## Why

<!-- The problem or goal. For a fix: what went wrong, for whom, and the root cause. -->

## How

<!-- The approach and the main files touched. Mention anything a reviewer should look at closely. -->

## How it was validated

<!-- Say what you actually ran and what you saw. "Not tested" is an acceptable answer if it is true. -->

- [ ] `python -m unittest discover -s tests -v` passes locally (paste the summary line: `Ran N tests ... OK`)
- [ ] New or changed behaviour has a test in `tests/`
- [ ] Ran the app (`python chhobighor.py`) and checked the affected page(s) by hand
- [ ] Tried on a real phone (model / OS / browser): <!-- e.g. Pixel 7 · Android 14 · Chrome -->
- [ ] Tried with no internet (hotspot or offline router)

**Evidence:**
<!-- Test output, screenshots, timings, or the steps you followed. -->

## Project rules (tick or explain)

- [ ] Python standard library only, with no new pip dependencies
- [ ] Works fully offline: no CDN, web font or external URL in `web/`
- [ ] Guest phones still can't reach laptop-only pages or APIs; no secrets (e.g. `wifi_password`) in guest responses
- [ ] No real photos, `config.json` or `ChhobighorData/` committed
- [ ] Windows and Mac launchers still work (if touched)
- [ ] README / CLAUDE.md updated if behaviour, commands or config changed

## Risk and rollback

<!-- What could break at the wedding if this is wrong? How do we back it out (revert the squash commit)? -->
