# TICKETS — {{PROJECT_NAME}}

Work top-down inside **Now**; move a ticket to **Done** with its commit. Ticket format: ID · title · scope · acceptance · routing (`CLAUDE.md` §4) · `lane: <lane>` when sessions run in lanes (`/solo-team:senior`). IDs: `{{TICKET_PREFIX}}-001`, `{{TICKET_PREFIX}}-002`, …

## Now

- **{{TICKET_PREFIX}}-001 · {{TITLE}}** · {{SCOPE: what changes, where}} · acceptance: {{CHECKABLE: a command that passes, a file that exists, a number reached}} · routing: {{AGENT}}.

## Next

- **{{TICKET_PREFIX}}-00N · {{TITLE}}** · {{SCOPE}} · routing: {{AGENT}}.

## Blocked

<!-- note: tickets waiting on the owner or an outside input, each with what it waits for. Leave the heading with "None." when empty. -->
None.

## Decisions

<!-- note: owner decisions made while working, one line each with date; bigger ones go to PRD §Open decisions or TAD §Decisions. -->
None yet.

## Done

<!-- note: newest first: date · ID title · commit (branch) · how it was verified (command and result). -->
None yet.
