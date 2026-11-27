# Contributing to Chhobighor

## Branches

`main` is always working and safe to take to the wedding. Nobody commits to it directly. Every change goes through a short-lived branch and a pull request.

| Prefix | Use for | Example |
| --- | --- | --- |
| `feat/` | New behaviour | `feat/stage-2-slideshow` |
| `fix/` | Bug fixes | `fix/ios-resume-409` |
| `perf/` | Speed or memory | `perf/stream-sha256` |
| `refactor/` | Code changes with no behaviour change | `refactor/split-store-module` |
| `test/` | Tests only | `test/heic-extensionless` |
| `docs/` | README, CLAUDE.md, comments | `docs/firewall-steps` |
| `chore/` / `ci/` | Tooling, workflows, config | `ci/add-macos-runner` |

Use lowercase with hyphens. One topic per branch. Keep branches short-lived and rebase on `main` if it moves:

```
git switch main && git pull
git switch -c fix/short-description
# ...work, commit...
git fetch origin && git rebase origin/main
git push -u origin fix/short-description
gh pr create --fill     # the PR template opens; fill in every section
```

## Commits

Use [Conventional Commits](https://www.conventionalcommits.org/): `<type>(<scope>): <summary>`, in the imperative and at most 72 characters. Scopes: `upload`, `store`, `net`, `guest`, `share`, `check`, `config`, `build`, `tests`, `ci`, `docs`.

```
fix(upload): keep partial file when the phone reconnects with a stale offset

iOS Safari retries the last chunk after a Wi-Fi drop. The server returned 400
instead of 409, so the guest saw "Not sent". Now returns 409 with the received
byte count and the client resumes.
```

The body says *why*, not just what. Keep each commit buildable, with tests passing.

## Pull requests

1. Open the PR against `main`. The template asks for **what changed, why, how, how it was validated, project rules, and risk and rollback**. Fill it in honestly. "Not tested on a phone" is fine if it's true.
2. **Checks that run automatically:**
   - **Tests:** unit tests on Ubuntu (Python 3.10 and 3.12) and Windows (3.12).
   - **Offline and stdlib guard:** fails on external URLs in `web/`, non-stdlib imports, or a committed `config.json` or `ChhobighorData/`.
3. **Review is manual for now.** The PR owner reviews the diff against the checklist in [.claude/agents/pr-reviewer.md](.claude/agents/pr-reviewer.md). Optionally, ask Claude Code to "use the pr-reviewer agent on PR #N" for a second opinion. The automatic GitHub review (`claude-review.yml`) is **disabled**. To turn it on later, add the `ANTHROPIC_API_KEY` repo secret and run `gh workflow enable "Claude PR review"`.
4. Address every *Blocking* and *Should fix* finding, either with a commit or a reply explaining why not.
5. **Squash and merge** once the checks are green. The PR title becomes the commit on `main`, so keep it in the Conventional Commit format. The branch is deleted automatically.

To get the same review locally before pushing, ask Claude Code: *"use the pr-reviewer agent on my current branch"*.

## Releases

Tag `main` at each stage milestone and before the wedding with the version from `VERSION` in `chhobighor.py`:

```
git tag -a v0.1.0-spike -m "Stage 1: phone upload test"
git push origin v0.1.0-spike
```

Bump `VERSION` in a PR first (`chore(release): v0.2.0`), then tag the merge commit.

## Never commit

`config.json` (the real Wi-Fi password), anything under `ChhobighorData/`, real guest photos, or build output (`dist/`, `build/`). `.gitignore` covers these, and CI double-checks.
