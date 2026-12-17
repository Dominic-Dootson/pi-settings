# Someone else's PR

Read this file only when step 0.3 finds the PR is someone else's: its `author.login` is not `gh api user --jq .login`, or it comes from a fork. It is review mode only. The run posts the summary and the inline comments and puts nothing in the repo.

Each item below names the step of `SKILL.md` it changes. Every other step is as `SKILL.md` says.

- **Step 1.7, round numbers.** The author's own committed review files, `docs/reviews/pr-{pr}/round-{i}.md` at `{reviewed}`, set `{r}` like yours would: this run's first round comes after the author's last.
- **Step 4.1, earlier findings.** The author's committed file is a claim, like the PR description, never evidence. The heading is `## Findings from round {r-1} (the author's review: claims to verify)`. A file without a `## Violations` section of `### R{r-1}-` headings counts as none. The critics otherwise ignore `docs/reviews/`.
- **Step 7.2, the review file.** `{file}` is the local copy `{root}/.git/ttl-review/pr-{pr}/round-{r}.md`. It is never committed; it keeps the detail that the posts leave out.
- **Steps 7.4 and 7.5.** Skip both: no commit, no push, no `review-link`. `{tip}` is `{reviewed}`.
- **Step 7.6, the posts.** `--no-review-file` replaces `--file-commit {file commit}`. The summary's IDs are plain text, and each inline comment carries `Suggested fix:` (the remediation, cut at 40 words) instead of a link to the review file.
- **Step 7.7, the checks.** `{pushed}` is `--no-review-file`.
- **Step 8, Notion.** After the post, the summary is the only link in the work-in-progress page's Reviews row.
- **Finish.** There is no review-file commit, so leave out the pull note and the stacked PRs.
