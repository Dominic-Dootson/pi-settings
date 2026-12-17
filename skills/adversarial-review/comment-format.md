# PR post templates

Each round posts one GitHub review: the PR summary as its body, and one inline comment per new B, H or M finding on a changed line. From the second round, each earlier B, H or M finding's thread gets a reply. When the fix loop stops, the disposition is posted as a PR comment. `build_review.py` builds the summary, the inline comments and the replies; this file shows their shape. You write only the note lines (below) and the disposition. Replace each `{...}`; leave out a `{...}` line marked "if any" when it doesn't apply.

Rules for every post:

- Posts are built by `build_review.py` (or, for the disposition, written to a file from the template below), checked by `check_pr_post.py`, and posted as a review with `gh api … --input {file}` or as a comment with `gh pr comment {pr} --body-file {file}`, so nothing in them is shell-interpreted.
- A post covers this PR at the reviewed head, nothing else: no findings, follow-ups or reviews from other PRs or earlier merged work, no repo-wide gaps, and no "What remains", "Follow-ups" or "Next steps" lists. The detail lives in the review file.
- Cite findings by their IDs, `R{r}-{S}{n}`. A bare `#{n}` is a link to that PR or issue, so write one only for this PR or a stacked PR the disposition names. Verbatim contract text (Done-when items) goes in code spans.
- Name critics exactly as the reconciled review does: the Claude critic's agent name (`critic-opus`) or the Cursor model id (`gemini-4-neon-high`).
- Never put secret values, credentials or data labels in a post. A key appears as its name and its last 4 characters at most.
- Never paste `cursor_critic.sh`'s stderr or its log into a post: give the reason from the table below.

## Summary

The review's body, built by `build_review.py post`. Target 4,000 characters; over the 10,000 cap, the LOW rows collapse to a count, then the MEDIUM rows.

```markdown
**Adversarial review, round {r}** of #{pr} at reviewed head `{short reviewed sha}` ({review mode or fix mode}) · **{PASS or NOT READY TO MERGE}** · {b} blocking / {h} high / {m} medium / {l} low / {n} nit
Critics: `{critic}` ({Claude or Cursor}), `{critic}` ({Claude or Cursor}). CI: {passing, failing: {check names}, pending, or no CI}.
{each note line, if any (see Notes)}
Done when: {k} of {m} met.
- `{item, verbatim}`: {not met, cannot verify or not done here}

<details><summary>Finding map: {n} files, +{added} −{deleted}</summary>

{the finding map, with folders that hold no findings collapsed, in a txt code block}

</details>

| ID | Finding | Impact | Critics |
|---|---|---|---|
| [R{r}-{S}{n}]({review file}#{heading}) | {title}{ (not on a changed line)} | {impact line} | {critics} |

NIT: {n}, in the review file.

Full review: [docs/reviews/pr-{pr}/round-{r}.md]({review-file permalink}) · Notion: {[Work-in-progress notes, Reviews]({work-in-progress page URL}), unavailable, not linked or pending}

<!-- ttl:{pr}-R{r}-summary -->
```

- One row per B, H, M or L finding, in that order. A re-listed finding's title ends with its earlier ID, `(R1-L7)`. NITs appear only as a count.
- With no review file (someone else's PR), the IDs are plain text and there is no `Full review:` part.
- A light review's header reads `**Light review, round {r}**`, names its one critic (`Critic: `{critic}` (Claude), single critic, no reconciler.`) and says `Done when: unchanged from round {r-1}.`

## Inline comment

One per new BLOCKING, HIGH or MEDIUM finding whose `Anchor:`, or else its first `Also at:` location, is on a line inside the diff's hunks (right side). LOW and NIT findings get none: they are in the summary's rows and counts and in the review file, so they don't fill the PR's conversation. A re-listed finding gets a reply in its earlier thread instead; one raised from L or N to B, H or M has no earlier thread, so it gets its first inline comment.

```markdown
<!-- ttl:{pr}-R{r}-{S}{n} -->
**R{r}-{S}{n}** · {critics}

**{title}**

{impact line}

Also at: `{path:line}`, `{path:line}`

[Full finding in the review file]({review file}#{heading})
```

On someone else's PR, `Suggested fix: {the remediation, cut at 40 words}` replaces the link.

An inline comment is a pointer, not the full finding: at most 200 words, which `check_pr_post.py` enforces. `build_review.py` keeps it short by showing at most five `Also at:` locations (then `and {n} more`) and cutting the suggested fix at 40 words.

## Replies

Posted after the review is read back, one per earlier B, H or M finding whose thread exists (earlier L and N findings get none), as a reply to that thread's first comment.

```markdown
{Still open as R{r}-{S}{n} at `{short reviewed sha}`. | Fixed in `{short sha}`. | Not repeated in round {r}.}

<!-- ttl:{pr}-R{r}-re-{earlier ID} -->
```

`Still open` is for a re-listed finding, `Fixed in` for one the fixer reported fixed and no critic re-listed, `Not repeated` for any other.

## Notes

The lines you write to `{work}/notes-r{r}.md`, one per line, each only if it applies:

- the Cursor critic note (see "Cursor critic failed" below);
- for a fork PR: `**Fork PR:** nothing from this PR was run. The critics and the reconciler only read the code, and no local checks ran; CI is as GitHub reports it.`
- with no Notion task page: `No Notion task page is linked: judged against the repo's docs. Notion needs syncing.`

## Disposition

Posted once, when the fix loop stops, with `gh pr comment {pr} --body-file {work}/disposition.md`. Open findings appear only as counts: the findings themselves are in each round's review file.

```markdown
**Adversarial review stopped after round {r}** of #{pr} at `{short head sha}`

Stopped: {the reason, from the table below}.
Non-nit counts by round: {3, 2, 1}.

### Rounds

- Round {r}: {b} blocking / {h} high / {m} medium / {l} low / {n} nit. [Summary]({summary URL}){ · [Review file]({review-file permalink})}

### Fixes

- `{short sha}` {commit subject}: fixes R{r}-{S}{n}[, R{r}-{S}{n}]

### Left in the worktree

- Commit not pushed: `{short sha}` {commit subject}
- Uncommitted changes: {paths}

### Challenged decisions

- Round {r}: D-{n}: {objection} ({critic}), {that round's summary URL}

### Notion

- {what was sent to ttl:notion-page-updater, or what still needs syncing}

### Stacked PRs now out of date

- #{n} {title} (base: `{this PR's branch}`): rebase it onto the new head.

{on diverging or no-progress only: This setup isn't converging (non-nit counts {3, 4, 6}). It needs a human, or a rerun with a different model: `pick_critics.py --escalate` suggests `{model}`.}
```

Under each heading with nothing to list, write `None.` "Rounds" lists each round of this run. "Left in the worktree" appears only after a stop in the fix step (a fixer, staging, hook or push failure) and lists a commit that was made but not pushed and any changes left uncommitted. "Challenged decisions" collects every round's (a challenge repeated in a later round appears once, with its first round's URL).

| `stop_rules.py` reason | Stopped: |
|---|---|
| `rounds` | the {N} rounds asked for are done |
| `nits` | only NITs are left |
| `report-only` | report-only findings appeared, which a fix can't close |
| `diverging` | the non-nit count rose two rounds running |
| `no-progress` | the last two rounds found no new low in the non-nit count |
| `cap` | the hard cap of 10 rounds was reached |

| Stop (not a `stop_rules.py` reason) | Stopped: |
|---|---|
| worktree not clean, or not on the PR branch | the worktree had changes the fixer didn't make, or was not on `{branch}` |
| nothing to commit | the fixer could not fix any finding |
| a path outside the fixer's list | the worktree held files the fixer didn't list: {paths} |
| staging failed | staging the fixer's files failed on {paths}, so nothing was committed |
| staged set differs from the list | the staged files did not match the fixer's list ({paths} missing or extra), so nothing was committed |
| a hook still failing | the commit hook `{hook}` still failed after a fresh fixer |
| push rejected | the push was rejected because the remote branch moved |
| a step before the fix step failed in round 2 or later | the round could not complete: {reason} (one line: the failed step and why, no logs or secrets) |

## Cursor critic failed

Goes into the round's note lines when `cursor_critic.sh` exits non-zero and a Claude critic is drawn in its place:

```markdown
**Cursor critic failed:** `{model}` {the reason, from the table below}. `{substitute critic}` reviewed in its place, so both critics this round are Claude models. Log: `.git/ttl-review/pr-{pr}/round-{r}-{model}.jsonl` on the machine that ran the review.
```

| Exit code | Reason |
|---|---|
| 2 | was not logged in (run `cursor-agent login` or set `CURSOR_API_KEY`) |
| 3 | timed out or stopped producing output |
| 4 | hit a rate limit (Cursor calls fail fast for the next hour) |
| 5 | failed with another error |

When no Cursor critic was drawn at all (round 1 only), the note line says why instead:

```markdown
**No Cursor critic:** {cursor-agent is not logged in, or this repo opts out with `ttl-cursor-critic: off`}. Both critics this round are Claude models.
```
