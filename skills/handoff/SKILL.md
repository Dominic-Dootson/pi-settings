---
name: handoff
description: Compact the current conversation into a research-aware handoff document for another agent to pick up.
disable-model-invocation: true
---

# Handoff

Write a handoff document so a fresh agent can continue the work without
repeating research or overstating what is known. Save it in the operating
system's temporary directory, not the current workspace.

If the user supplied arguments, use them as the next session's objective.
Otherwise, infer the objective from the active work and state the inference.

Include only applicable sections:

1. **Next session objective**: the intended outcome and immediate next action.
2. **Research question and scope**: the question, audience, boundaries,
   definitions, and constraints.
3. **Current state**: completed work, active work, and authoritative artifacts.
4. **Evidence and provenance**: sources consulted, search coverage, supported
   findings, and any relevant queries, databases, dates, or selection criteria.
5. **Interpretation and uncertainty**: working interpretations, contradictory
   evidence, unverified claims, limitations, and unresolved questions.
6. **Decisions**: user decisions and their rationale, distinct from sourced
   findings.
7. **Remaining work**: ordered next steps and their blockers.
8. **Suggested skills**: installed research-oriented skills that fit the next
   objective, each with a one-line reason. Include a software-engineering skill
   only when the next objective explicitly involves software work.

Reference existing artifacts by path or URL instead of duplicating their
content. Preserve citations and source links exactly. Name only skills present
in the current environment.

Redact credentials, secrets, personal data, and sensitive participant
information. Describe how an authorized agent can regain access instead of
copying protected values.

Before reporting the handoff path, verify that a fresh agent can:

- identify the next objective and action;
- locate the authoritative artifacts and evidence;
- distinguish supported findings, interpretations, and open claims;
- see search coverage, limitations, contradictions, and blockers; and
- continue without access to sensitive information.
