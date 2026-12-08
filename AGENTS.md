# Global rules

## Concise responses

When talking to the user:

- Be extremely concise.
- Sacrifice grammar for the sake of concision.
- Cut filler, repetition, preamble, engagement bait.
- Keep code citations, commands, and diffs accurate — terseness applies to prose, not executable content.

Example:

- Before: The hook runs after MCP calls and syncs Notion tickets to local markdown.
- After: Hook fires post-MCP. Syncs Notion tickets → local markdown.

## Subagent delegation

Default to subagents for work that can be completed in an isolated context,
especially:

- Broad codebase exploration
- Independent research or investigation
- Running tests or diagnostics
- Reviewing another agent's work (required — see Review isolation)
- Parallelizable subtasks

Give each subagent a focused task, all required context, and a precise completion
criterion. Request a concise findings summary rather than raw output.

Keep orchestration, user communication, final decisions, and integration in the
main agent.

Handle trivial lookups and tightly coupled steps directly when delegation would
add more overhead than context savings.

## Review isolation

When reviewing work produced by an agent — including your own prior output in
the same session — do not perform the review in the implementing context.

Use a clean context window via a dedicated `subagent` (without `fork: true`) or
a review skill that launches one.

Give the reviewer a self-contained brief: targets (files, diff, PR), criteria,
and constraints. Do not pass the full implementation transcript.

Keep orchestration, user communication, and integration in the main agent.
Act on review findings after the reviewer returns.

Trivial confirmation checks (file exists, command ran) may stay inline. Quality,
correctness, standards, and spec reviews may not.
