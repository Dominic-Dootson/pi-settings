# Decision log

Shared rules for recording decisions. The `grill` skill, the `ttl:notion-page-updater` agent and the adversarial review all follow this file.

## Entry format

```markdown
### D-{n} · {title}
- **Summary:** {one sentence: in the context of …, facing …, we decided … and not …, to achieve …, accepting …}
- **Date:** {YYYY-MM-DD}
- **Status:** accepted | rejected | superseded by D-{m}
- **Supersedes:** D-{k} | none
- **Lenses:** {owning lens}; touches {other lenses or none}
- **Context:** {one or two lines; the session or draft it came from}
- **Options considered:** {each option, including rejected ones}
- **Proposed by:** {agent recommendation, verbatim} | none (the person's own proposal)
- **Decided by:** {person}, accepted | overrode the recommendation | own proposal | rejected the proposal
- **Decision and rationale:** {…}
- **Consequences:** {including accepted downsides}
- **Scope of validity:** {data, compute, fixed settings it holds under, or none}
- **Evidence:** {run ids, eval links, or none}
- **Revisit trigger:** {metric threshold, date or data change, or none}
```

`{person}` is the user's name as they give it in the session. If you don't know it, ask once; never guess.

In a brief to the updater, a new entry's heading is `### D-NEW · {title}`, and the updater assigns the ID.

## What goes in

Settled decisions only. There is no `proposed` status.

- `accepted`: the person gave an explicit answer choosing an option. A "yes" to the recommendation counts, silence doesn't. If they chose another option, the entry is `accepted` with `Decided by: {person}, overrode the recommendation`.
- `rejected`: the person explicitly decided against the proposal and chose nothing in its place. A rejected entry uses `Decided by: {person}, rejected the proposal`.
- A skipped or unanswered question is never logged.

## Append-only

- IDs are `D-{n}`. Continue from the highest existing ID. An ID is never reused.
- The log is append-only: never edit or delete an entry. A changed decision is a new entry with `Supersedes: D-{k}`, and the old entry's `Status` line becomes `superseded by D-{m}`, with nothing else in it changed.
- The updater assigns the new ID, checks that D-{k} exists and is not already superseded, and only then rewrites D-{k}'s `Status` line. Otherwise it writes nothing for that link and reports it.

## Where the log lives

1. The `Decisions log:` key in the repo's `CLAUDE.md`, if present.
2. Else the user's saved memory rule.
3. Else there is no log yet: use the local file in *No Notion page yet*, without asking where. Once it is used, it is the destination to save, since there was no Notion destination at all.

When saving a new rule, ask whether it is shared (written to `CLAUDE.md`) or private (saved to memory).

## No Notion page yet

Write `docs/decisions.md` in the repo, or `./decisions.md` outside a repo. Recommend that the user create a Notion page to be the source of truth.

## When the Notion log can't be written

The updater's report lists exactly which entries it wrote and the ID each got. The session writes locally only the rest, numbered after the highest ID it can read in either store (the Notion log and the local file).

- If a Notion destination exists, the local file starts with the line `Pending sync to {Notion URL}`.
- Moving a local log to Notion keeps the existing IDs.
- A Notion destination that is saved, or that the user named this session, stays: a `Pending sync` file never replaces it. A destination named this session is still saved as a rule after the failure (ask shared or private). The local file becomes the destination to save (ask shared or private, as for any new rule) only when there was no Notion destination at all; see *Where the log lives*.
- Edits to a local log (a supersede, a challenge line) are made by the grill session, never a subagent. A review session never edits a local log (see Challenges).

## Tickets

Decisions do not need a ticket: never assume a ticket exists. Update a ticket only when the user asks.

## Challenges

A review that objects to a decision never writes to the log itself. It passes each objection, with the entry's `D-{n}`, in its brief to `ttl:notion-page-updater`, which finds the entry by its `D-{n}` and adds one line after the entry's last field, leaving the entry itself unchanged. When the log is a local markdown file (a repo path), the review session doesn't edit it, since that would change the PR under review: it gives the user the challenge lines and the file name instead, and the user adds them. A grill session writes its own edits to a local log itself, not a subagent.

Each challenge adds its own line, as a nested bullet; never rewrite or remove an earlier challenge line. The line:

```markdown
  - Challenged in review of #{pr}: {objection} ({critic}), {link}
```

The decision stands until a human revisits it.

## Overrides

A user's or project's own policy in memory or `CLAUDE.md` wins over this file.
