---
name: git-push
description: Pushes committed commits to the remote. If nothing has been committed, runs git-commit first. Use when the user asks to push, git push, or publish commits.
disable-model-invocation: true
---

# Git Push

## PURPOSE
Push commits that are already on the current branch. If nothing has been committed (nothing to push and a dirty tree, or no new commit), commit first, then push. Confirm once for the whole action.

## SAFETY
- Never update git config or skip hooks.
- Never force-push to `main` or `master`. Warn before any force-push on another branch; do not force-push unless the user explicitly asked.
- When committing as part of this flow, follow `../git-commit/SKILL.md` SAFETY, PREFLIGHT (draft message and file list), and APPLY. Do not use git-commit's own confirmation.
- Do not commit or push if the user declined the preview.

## PREFLIGHT
Run in parallel:

- `git status`
- `git branch --show-current`
- `git rev-parse --abbrev-ref @{upstream}` (or note if no upstream)
- `git log @{upstream}..HEAD --oneline` when upstream exists

**Nothing has been committed** if there are no commits ahead of upstream (or no local commit to publish) and there are uncommitted changes. In that case, run git-commit PREFLIGHT (do not ask `Commit these files with this message?` and do not APPLY yet). Continue to PREVIEW with both the commit and the push.

If the tree is clean and there is still nothing to push, stop and say so.

## PREVIEW
Show:

- **Branch:** `<name>`
- **Remote:** `<remote>` (default `origin`)
- **Commits:** the list from `git log @{upstream}..HEAD --oneline` (or all unpushed commits if no upstream). If committing first, include the drafted message as the commit that will be pushed.
- If committing first: **Commit message** and **Files** from git-commit PREVIEW

Ask once:
- Commit needed: `Commit these files with this message and push to <remote>/<branch>?`
- Push only: `Push these commits to <remote>/<branch>?`

Do not commit or push until the user confirms.

## APPLY
After confirmation:

1. If committing first, run git-commit APPLY.
2. If upstream exists: `git push`
3. If no upstream: `git push -u origin HEAD`

Then run `git status` and report remote, branch, and whether the branch is up to date.
