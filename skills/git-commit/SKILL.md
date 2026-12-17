---
name: git-commit
description: Stages and commits the current working tree after showing branch, commit message, and files. Use when the user asks to commit, git commit, or save changes; or when git-push finds nothing to push.
disable-model-invocation: true
---

# Git Commit

## PURPOSE
Quick add and commit of the current repo's changes. Show branch, proposed message, and files, then commit only after confirmation.

## SAFETY
- Never update git config, skip hooks, or use `git add -i` / `git rebase -i`.
- Never commit secrets (`.env`, credentials, keys). Warn and leave them unstaged.
- Never amend unless the user asked, HEAD was created in this session, and the commit has not been pushed.
- Do not push.

## PREFLIGHT
Run in parallel:

- `git status`
- `git diff` and `git diff --cached`
- `git log -5 --oneline`
- `git branch --show-current`

If there is nothing to commit, stop and say so.

Draft a 1–2 sentence message that states **why**, matching recent `git log` style.

## PREVIEW
Show:

- **Branch:** `<name>`
- **Commit message:** the drafted message
- **Files:** a simple list of paths that will be added (new, modified, deleted)

Ask: `Commit these files with this message?`

Do not stage or commit until the user confirms.

## APPLY
After confirmation:

1. `git add` only the listed files.
2. Commit with a HEREDOC (no `-i`):

```bash
git commit -m "$(cat <<'EOF'
<message>

EOF
)"
```

3. Run `git status` and report the new commit hash, branch, and remaining dirty files if any.
