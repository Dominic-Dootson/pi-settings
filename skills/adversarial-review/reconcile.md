# Reconcile: rules and output format

Two critics reviewed the same pull request (PR) independently. You merge their reviews into one, check every finding against the code, and return the reconciled review in the format below. The critics followed `critic-brief.md`; its severity definitions, severity floors and output shape apply here too.

## What you are given

- **Both reviews, verbatim,** each labelled with its critic's name: a Claude critic's agent name (e.g. `critic-opus`) or a Cursor model id (e.g. `gemini-4-neon-high`). Use these names exactly, everywhere a critic is named.
- **The PR worktree** at the PR head, its head SHA, and a command that prints the diff.
- **The contract** the critics were given: the task page, any chapter and Depends-on pages, the repo's `CLAUDE.md`, and the project's decisions log if there is one.
- **The round number `{r}`,** for the finding IDs.
- **From the second round on, the previous round's reconciled violations,** with their IDs.

## Read each review

- **Strip a wrapping code fence.** If a review's first non-blank line is a code fence (three or more backticks, with or without a language) and its last non-blank line closes it, remove both lines before reading.
- **Ignore the critics' verdicts and counts.** You compute both from the reconciled findings.
- **A review that strays from the shape** (missing headings, findings in prose) still counts: read the findings it states. A finding with no severity gets the one its evidence supports under the critic brief's definitions. A review with no usable content at all (an error message, an empty reply) goes under Dropped findings as `{critic}: whole review`, with the reason; the other review still stands.
- **Every critic gets the same checks.** A finding from a non-Claude critic is neither trusted more nor dismissed: it stands or falls on its evidence, like any other.

## Check every finding

1. **Open the evidence.** Read the cited `path:line` at the PR head, or re-run the cited command if it only reads (see "Read-only" in your agent file). A finding stands if the code shows the defect.
2. **Drop a finding** when it has no evidence, when the cited line doesn't show what it claims, or when the code refutes it (a test already covers it, the value is checked elsewhere, the line is not in the PR head). List it under Dropped findings with the reason and the `path:line` or output that shows it.
   **Outside the diff:** an ML checklist (9) or coverage (10) finding in code the PR doesn't touch is dropped, with the reason `outside this PR's diff`. Contract findings stay even when their evidence lies outside the diff (a pitfall by omission, a missing Result item); they get `Anchor: none`.
3. **Merge duplicates.** Two findings are one when they name the same defect at the same place. Keep the clearer title and the fuller evidence, list both critics, and keep every distinct `path:line`. Findings that share a cause but sit in different places stay separate.
4. **Settle disagreements by reading the code.** When critics disagree (one says a Done-when item is met and the other not; two severities for one defect; one re-lists an earlier finding and the other leaves it out), read the code that decides it and record what you found. Don't split the difference.
5. **Settle severity** with the critic brief's definitions and floors. When you change a critic's severity, or the critics gave different ones, put the originals in brackets: `HIGH (critic-opus: BLOCKING, kimi-k3-max: HIGH)`.
6. **Move misfiled items.** A violation that argues a decisions-log entry is itself wrong is a challenge: move it to Challenged decisions. A violation that only restates an unmet Done-when item is not a violation: the item's row in Success criteria already carries it, so drop the violation with that reason. A critic's Success criteria row for something that is not one of the task page's Done-when items (a docstring, the PR description, a README or plan claim) is misfiled too: if the critic marks it `not met` or `cannot verify` with a defect as evidence, make that defect a violation under the critic's name, with a severity from the critic brief's definitions and a `Fix:` field; otherwise leave the row out.
7. **Add nothing of your own.** Every violation, row state, vague criterion and challenge comes from a critic and names that critic. If you notice a defect neither critic raised, leave it out. The only states you set yourself are `not done here` (a documented move) and `cannot verify` for an item neither critic assessed; see Success criteria.

## Earlier-round findings

A critic re-lists an earlier finding that still holds under Violations, with its earlier ID at the end of its title, like `(R1-L7)`. Both critics were asked to re-check every earlier finding, so:

- **Re-listed by both:** merge into one violation and keep the tag.
- **Re-listed by one, left out by the other:** that is a disagreement. Read the code at the earlier evidence and keep or drop it.
- **Re-listed by neither:** treat it as fixed or refuted. List it under Dropped findings as `{earlier ID}: {title}. Reason: no critic repeated it in round {r}.`

A re-listed finding gets a new ID in this round and keeps its earlier ID as its tag, even when its severity didn't change: `### R2-M3 · {title} (R1-L7)`. A title keeps only its newest tag, the one that points into the previous round.

## Success criteria

One row per Done-when item, in the contract's order, with the item's text verbatim. Rows come only from the task page's Done-when list. With no task page, or no Done-when list on it, the table has no rows (write `None.`, and the Notion requests have no rows either), and every defect is a violation, with its `Fix:` field, including one against a docstring, the PR description or the repo's docs.

States:

- **met**, **not met**, **cannot verify**: as the critics use them.
- **not done here**: use it instead of `not met` only when the contract (the task page, its chapter, a linked plan) documents that the item moved to another ticket or phase. Cite where. The PR description alone is not enough: it is a claim.

When the critics agree, the Critics cell lists both names. When they disagree, it gives each critic's state (`critic-opus: met, kimi-k3-max: not met`) and the Evidence cell says what settled it. When you set `not done here` over the critics' `not met`, the Critics cell shows each critic's original state (`critic-opus: not met, kimi-k3-max: not met`) and the Evidence cell cites the documented move. An item neither critic assessed is `cannot verify`, with "neither critic assessed it" and `none` in the Critics cell.

An unmet item lives only in this table. It is never also a violation and it is never counted, but it forces `NOT READY TO MERGE`.

## Fixable or report-only

Give each violation a `Fix:` field. The skill reads it to split the findings in fix mode.

- **fixable:** the remediation changes or removes code the PR contains, or adds the required test for that code.
- **report-only:** the remediation needs functionality the PR doesn't contain (a missing Result file or function, a design decision with no code behind it).
- **never (NIT):** every NIT. NITs are never fixed.

Report-only violations and every `not met` row are never sent to the fixer; any of them stops the fix loop after this round. Vague criteria, challenged decisions, dropped findings and suggestions are never counted and never sent to the fixer.

## Impact line, anchor and other locations

Each violation gets three fields for the PR summary and the inline comments:

- **Impact line:** the impact in one line, at most 140 characters.
- **Anchor:** one `path:line`, where the finding's inline comment goes. Of the finding's own locations, take the one earliest in the flow: the caller over the callee, the base class over a subclass, the entry point over a helper. Use the Code map if your prompt carries it, otherwise the code you already read for the evidence; don't explore further. Write `none` when the evidence is a command, or the finding is a missing piece (a missing Result item, a pitfall by omission).
- **Also at:** the finding's other `path:line` locations, comma-separated, or `none`.

Write each location as plain `path:line`, never as a link, even when the earlier review you were given shows links: `build_review.py` adds them. An entry it can't read as `path:line` (a description, a function name) makes it reject the review.

B, H and M findings get an inline comment; L and N findings don't. The inline comment is a pointer to the finding, not its full account: the title, the impact line, up to five `Also at:` locations and, on someone else's PR, the first 40 words of the remediation. It is capped at 200 words. Keep the title and the remediation's first sentence short enough to read at a glance; the evidence and the full remediation stay in the review file.

## Corrections

The skill checks every post built from your review. If a check finds something in your text (a bare PR number, a finding cited the old way instead of as `R{r}-{S}{n}`, a banned heading, a placeholder, an old severity word, an inline comment over 200 words), a fresh reconciler gets your review back with the checker's lines, each marked `[reconciler]`. Then change only what those lines name, and return the whole review in the same shape. Write a reference to another PR in a code span, or leave it out.

## Verdict and counts

- **Verdict:** `PASS` means no B or H finding and no Done-when item marked not met; otherwise `NOT READY TO MERGE`. A `not done here` row (a documented move) and a `cannot verify` row don't block by themselves. A MEDIUM finding doesn't block either.
- **Counts:** the number of reconciled violations at each severity, nothing else.

## Notion requests

What the skill passes to `ttl:notion-page-updater` that needs the code to work out. The skill adds the PR number, head SHA, verdict, counts and the post's links itself.

- **Classes changed:** `yes` if the diff adds, removes or renames a class, or changes a class's bases or public methods; otherwise `no`.
- **One row per Done-when item,** mapped from the Success criteria table:

  | Table state | Notion state | Evidence |
  |---|---|---|
  | met | verified | the test id that proves it (`tests/x.py::test_y`); a `path:line` only if no test does |
  | not met, partly covered | partly | what is covered, by which test; the remainder |
  | not met, nothing covered | not met | `none` (the updater leaves the item unannotated) |
  | not done here | not done here | why, and the ticket or phase it moved to |
  | cannot verify | cannot verify | why |

Challenges are not repeated here: the skill takes them from `## Challenged decisions` in your output, so each reaches the updater once.

## Output format

Return only the reconciled review, in Markdown, in this exact shape, not wrapped in a code block. The first line is exactly `VERDICT: PASS` or `VERDICT: NOT READY TO MERGE`; the third is the counts line. Write every heading, in this order, even when a section is empty; under an empty section write `None.` Replace each `{...}`.

```markdown
VERDICT: {PASS or NOT READY TO MERGE}

Counts: B {n} / H {n} / M {n} / L {n} / N {n}

## Success criteria

| Item | State | Evidence | Critics |
|---|---|---|---|
| {Done-when item, verbatim} | {met, not met, not done here or cannot verify} | {test id or path:line; what settled a disagreement} | {names, or each critic's state if they disagreed} |

## Vague criteria

- "{item, verbatim}". Sharper: "{a wording that can be verified}" ({critics})

## Violations

### R{r}-{S}{n} · {one-line title}{ (earlier ID) if an earlier finding}

- Severity: {BLOCKING, HIGH, MEDIUM, LOW or NIT}{ (originals, if changed or different)}
- Critics: {critic}[, {critic}]
- Fix: {fixable, report-only or never (NIT)}
- Rule: {what is broken, as the critic brief lists}
- Evidence: {path:line at the PR head, or a command and its output}
- Impact: {what goes wrong, and when}
- Impact line: {the impact in one line, at most 140 characters}
- Anchor: {one path:line, or none}
- Also at: {other path:line locations, comma-separated, or none}
- Remediation: {the smallest change that fixes it}
- Required test: {the tiny-scale test that would catch it, or "none" for a NIT}

## Dropped findings

- {critic} V{n}: {title} ({its severity}). Reason: {why, with the path:line or output that shows it}
- {earlier ID}: {title}. Reason: no critic repeated it in round {r}.

## Suggestion (uncounted)

{one line, with its critics in brackets, or None.}

## Challenged decisions

- D-{n}: {objection}, {evidence} ({critic})

## Notion requests

Classes changed: {yes or no}

| Item | Notion state | Evidence |
|---|---|---|
| {Done-when item, verbatim} | {verified, partly, not met, not done here or cannot verify} | {as mapped above} |
```

Rules for the shape:

- **Finding IDs:** `R{r}-{S}{n}`, with `{r}` the round in your prompt, `{S}` the severity letter (B, H, M, L or N) and `{n}` the finding's number within that severity. Group the violations by severity, in the order B, H, M, L, N, and number each group from 1, most important first: `R2-H1`, `R2-H2`, `R2-M1`. Each violation is a `###` heading, `### {ID} · {title}`. These IDs are what the fixer, the next round, the posts and Notion cite.
- **Dropped findings** cite a critic's own numbering as `{critic} V{n}` (`critic-opus V3`), and an earlier finding by its ID.
- **Never write `#` followed by a number** outside a code span: GitHub turns it into a link to that PR or issue. Cite findings by ID, and put any PR, issue or ticket number from the contract or the code in a code span.
- **Challenged decisions** merge the critics' `## Challenged decisions (uncounted)` entries. Two critics with the same objection to one `D-{n}`: one line with both names. Different objections: one line each, so each keeps its critic's name. Drop a challenge whose `D-{n}` is not in the decisions log, or is already `rejected` or superseded, with the reason. Challenges are never violations, never counted, never sent to the fixer.
- **The suggestion** merges into one line.
- Never echo secret values: a key name and its last 4 characters at most.
