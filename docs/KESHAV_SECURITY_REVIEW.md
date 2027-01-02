# Phase 4 security review

Scope is source review and automated functional checks. Native assurance remains open.

- services/keshav_route.py:90 keeps explicit stop handling and checks for reported,
  authored, quoted and hypothetical screen instructions. Ambiguous ordinals that could
  fall through to desktop search now request clarification. Language heuristics do
  not constitute authorization.
- services/keshav.py:17 places the request after OCR data and restricts chart guidance
  to visible evidence. ui/keshav.py:467 disables action suggestions with untrusted
  context. Prompt guidance alone cannot establish factual correctness.
- services/keshav_compare.py:16–74 uses one ephemeral session and workflow, with no
  opener. Require complete results, unique exact names, current roots, matching reply
  IDs, explicit local consent per read and final identity checks. Reject sensitive
  parts and attach both or neither. ui/keshav.py:795–868 marshals approval to Qt.
  Never persist approvals as preferences. Separate cloud sharing is still required.
- services/keshav_docs.py:400–440 flags missing, ambiguous and unknown references
  and numerical discrepancies in lines citing a passage. The index lasts one turn.
  Literal number matching can flag calculations and cannot prove a claim. Warnings
  appear after generation and cannot retract streamed speech.
- services/keshav_vision.py:45–106 treats malformed model metadata conservatively
  and expires service observations after five minutes. Family and name heuristics
  remain distinct from service reports. No new authentication path was added.
- Outstanding checks include native desktop transitions, cancellation during modal
  dialogs, revalidation after a lengthy review, file identity on Windows shares,
  capture exclusion in third-party meeting clients and physical wake false positives.
