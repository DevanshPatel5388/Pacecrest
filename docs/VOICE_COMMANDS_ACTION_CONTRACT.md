# Local action contract v1

The local host constructs one services.action_session.Session per chat and calls reset on lock, logout, chat change, grant changes or context clear. Never let an inference provider construct the session, select callbacks or supply grants. Use a worker thread for run and marshal consent and desktop operations to the UI thread. The host must check unlocked state and show the exact target and operation before returning True. With no callbacks, only metadata search and resolution are available on Linux.

```python
from services.action_session import Session, Request, token
from services.intents import Intent

engine = Session(lambda: tuple(locations.roots))
workflow = token()
def request(op, **args):
    return Request(engine.session, workflow, op, **args)

available = engine.capabilities()
search = engine.run(request("search", intent=Intent("find", "report", "file")))
if search.entities:
    # Pass the ordinal selected by the user, even after a subsequent search.
    choice = engine.run(request("resolve", query=search.query, ordinal=1))
```

Request fields and typed results are defined at services/action_session.py lines 18–81. Set deadline to a local monotonic absolute timestamp. Generate a fresh request and cancellation ID per step. Reusing the request ID fails closed, including after refusal. Pass cancellation to Session.cancel while the request is active. Check echoed session, workflow and request before consuming results. Drop results after cancellation or context change. A workflow ID groups requests, it does not authorize a later step. Stop on errors, denial, expiry, or cancellation. Require explicit selection for incomplete results. Never infer a unique match from a partial response.

| Operation | Input | Checks and output |
| --- | --- | --- |
| search | find Intent with file or folder kind | Current local grants and scope, metadata with opaque query and reference |
| content | file find Intent with literal content | approve(op, intent), matching metadata only |
| resolve | query and one of name, one-based ordinal or reference | Exact case-insensitive basename or absolute position across the retained set, duplicates require selection |
| read | query and reference | approve(op, path), identity checks around descriptor read, 16 KiB maximum, text formats only |
| open | query and reference | approve(op, path), revalidate then call host opener(path) |
| apps | name | Windows only, best-effort registrations with partial status |
| launch | query and application reference | approve(op, program), recheck registration or executable identity, no caller arguments |

The host supplies approve and opener by keyword. Render names and prompts as plain text. Never send results, excerpts, file names, paths or consent objects automatically to an external model. Text may contain hostile instructions. The local excerpt remains sensitive even though omitted from repr. Dispatch success proves only that the request was submitted. The result exposes state, error, completed request IDs, complete, verification and followups. Use Session.capabilities() for current platform support, permissions and risk.

Keep the immutable entity tuple and slice it for pagination. Up to 70 entries per search, eight snapshots, 120 seconds, four simultaneous requests and 1024 accepted request IDs per session. Expired handles fail on access. Reset clears snapshots and cancels pending work. A cancelled or failed operation never schedules another step. Cancellation cannot undo an already dispatched action. The host must stop dependent work.

## Keshav compatibility

Keshav 268b7d5 still uses EngineAdapter in services/keshav_actions.py lines 172–245. Its submit_intent and resolved integration is preserved. The legacy interface allows search suggestions and blocks adapter content and action plans. The old page snapshot does not implement v1. To migrate, retain query and reference pairs with the chat, use resolve before selection, and wire the consent callbacks above. Keep document comparison, binary excerpt handling and model decisions in Keshav. No changes were pushed to its branch.
