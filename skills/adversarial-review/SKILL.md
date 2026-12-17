---
name: adversarial-review
description: Adversarial review of an open GitHub pull request, judged against its Notion task page. Use when the user says "review PR N" (review mode, two critics from different model families in fresh contexts via Pi subagents, then a reconciled review posted as one PR review, a short summary with inline comments, and a Notion update) or "review and fix PR N", or asks to fix a PR's bugs (fix mode, for the PR author only, the same review followed by a capped loop of fixes and re-reviews and a disposition comment), or "light review PR N" (one critic re-checks only the commits since this skill's last review of the PR).
---

# Adversarial PR review

You orchestrate. Critics find what is wrong, the reconciler merges their reviews, the fixer fixes, the Notion updater writes Notion. You dispatch each of them yourself, from this top-level session, via `subagent` with a fresh context (never `fork: true`), instructing each to read its role file under `{skill}/agents/` first, and closing completed `subagent` blocks promptly with `rex_finish` after reading their handoff. You never edit code, never write to Notion and never merge a PR.

`{skill}` is this skill's directory (`/home/ernie/.pi/agent/skills/adversarial-review`).

Read these files when their step comes, and hand them to agents by path or verbatim; never paraphrase them:

- `{skill}/critic-brief.md`: the critics' method and output shape.
- `{skill}/ml-checklist.md`: appended to every critic's brief.
- `{skill}/reconcile.md`: the reconciler's rules and output shape.
- `{skill}/comment-format.md`: the shape of every PR post (summary, inline comments, replies, notes, disposition). Follow it exactly.
- `{skill}/others-pr.md`: only on someone else's PR (step 0.3). It lists what changes in steps 1, 4, 7, 8 and Finish.
- `{skill}/agents/{role}.md`: role discipline for `critic`, `review-reconciler`, `review-fixer`, and `notion-page-updater`.

## Rules

- Run git as `git -C {dir} ...`; never `cd` to run git.
- Worktrees go only at `{root}/.worktrees/{name}`.
- Never merge a PR. Never `--no-verify`. Never plain `--force`; every push is a normal push (fix mode's fixes, and the review-file commit on your own PR).
- Never touch uncommitted work: never stash, reset, pull or switch a worktree that has changes you didn't make. Stop and say why instead.
- Never run anything that needs a GPU, network or real data.
- Never echo secret values in chat, briefs or comments: a key name and its last 4 characters at most.
- Write every multi-line text (briefs, contract, comments, commit messages) to a file under `{work}` and pass its path; never inline it in a command.
- Never edit or delete a posted comment (no `gh pr comment --edit-last` or `--delete-last`, no `gh api` edit); a correction goes in a new comment.
- Build, check and post are separate Bash calls, never chained (`&&`, `;`, pipes). Post only after `check_pr_post.py` exits 0. After posting, read the post back with `gh api` and run `check_pr_post.py --kind readback`; a mismatch goes to the user and is never "fixed" with another post.
- Check every commit message you write with `check_pr_post.py --kind commit` before committing.
- The run is one pass. Never schedule wakeups, timers, loops or background re-runs of this skill (`ScheduleWakeup`, `/loop`, cron); wait for subagents through their own notifications. When the run ends (Finish, or a stop), it ends: nothing re-enters it.
- Show progress in chat, one line per step.

Placeholders: `{pr}` PR number, `{repo}` the repo's `owner/name`, `{root}` main checkout, `{wt}` the PR worktree, `{base}` and `{branch}` the base and head branch names, `{work}` this run's temp folder. `{r}` is the PR's round, used in finding IDs, file names, markers and headers (step 1.7); `{k}` is this run's round, from 1, and "round 1" or "first round" in this file means `{k}` = 1. `{reviewed}` is the commit the critics review: the diff, the review's `commit_id`, the review file's links and the finding map use it. `{tip}` is the branch tip after the review-file commit (step 7.4): the fixer and the next round's `{reviewed}` use it.

**Your own PR** is one whose `author.login` is `gh api user --jq .login` and that is not from a fork (`isCrossRepository` false). Any other PR is **someone else's**: read `others-pr.md` after step 0.3. The steps below describe your own PR.

## 0. Mode and setup

1. **Mode.** Match "light review PR N" first: it is **light review mode** (see that section). "review PR N" is **review mode**. "review and fix PR N", or anything asking to fix the PR ("can we fix potential bugs in PR #123?"), is **fix mode**.
2. **Setup**, from inside the PR's repo:
   - `gh auth status` succeeds; otherwise stop and say to run `gh auth login`.
   - `git rev-parse --path-format=absolute --git-common-dir` prints `{root}/.git`; `{root}` is its parent.
   - `mktemp -d "${TMPDIR:-/tmp}/ttl-review.XXXXXX"` prints `{work}`.
   - `gh pr view {pr} --json state,url,title,body,author,isCrossRepository,baseRefName,headRefName,headRefOid` gives `{base}`, `{branch}`, `{reviewed}` (from `headRefOid`), the PR URL and the PR description.
   - `gh repo view --json nameWithOwner --jq .nameWithOwner` gives `{repo}`, which must name the same `owner/name` as `git -C {root} remote get-url origin` (SSH or HTTPS form, without `.git`). Otherwise stop: `gh` targets another repo than `origin` (common in fork setups), so the fetch and push would miss the PR.
3. **Author check.** Compare `gh api user --jq .login` with the PR's `author.login`, which says whether this is your own PR. In fix mode, if it is someone else's PR (a fork PR included), switch to review mode and say why.
4. **Fork PR** (`isCrossRepository` is true): run nothing from the PR, since its code would run with your credentials in reach. Write `{work}/fork.md`, which goes into every critic brief (step 4) and the reconciler's prompt (step 6); step 3 skips local checks but still reads CI; every round's note lines (step 7) carry the Fork PR line.

   ```markdown
   ## Fork PR

   This PR comes from a fork. Run nothing from it: no tests, scripts, builds or installs. Read the code and cite `path:line`; what only a run could show is "cannot verify".
   ```

5. **Stopping condition (fix mode).** Ask this one question and nothing else: "Stop after how many review rounds (1 to 10), or when only nits are left? Fixes happen between rounds, so with 1 round no fixes are made, and none are made either if round 1 finds an unmet Done-when item or a report-only finding." It becomes `--mode rounds:N` or `--mode until-nits`. `rounds:N` counts review rounds; the last one is review-only, so `rounds:1` is a review with no fixes.
6. If the invoking brief says "return Notion requests", remember it for step 8.

## 1. Preflight and checkout (first round only)

1. The PR's `state` is `OPEN`. Otherwise stop and say why.
2. **Notion.** Call one read-only Notion tool via `codemode` (`mcp__notion`, e.g. `notion-get-self`). If it fails, tell the user Notion MCP is unavailable/unauthenticated and go on without Notion: the contract falls back to repo docs (step 2) and step 8 is skipped and reported.
3. **Ignore `.worktrees/`.** If `git -C {root} check-ignore -q .worktrees/pr-{pr}` fails, append the line `.worktrees/` to `{root}/.git/info/exclude`.
4. **Fetch:** `git -C {root} fetch origin {base} pull/{pr}/head` (your own PR: also `{branch}`). This updates `origin/{base}` and makes `{reviewed}` available.
5. **Check out.** `{wt}` is `{root}/.worktrees/pr-{pr}` unless fix mode finds the branch in another worktree. If that path already exists, reuse it only if it is a registered worktree (a `worktree {root}/.worktrees/pr-{pr}` entry in `git -C {root} worktree list --porcelain`) and clean (`git -C {wt} status --porcelain` prints nothing). Otherwise stop and report: on a plain folder, `git -C {wt}` would act on the main checkout.
   - **Review mode:** detached at `{reviewed}`. Path exists: `git -C {wt} switch --detach {reviewed}`. Else `git -C {root} worktree add --detach {wt} {reviewed}`.
   - **Fix mode:** find a worktree holding the branch: a `branch refs/heads/{branch}` entry in `git -C {root} worktree list --porcelain`.
     - Found: use it as `{wt}` only if it is clean and level with the remote branch (`git -C {wt} rev-parse HEAD` equals `{reviewed}`). Otherwise stop and say which: uncommitted changes, or ahead of or behind the PR.
     - Not found, and `{root}/.worktrees/pr-{pr}` already exists (an earlier review; it passed the check above): switch it. With a local branch (`git -C {root} rev-parse --verify --quiet refs/heads/{branch}`), that branch must equal `{reviewed}`, or stop; then `git -C {wt} switch {branch}`. Without one, `git -C {wt} switch --track -c {branch} origin/{branch}`.
     - Not found, no such path, and a local branch exists: it must equal `{reviewed}`, or stop. Then `git -C {root} worktree add {root}/.worktrees/pr-{pr} {branch}`.
     - Not found, no such path, no local branch: `git -C {root} worktree add --track -b {branch} {root}/.worktrees/pr-{pr} origin/{branch}`.
   - **After every checkout**, in both modes: `git -C {wt} rev-parse HEAD` equals `{reviewed}`. Otherwise stop and say the PR moved during setup; rerun.
6. **The diff command** for the run, `{diff}`: `git -C {wt} diff origin/{base}...{reviewed} -- . ':(exclude)docs/reviews'` (with `{reviewed}` updated after each fix). It leaves out the review files: earlier verdicts would anchor the critics.
7. **Round numbers.** `{r}` starts at 1 + the highest round found in any of these (none means 1):
   - the review files at `{reviewed}`: `git -C {wt} ls-tree --name-only {reviewed} docs/reviews/pr-{pr}/` lists `round-{i}.md`; count only `round-1` up to the first missing number, so a stray `round-999.md` can't move the numbering;
   - the local copies `{root}/.git/ttl-review/pr-{pr}/round-{i}.md`;
   - the markers `ttl:{pr}-R{i}-` in the bodies printed by `gh api --paginate repos/{repo}/pulls/{pr}/comments --jq '.[].body'` and `gh api --paginate repos/{repo}/pulls/{pr}/reviews --jq '.[].body'`. Posts in the old format, before finding IDs, count as no earlier round.

   When `{r}` > 1, the earlier round's full review, `{work}/round-{r-1}.md`, is its file at `{reviewed}` (`git -C {wt} show {reviewed}:docs/reviews/pr-{pr}/round-{r-1}.md`), else its local copy; with neither, the critics get no earlier findings.

## 2. Gather the contract (first round only)

Collect as text, then write it with headings to `{work}/contract.md`:

- the task page linked in the PR body (a Notion URL), fetched with the Notion tools;
- its chapter page, found by walking up the task page's ancestors;
- the tasks under its "Depends on", looked up by title in the same tasks database;
- only the chapter subpages the task page refers to;
- the repo's `CLAUDE.md` on the base branch, `git -C {root} show origin/{base}:CLAUDE.md` (a missing file means none);
- the project's decisions log, if that `CLAUDE.md`'s `## Notion` block names one under `Decisions log:`: a Notion page (fetch it) or a repo path (`git -C {root} show origin/{base}:{path}`). Include it whole. Only entries with status `accepted` bind the code; `rejected` and `superseded by D-{m}` entries don't (the critic brief says so).

From the same `## Notion` block, read `Work-in-progress page:` (the summary's Notion link, step 7) and `Code map:`. If Notion is available and the Code map key is set, fetch that page once into `{work}/codemap.md` for the reconciler's anchors.

Read `CLAUDE.md` (its `## Notion` block, its `Decisions log:` key) and a repo-path log at the base branch, never at the PR head: a PR can't rewrite the rules it is judged by. The diff still shows the PR's edits to them.

**No Notion task page** (none linked, or Notion unavailable): use the repo's docs instead (README, `docs/`, the plan the PR names), put the "No Notion task page is linked" note line in every round's notes (step 7), and add one "Notion needs syncing" item for step 8: `PR #{pr} links no task page`, or `Notion was unavailable when PR #{pr} was reviewed`.

Write the PR description to `{work}/pr-description.md` under a `## PR description (claims to verify)` heading: critics get it only as claims to verify. Never pass the author's comments, your own opinion of the PR, or a summary of it.

## 3. CI first (every round)

- Read `gh pr checks {pr}`: passing, failing (which checks), pending, or no CI. It exits 0 when all pass, exit 8 when some are pending, and 1 when some fail or none are reported (`no checks reported`): these exits are states, not errors. The state goes in the summary's `CI:` line, and to the critics as `{work}/ci-r{r}.md`: a `## CI` heading and one line (the state, and the failing checks' names).
- Run checks locally only if there is no CI or the user asks, and then only the CI-equivalent command (from `.github/workflows/` or `CLAUDE.md`), in `{wt}`. For a fork PR, skip local checks even then; the Fork PR line says so.

## 4. Critic brief and the draw (every round)

1. **Previous findings** (when `{r}` > 1). The earlier round's review is `{work}/reconciled-r{r-1}.md` from this run, or in the run's first round `{work}/round-{r-1}.md` (step 1.7). Write `{work}/prev-r{r-1}.md`: a `## Findings from round {r-1}` heading, then that review's `## Violations` section verbatim.
2. **The brief.** Build `{work}/brief-r{r}.md` with Bash, in this order (drop `fork.md` unless the PR is from a fork, and the last file when there are no previous findings):

   ```bash
   cat {skill}/critic-brief.md {skill}/ml-checklist.md {work}/contract.md {work}/pr-description.md {work}/ci-r{r}.md {work}/fork.md {work}/prev-r{r-1}.md > {work}/brief-r{r}.md
   ```

3. **Draw:** `python3 {skill}/scripts/pick_critics.py --round {k}`. It prints one JSON line, `{"critics": [{"model": "...", "family": "..."}, {"model": "...", "family": "..."}]}`, always drawing two models from distinct families on Radius. Exit 2 means bad input: show its stderr and stop.
4. **Critic names**, used everywhere a critic is named: the critic's `{model}` id (e.g. `claude-opus-5-5`, `gpt-6.3-astra`, `mistral-large-4`). Pass `--critic {model}:{family}` to `build_review.py`.

## 5. Run both critics in parallel (every round)

Start both in the same message via `subagent` with `name: "critic-{model}"`, `model: "{model}"`, `cwd: "{wt}"`, fresh context (no `fork: true`), and only this task:

```text
Review PR #{pr}. First read {skill}/agents/critic.md and {work}/brief-r{r}.md in full and follow them exactly.
The code: the worktree {wt}, at {reviewed}. The diff: {diff}
```

Close each completed `subagent` block with `rex_finish` after reading its output.

**If a critic fails:** draw a substitute with `python3 {skill}/scripts/pick_critics.py --round {k} --substitute --exclude {failed model} --exclude {other critic's model}`, dispatch it the same way, and add a one-line note to `{work}/notes-r{r}.md` naming the failed model and its substitute.

## 6. Reconcile (every round)

Dispatch a fresh `subagent` (`name: "review-reconciler"`, `cwd: "{wt}"`, no `fork: true`) with a task carrying:

- "Read `{skill}/agents/review-reconciler.md` and `{skill}/reconcile.md` first and follow them. The critics followed `{skill}/critic-brief.md`."
- Both reviews verbatim, each under its own line `=== Review by {critic name} ===`.
- The round `{r}`, for the finding IDs.
- The worktree `{wt}`, the head SHA `{reviewed}` and the diff command `{diff}`.
- The contract: the path `{work}/contract.md`.
- When there are previous findings: the path `{work}/prev-r{r-1}.md`.
- If step 2 fetched it: the Code map, the path `{work}/codemap.md`, for the anchors.
- For a fork PR: "Read `{work}/fork.md` and follow it: run no test or command from the PR."

Write its reply verbatim to `{work}/reconciled-r{r}.md`. If it has no `VERDICT:` first line or no `Counts:` line, dispatch a fresh reconciler with the same prompt plus what was missing; if that reply fails too, stop and report.

From the reconciled review, read:

- the `Counts: B {b} / H {h} / M {m} / L {l} / N {x}` line: this round's **non-nit count** is b + h + m + l;
- each violation's `Fix:` field: `fixable`, `report-only` or `never (NIT)`;
- the Success criteria rows whose State is `not met`. The rows exist only for the task page's Done-when items: with no task page, or no Done-when list on it, there are none, and every defect is a violation, which its `Fix:` field gates;
- **report-only seen** this round: any `Fix: report-only` violation or any `not met` row;
- the `## Challenged decisions` and `## Notion requests` sections. Keep each round's challenges with that round's summary URL (step 7): in fix mode, steps 8 and 10 take `## Challenged decisions` from every round, not only the last.

## 7. Build, check and post (every round, before any fix)

Each step runs only after the one before it succeeded. When a check fails, its exit code says what to do:

- **Exit 3:** every reason is marked `[reconciler]`: a bare PR number, an old-style finding reference, a banned heading, a placeholder, an old severity word, an inline comment over 200 words. All of them are in the reconciled review's text. Dispatch a fresh `review-reconciler` `subagent` with step 6's prompt, plus `{work}/reconciled-r{r}.md` and the checker's stderr lines, and the instruction "Fix only these points and return the whole review." Write its reply over `{work}/reconciled-r{r}.md` and go back to step 2. If the file was already pushed, the corrected file is a second commit with the message `review(#{pr}): round {r} at {short reviewed SHA}, corrected`.
- **Exit 1:** something else is wrong: rebuild once with the same command and check again.

A round gets at most one reconciler correction and one rebuild. A check that still fails stops the round: it is not completed and nothing more is posted. Say which check failed and why, and name the pushed review file, if any.

1. **Inputs**, written with Bash:
   - `{work}/diff-r{r}.txt`: `git -C {wt} diff --no-color --no-ext-diff --src-prefix=a/ --dst-prefix=b/ origin/{base}...{reviewed} -- . ':(exclude)docs/reviews'`;
   - `{work}/numstat-r{r}.txt`: `git -C {wt} diff --numstat origin/{base}...{reviewed} -- . ':(exclude)docs/reviews'`;
   - `{work}/notes-r{r}.md`: this round's note lines from `comment-format.md`'s Notes (substitute critic, fork PR, no task page), one per line, or empty;
   - after a fix, `{work}/fixed-r{r}.tsv`: one line per finding the fixer marked Fixed, `{ID}`, a tab, then the short SHA of its fix commit.
2. **The review file.** `{common}` below stands for `--pr {pr} --repo {repo} --round {r} --mode {review, fix or light} --reviewed {reviewed} --critic {model}:{family}` (once per critic) `--ci "{CI state}" --numstat {work}/numstat-r{r}.txt --diff {work}/diff-r{r}.txt --notes {work}/notes-r{r}.md`. `{file}` is `{wt}/docs/reviews/pr-{pr}/round-{r}.md`.

   ```bash
   python3 {skill}/scripts/build_review.py file --out {file} --reconciled {work}/reconciled-r{r}.md {common}
   ```

   Exit 2 means the reconciled review is malformed (stderr says how): dispatch a fresh reconciler with step 6's prompt plus that reason, write its reply to `{work}/reconciled-r{r}.md`, and build again. If that fails too, stop.
3. **Check the file:** `python3 {skill}/scripts/check_pr_post.py --kind file --file {file} --pr {pr} --repo {repo} --round {r} --reviewed {reviewed}`.
4. **Commit and push it** (your own PR only; otherwise `{tip}` is `{reviewed}`). One command per call:
   - Stage only the file: `git -C {wt} add -- docs/reviews/pr-{pr}/round-{r}.md`. `git -C {wt} diff --cached --name-only` must print that path and nothing else, or stop.
   - Write the message `review(#{pr}): round {r} at {short reviewed SHA}` to `{work}/review-msg-r{r}.txt`, check it with `--kind commit` (see Rules), then `git -C {wt} commit -F {work}/review-msg-r{r}.txt`. Hooks run. If one fails or rewrites the file, build the file again (step 2), stage it and commit once more; if that fails too, stop.
   - Push, a normal fast-forward push: fix mode `git -C {wt} push origin {branch}`, review mode `git -C {wt} push origin HEAD:{branch}` (the worktree stays detached). In fix mode a rejected push is a stop, as in step 9: never pull, rebase or force. In review mode only, on a rejection: `git -C {wt} fetch origin {branch}`, `git -C {wt} switch --detach origin/{branch}`, build the file again (step 2), stage, commit and push once more; a second rejection stops the round before anything is posted.
   - `{file commit}` and `{tip}` are now `git -C {wt} rev-parse HEAD`. The file lives under `docs/reviews/`, which the diff leaves out, so CI runs again on `{tip}` but the next round's critics don't see it.
5. **Notion, first part** (your own PR, a `Work-in-progress page:` key, Notion available): write `{work}/notion-link-r{r}.md` and dispatch a fresh `subagent` (`name: "notion-page-updater"`, `cwd: "{root}"`, no `fork: true`) instructed to read `{skill}/agents/notion-page-updater.md` first and execute `{work}/notion-link-r{r}.md`, then wait for it and call `rex_finish`. If it fails, note it for Finish and go on. When you return Notion requests, add this brief to the returned block instead.

   ```markdown
   Brief: review-link
   Work-in-progress page: {URL from the key}
   PR: #{pr} {PR URL}
   - Round {r}: {verdict}. {the Counts: line}. Review file: https://github.com/{repo}/blob/{file commit}/docs/reviews/pr-{pr}/round-{r}.md
   ```

6. **The posts.** `{notion}` is the work-in-progress page URL from the key; `unavailable` when Notion is; `pending` when you return Notion requests; `not-linked` with no key.

   ```bash
   python3 {skill}/scripts/build_review.py post --summary {work}/summary-r{r}.md --review {work}/review-r{r}.json --file-commit {file commit} --notion {notion} --reconciled {work}/reconciled-r{r}.md {common}
   ```

   When `{r}` > 1, add `--prev {the earlier round's review, as in step 4.1} --replies {work}/replies-r{r}`, and after a fix `--fixed {work}/fixed-r{r}.tsv`.
7. **Check the posts.** `{pushed}` is `--worktree {wt} --branch {branch}`.
   - `python3 {skill}/scripts/check_pr_post.py --kind summary --file {work}/summary-r{r}.md --pr {pr} --repo {repo} --round {r} {pushed}`
   - `python3 {skill}/scripts/check_pr_post.py --kind review --file {work}/review-r{r}.json --pr {pr} --repo {repo} --round {r} --reviewed {reviewed} --diff {work}/diff-r{r}.txt {pushed}`
8. **Post** the review, one call, all or nothing: `gh api repos/{repo}/pulls/{pr}/reviews --method POST --input {work}/review-r{r}.json --jq '.id, .html_url'`. Keep the review id and its URL, this round's **summary URL**, for steps 8 and 10.
9. **Read it back:** `gh api repos/{repo}/pulls/{pr}/reviews/{id} --jq .body > {work}/posted-r{r}.md`, then `python3 {skill}/scripts/check_pr_post.py --kind readback --file {work}/summary-r{r}.md --posted {work}/posted-r{r}.md --pr {pr} --repo {repo} --round {r}`. The round is now **completed**. A mismatch goes to the user; never post again to fix it.
10. **Replies** (when `{r}` > 1), one per file `{work}/replies-r{r}/{ID}.md`, each as its own calls:
    - Find the earlier finding's thread: `gh api --paginate repos/{repo}/pulls/{pr}/comments --jq '.[] | select(.body | contains("<!-- ttl:{pr}-{ID} -->")) | [.id, .in_reply_to_id] | @tsv'`. Take the first line and reply to its `in_reply_to_id` if set, else to its id. No line means that finding had no inline comment: skip it.
    - Check: `python3 {skill}/scripts/check_pr_post.py --kind reply --file {work}/replies-r{r}/{ID}.md --pr {pr} --repo {repo} --round {r}`.
    - Post: `gh api repos/{repo}/pulls/{pr}/comments/{id}/replies --method POST -F body=@{work}/replies-r{r}/{ID}.md`.

    A failed reply goes in Finish; never retry it. Nothing is edited or resolved.

## 8. Notion review brief

**When:** review mode or a light review, once, after step 7. Fix mode, once, at any stop (step 9). Any stop after round 1 counts too, from any step: use the last completed round's reconciled review. Skip it when Notion is unavailable and you weren't told to return Notion requests, and say so in chat (and in the disposition's Notion section).

Write `{work}/notion-brief.md`:

```markdown
Brief: review
Task page: {URL, or "none linked"}
PR: #{pr} {PR URL}, reviewed head {reviewed}
Work-in-progress page: {URL from the key, or none}
Verdict: {the last round's PASS or NOT READY TO MERGE}. {its Counts: line}
Decisions log: {the Decisions log: value from CLAUDE.md, or none}
Mermaid checker: {skill}/scripts/check_mermaid.sh
Decision-log rules: {skill}/references/decision-log.md

Reviews (one line each in the ticket's Reviews section):
- Round {r}: {verdict}. {the Counts: line}. Summary: {summary URL}. Review file: {its permalink, or none}

{the last round's ## Notion requests section, verbatim}

Notion needs syncing:
- {each item, or None.}

Challenged decisions (attach each under its entry as "  - Challenged in review of #{pr}: {objection} ({critic}), {link}"):
- D-{n}: {objection} ({critic}), {summary URL of the round that raised it}
```

- **Reviews:** one line per round reviewed this run (one in review mode). The updater writes them on the ticket and puts the summary links in the work-in-progress page's Reviews row.
- **No `Work-in-progress page:` key:** the summary said `Notion: not linked`, the review files go only on the ticket's Reviews lines, and add the sync item `CLAUDE.md names no work-in-progress page, so the review of PR #{pr} is not linked from one`. With no task page either, nothing is linked, and the sync item says so.
- **Challenged decisions:** every round's, each with its own round's summary URL. A challenge a later round repeats (same `D-{n}`, same objection) is listed once, with the first round's URL: the updater appends every line it gets.
- **No task page linked:** `Task page: none linked`; of the Notion requests keep only the `Classes changed:` line (no Done-when rows, so the updater makes no annotations and adds no Reviews line); the sync item is `PR #{pr} links no task page`.
- If the invoking brief said "return Notion requests": don't dispatch. Return the brief's text under a `## Notion requests` heading at the end of your final reply (in fix mode, after step 10).
- Otherwise dispatch a fresh `subagent` (`name: "notion-page-updater"`, `cwd: "{root}"`, no `fork: true`) instructed to read `{skill}/agents/notion-page-updater.md` first and execute the brief's text. Run one updater at a time: never start one while another is running in this session. Call `rex_finish` after reading its report, and relay its report in a line or two.
- If the decisions log is a repo path, the updater writes nothing to it. Don't edit it in the PR worktree either: give the user the challenge lines and the file to add them to.

## 9. Fix mode: stop, or fix (after every round's step 7)

1. **Stop rules:** `python3 {skill}/scripts/stop_rules.py --counts {non-nit counts of this run's rounds 1..k, comma-separated} --mode {mode}`, plus `--report-only-seen` if this round saw any. It prints `{"stop": true|false, "reason": "..."}`; the reason is one of `report-only`, `nits`, `rounds`, `diverging`, `no-progress`, `cap`, `continue`.
2. **Stop** (`"stop": true`): run step 8 with this round's review, then step 10. The loop always ends on a review, so every fix is re-reviewed.
3. **Continue.** First check the worktree: `git -C {wt} status --porcelain -uall` prints nothing, `git -C {wt} symbolic-ref --short HEAD` prints `{branch}` (this also catches a detached HEAD, where the push would do nothing), and `git -C {wt} rev-parse HEAD` equals `{tip}`. Otherwise stop and report: never commit changes the fixer didn't make. Then dispatch a fresh `subagent` (`name: "review-fixer"`, `model: "claude-sonnet-5-5"`, `cwd: "{wt}"`, no `fork: true`) instructed to read `{skill}/agents/review-fixer.md` first, with:
   - the worktree `{wt}` on branch `{branch}` at `{tip}`, and the PR number;
   - only this round's `Fix: fixable` violations (B, H, M or L), verbatim, each under its `### R{r}-{S}{n} · {title}` heading;
   - the repo's lint, type and test commands, if `CLAUDE.md` or the CI config names them.

   Call `rex_finish` after reading its report. Never send NITs, `Fix: report-only` violations, `not met` rows, vague criteria or challenged decisions. A fix never closes those.
4. **Commit** the fixer's changes, yourself, in these separate steps: run each as its own command and never chain them (`&&`, `;`), so a step that fails is never followed by the next.
   - **The list:** the fixer report's "Changed files", one file path per line. A renamed file is listed by its old path and its new path.
   - **The porcelain check:** run `git -C {wt} status --porcelain -uall` (`-uall` lists each untracked file, never a folder) and read each line's path without git's status column (`?? tests/x.py` is `tests/x.py`; a rename line `R  {old} -> {new}` gives both paths). If it lists nothing, stop: the fixer could not fix any finding. If it lists any path not in the fixer's "Changed files" list, stop and report those paths: they are artifacts or edits nobody asked for.
   - **Stage** exactly the listed paths. Never stage a directory, `.` or `-A`. Paths that exist in `{wt}`: `git -C {wt} add -- {path}...`. Paths that no longer exist (a deleted file, a rename's old path): `git -C {wt} rm --cached --ignore-unmatch -q -- {path}...`, since `git add` fails on a path the index no longer holds. If either exits non-zero, stop: nothing is committed.
   - **The staged check:** `git -C {wt} diff --cached --name-only --no-renames` (`--no-renames` prints a rename as both paths) must print the same set of paths as the list, none missing and none extra. Otherwise stop and report the difference: that commit would lack fixes its message claims.
   - **The message:** write the report's commit message to `{work}/msg-r{r}.txt` and check it: `python3 {skill}/scripts/check_pr_post.py --kind commit --file {work}/msg-r{r}.txt --pr {pr} --repo {repo} --round {r}`. If it fails, rewrite it once as `fix: {what the fixes do} (review of #{pr}: {IDs})` and check again; if it still fails, stop.
   - **Commit:** `git -C {wt} commit -F {work}/msg-r{r}.txt`. Hooks run; never `--no-verify`.
   - **A hook fails** (a formatter or end-of-file fixer that rewrote files fails once by design): repeat the staging (add and `rm --cached` as above), the staged check, then commit. If that fails too, dispatch a fresh `review-fixer` `subagent` (`model: "claude-sonnet-5-5"`, `cwd: "{wt}"`, reading `{skill}/agents/review-fixer.md` first) with the hook output, `{wt}` and the list; add its "Changed files" to the list, then repeat the porcelain check, staging, staged check and commit. If the commit still fails, stop.
5. **Push:** `git -C {wt} push origin {branch}`, a normal push. If it is rejected (the remote moved), stop: never force, pull or rebase.
6. **Record** for the disposition: `git -C {wt} rev-parse --short HEAD`, the commit subject, and the findings the fixer marked Fixed (they go in `{work}/fixed-r{r+1}.tsv` for the next round's replies). Set `{reviewed}` to `git -C {wt} rev-parse HEAD`.
7. **Next round:** r + 1 and k + 1, back to step 3 (CI for the new head), then step 4. A fresh critic pair re-reviews the full PR diff, with the previous round's findings attached to confirm or refute. The contract is not gathered again.

**Every stop in this step** (a worktree not clean or off `{branch}`, nothing to commit, a path outside the list, staging that fails, a staged set that differs from the list, a hook that still fails, a rejected push) still runs step 8 with the last round's review, then step 10, whose disposition names the stop, any commit not pushed (`git -C {wt} log --oneline origin/{branch}..HEAD`) and any uncommitted changes left in `{wt}` (`git -C {wt} status --porcelain -uall`). Leave both in place; never reset or clean.

**Any stop after round 1 (fix mode, from any step).** From round 2 on a fix is already pushed, so a stop in steps 3 to 7 (the reconciler failing twice, `pick_critics.py` exiting 2, a critic or CI step failing, a post's check failing twice, posting the review failing, and so on) also runs step 8 and then step 10, and does not end the run silently. A round is completed once its review is posted and read back; the last completed round's reconciled review feeds the Notion brief, and the disposition lists every fix commit so far. The round that failed adds no `Reviews` line, no challenges and no findings. If posting the disposition fails, or its check fails twice, print the disposition text to the user instead, so nothing is lost. That round's review predates the last pushed fix, so the Notion brief's head SHA is the reviewed head of the last completed round, not the pushed head, and the disposition says the last fix commit was not re-reviewed and that the counts are the state at that reviewed head (the unreviewed commit may already fix some of it). If step 8 fails, still run step 10; if posting in step 10 fails, print the text and end the run (a failure inside step 8 or 10 never re-triggers this rule). Where no fix exists yet, a round 1 stop in steps 1 to 7 ends the run; round 1 stops in steps 8 to 10 behave as stated there.

## 10. Disposition comment (fix mode, at every stop)

Any stop after round 1 lands here too (see step 9). Write it from `comment-format.md`'s `## Disposition` template to `{work}/disposition.md`. Findings are cited by their IDs, `R{r}-{S}{n}`, and open findings only as counts.

- **Stopped:** the `stop_rules.py` reason, the step 9 stop, or "the round could not complete: {reason}", worded as the template's tables say. `{r}` is the last completed round's; the head SHA is the pushed head, `{tip}` or the last fix. If a fix was pushed after that round's review, say that commit was not re-reviewed and that the counts are the state at the reviewed head.
- **Rounds:** each completed round of this run, with its counts, its summary URL and its review file's permalink.
- **Fixes:** each commit from step 9.6, with the findings it fixed.
- **Left in the worktree** (a step 9 stop only): a commit not pushed, and uncommitted changes, from step 9's check.
- **Challenged decisions:** every round's, as in step 8, each with its round's summary URL. For a repo-path decisions log, say the user adds them to that file.
- **Notion:** what went to `ttl:notion-page-updater` (or was returned, or skipped and why), and any sync items still open.
- **Stacked PRs now out of date:** if any fix was pushed, the open PRs based on this branch, from `gh pr list --base {branch} --state open --json number,title`. Never rebase them.
- **On `diverging` or `no-progress`:** the comment says the setup isn't converging and needs a human or a different model. Run `python3 {skill}/scripts/pick_critics.py --round {k} --escalate`, adding `--exclude {model}` for every critic drawn this run, and name the model it prints (if every family was already used, omit the model). Don't run that model; the user can rerun with it.

Check it: `python3 {skill}/scripts/check_pr_post.py --kind disposition --file {work}/disposition.md --pr {pr} --repo {repo} --round {r} --worktree {wt} --branch {branch}`, adding `--allow-pr {number}` for each stacked PR it names. If it fails, rewrite it once and check again.

Post it with `gh pr comment {pr} --body-file {work}/disposition.md`, which prints its URL, then read it back: `gh api repos/{repo}/issues/comments/{id} --jq .body > {work}/posted-disposition.md` (the id ends the URL, after `#issuecomment-`) and `--kind readback` as in step 7.

## Light review mode

"light review PR N": one critic re-checks only the commits since this skill last reviewed the PR, then the round is posted like any other. Review only: no fixes and no fix loop, one round.

1. **Setup, checkout, contract and CI** as in review mode (steps 0 to 3). It needs an earlier round of this skill: step 1.7 must find `{r}` > 1 and the earlier round's review, `{work}/round-{r-1}.md`. Without one, say so and stop. `{last reviewed}` is that file's `Reviewed head:` SHA.
2. **Scope:** `git -C {wt} diff {last reviewed}..{reviewed} -- . ':(exclude)docs/reviews'`, and the commits' messages, `git -C {wt} log --format='%h %s%n%b' {last reviewed}..{reviewed}`, which name the findings they claim to fix. Write both to `{work}/light-r{r}.md` under a `## Light review scope` heading, and the earlier findings to `{work}/prev-r{r-1}.md` (step 4.1).
3. **One critic, no reconciler:** draw one critic with `python3 {skill}/scripts/pick_critics.py --round {k} --single`. Its brief is step 4.2's, with `{work}/light-r{r}.md` added last. Dispatch via `subagent` (`name: "critic-{model}"`, `model: "{model}"`, `cwd: "{wt}"`, no `fork: true`) with task: `Review PR #{pr}: a light review, round {r}. First read {skill}/agents/critic.md and {work}/brief-r{r}.md in full and follow them exactly, including its Light review section. The code: the worktree {wt}, at {reviewed}.` Close with `rex_finish` and write its reply verbatim to `{work}/reconciled-r{r}.md`.
4. **Then step 7**, with `--mode light`, `--since {last reviewed}` and one `--critic {model}:{family}`. For `{work}/fixed-r{r}.tsv`, a finding counts as fixed when a commit's message names it and the critic didn't re-list it; the line names that commit. The review file, summary, inline comments, replies, Notion link and checks are as for a full round; then step 8, and Finish.

## Finish

Tell the user, in a few lines: the mode, the verdict of the last round, the summary URLs, any read-back mismatch, any failed reply or failed check, in fix mode the stop reason, the fix commits and anything left unpushed or uncommitted in `{wt}`, and anything skipped (Notion, local checks on a fork PR) and why. On your own PR, say that the review-file commits put your local `{branch}` behind the remote, so pull it before you commit there, and list the open PRs based on `{branch}` (`gh pr list --base {branch} --state open --json number,title`): they are now out of date, even in review mode. Then `rm -rf {work}`. Leave `{wt}` in place: the next review reuses it.
