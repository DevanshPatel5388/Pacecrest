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

## Part 2 implementation

Combined snapshot at Voice Commands 8c4ea1c7c0272f8647f0949f6f02a6dcacfdabbb.
The subsequent aefc80774b31b517b8c02e2e1ece5a5e599823a5 changed only three documents.
The earlier v1 proposal above is now partially implemented through the optional
services.action_session module supplied by PR 20. Normal searches retain the earlier
submit_intent interface. Its general event correlation limits remain.

With the shared host, enter Compare "before.txt" and "after.txt" in an empty shared
context. Only quoted supported text names are recognized. Actual read support is
determined by the engine. services/keshav_compare.py:33 searches by stem, selects
unique exact names, resolves opaque references, requests path consent, reads bounded
text and rechecks both selections. Each request carries separate request and cancellation
IDs within the same workflow. Session reset cancels pending operations. Missing,
partial, expired, ambiguous and denied results stop the workflow. The UI stages the
comparison question and requires a separate send. With no v1 host, use manual attachments.

The worker and consent bridge live at ui/keshav.py:795–868. See test_keshav.py:502
and test_keshav_phase4.py:40–84. A general workflow planner and automatic version
selection remain unsupported. No engine code was copied into the Keshav branch.
