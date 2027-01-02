# Keshav and Voice Commands compatibility

Static review only against 923f1613d10cc3236d78c3fd5fc237cdbfd1c311 (PR 20).
Both PRs change README.md, docs/PRIVACY.md, pacecrest.py, services/shortcuts.py and services/voice.py.
A merged worktree, parser timing and intermittent PDF failures remain unverified.

## Existing interface

services/keshav_actions.py:172–245 checks for the panel engine and services.intents.
ui/commands.py on PR 20 marks submit_intent input as adapter-sourced and suggested.
The engine owns approval and execution. Its resolved signal delivers a result.
The adapter maps state, message, count and completeness. Search follow-ups use
the current page, source, query and expiry. services/commands.py verified checks
a match against current roots. Keep paths out of model input.

## Proposed v1, pending joint implementation

Require a locally generated session, workflow and request ID echoed on each event.
Bind opaque match IDs to the session, search generation and file identity.
Validate capability, typed arguments, deadline, permission scope and risk locally.
Reject stale callbacks and revalidate identity and permission immediately before use.
A denial ends the step. Cancellation invalidates outstanding IDs. Return structured
status, error, completed steps and verification state. Deduplicate side effects by
request ID. Current signal delivery alone does not establish request correlation.
