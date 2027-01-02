# Keshav Phase 3 review · 2027-01-02

Draft. Start from Claude's [99048ef](https://github.com/DevanshPatel5388/Pacecrest/commit/99048ef62a3ef6e54f9fc117d3aee52c60628cf6). The earlier Astra baseline was fb5eec3. Only the Keshav branch was updated. The test environment was a Linux reconstruction of the branch with offscreen Qt, missing some packaging assets initially.

## Evidence and audit

[Prior engineering results](KESHAV_ENGINEERING.md#8-measurements) record 1/10 and 2/10 correct first steps for Qwen 0.8B and 2B, an answer lasting 414 seconds, invented references, responses affected by instructions in documents, and synthetic wake recall 4/6 with 4/96 false activations at the default threshold. The generation path allowed 600 seconds of I/O and lacked a total UI deadline. The previous suggestion filter depended on current attachments. Search handed off to a separate page without keeping usable matches. These were real gaps. The underlying model and wake measurements have not been independently reproduced.

[Prior logs](KESHAV_TESTS.txt#L155-L161) report 419 run with three skips and 371 run with two skips. Counts include skips. The [previous Windows job](https://github.com/DevanshPatel5388/Pacecrest/actions/runs/53275008508) succeeded on earlier code. Neither that job nor the reported 463-test combined suite establishes a Phase 3 pass.

## Changes and status

| Area | Status and evidence |
|---|---|
| Routing and retrieval | Verified offline. [Frozen suite 8085d50](../tools/eval_phase3.py), [implementation a233233](https://github.com/DevanshPatel5388/Pacecrest/commit/a2332333eedd10ad19514fe863b330d394f07ecf), [additional evaluation 1690745](../tools/eval_keshav_transfer.py). Polite phrasing, aliases and contextual ordinal references in services/keshav_route.py lines 52–112. Lexical expansion before BM25 in services/keshav_docs.py lines 321–351. Ambiguous terms can hurt ranking. No embedding index or new download. |
| Documents and untrusted content | Partial. services/keshav_docs.py line 392 checks recognized citation labels against sent references. A matching label cannot prove a claim. ui/keshav.py lines 456–525 disables suggestions on external material and marked chat history. services/chats.py retains that marker. Model answers can still be misleading. |
| Bounded generation | Automated tests only. services/keshav_limits.py and ui/keshav.py lines 559–590 stop UI output after 60 s without a first token, 30 s idle, 150 s total or 32,000 characters. Repetition checks skip likely tables and code. services/assistant.py line 535 also caps shared Qwen output at 1,536 tokens and sets 60 s I/O. This affects ordinary Ask too. Cancellation can leave underlying network or model work running until it returns. |
| Search then read or open | Automated integration test only. services/keshav_actions.py lines 172–246 translates engine outcomes and snapshots the current page for an adapter query. ui/keshav.py lines 798–899 confines selections to chat and result lifetime, checks current roots and file identity around consent and reading, and passes approved excerpts to Ask. test_keshav.py line 409 covers a changed file. A local replacement race remains possible. This depends on the separate command branch for engine support. General dependent planning and dynamic tool discovery are partial. |
| Voice, screen and manual handoff | Requires Windows validation. Wake dictation leaves a draft. Repeated window capture is restricted to eligible local vision sessions. A local endpoint still needs a trusted backend. Foreground overlays, sensitive pixels, microphone errors, echo and false wakes remain risks. No new wake model. Manual review, copy, browser launch and unverified reply import in ui/keshav_exchange.py. Tests in test_keshav.py lines 551–610. |
| Product and packaging | Partial. Existing Ask connections, text, speech, local preferences and temporary history remain. No new runtime dependency, model, license or installer change. No new provider settings dashboard, broad multilingual command support or verified native installer. |

## Providers and credentials

Checked 2027-01-02. Ask uses Service and Link in services/assistant.py, context.here for locality, and the existing vision checks in [the provider guide](KESHAV_ENGINEERING.md#4-provider-capability). ui/ask.py lines 725–736 pins enabled Keshav generation to the chosen connection. This does not control separately configured dictation. Use on-device dictation too. A provider addition must specify its endpoint, authorization, locality and supported inputs, preserve consent, and return text through Ask. Model output has no direct execution privilege.

| Choice | Access and status |
|---|---|
| Local | Qwen after setup, or optional compatible local services. No required subscription or API key. Text and local OCR for bundled Qwen. New live model comparison blocked by missing runtime and weights. |
| ChatGPT | Existing browser OAuth, loopback callback, state and PKCE, refresh and sign-out in services/chatgpt.py lines 108–285. Streaming Responses with storage disabled at line 290. [Open-source local apps](https://developers.openai.com/siwc/token-sharing-open-source) can register during sign-in with a stable host ID. Paid or remotely hosted distribution requires separate investigation via the linked interest form. Verify Pacecrest distribution eligibility before release. [Commercial participation](https://help.openai.com/en/articles/20001542-using-your-chatgpt-plan-in-other-apps-and-sites) lists Go, Plus, Pro and Business subject to controls, allowances and optional credits. Do not infer Free inference or identical local-client eligibility. Existing UI mentions Plus and Pro. Live approval, model availability, vision, tools and structured output unverified. No Codex credentials. |
| Claude | [Anthropic rules](https://code.claude.com/docs/en/legal-and-compliance) exclude routing third-party app requests through consumer subscription login. Unsupported as an embedded Free or Pro login. Manual handoff or optional separate API credentials only. |
| Other connections | Existing optional provider keys, including Gemini, Mistral and OpenRouter. Awaiting credentials for live evaluation. No new account entitlement assumed. |
| Manual | Works without an API key. User chooses the site and transfers text. Clipboard history and imported chat content can persist. No automatic website reading, password collection or subscription proxy. |

Existing credential protection and revocation need native verification. Test denial, expired access, refresh failure, sign-out and restart. Inspect settings and logs for cleartext credentials using synthetic values. Do not include real secrets in reports. A manual import is external, and future online conversation may share its text under Ask consent rules.

## Evaluation

[Command output and benchmark](KESHAV_PHASE3_TESTS.txt). Datasets overlap in subject matter and must be reported separately.

- Previous routing set improved from 60/79 to 75/79 (94.94%, just below 95%). No ordinary questions diverted out of 36. Retrieval rose from 11/14 to 12/14 (85.71%, below 90%). These cases were visible during development.
- Frozen stress test improved from 170/250 to 250/250. Only 25 distinct patterns with ten substitutions each. A second set authored after implementation scored 200/250 across 50 patterns, with 100/100 ordinary questions, 45/75 file requests and 55/75 screen requests. No further tuning against it. Neither measures end-to-end action correctness, diverse users or independent production accuracy.
- The temporary Python combination with voice-commands at 923f1613d10cc3236d78c3fd5fc237cdbfd1c311 used three-way file merges without changing either remote branch. An initial PDF search returned no match. Two later runs passed that case. Cause unresolved. Recheck under load. Integration and standalone counts overlap.
- Broader module runs were not clean. Phone tests encountered restricted sockets, a LibreOffice conversion assertion failed, offscreen city visibility failed and the pages process exited abnormally after reporting OK. Store tests passed after restoring packaging fixtures. Do not use these runs as a release sign-off.

## Reproduce on Windows

Use a fresh checkout of the Keshav branch and follow [development setup](DEVELOPMENT.md) with Python 3.12 x64. From the repository root in PowerShell run

~~~powershell
$python = ".\.build\Scripts\python.exe"
& $python -m unittest -v test_assistant test_chatgpt test_chats test_keshav test_keshav_core
& $python -m unittest discover -v
& $python tools/eval_phase3.py
& $python tools/eval_keshav_transfer.py
& $python tools/eval_keshav.py --show
& $python tools/benchmark_keshav.py benchmark.md
& $python tools/check_keshav.py windows.md
& $python tools/keshav_comparison.py export cases.json
.\Start-Pacecrest.cmd
~~~

Export creates 34 synthetic requests with a fixed date. Use a separate copy per authorized model and channel. Supply each messages array to a fresh session, keep tools disabled, and record the reply in answer. Score with `python tools/keshav_comparison.py manual cases.json` or replace manual with integrated for actual provider calls. Manual sites may not expose system instructions. Record differences, timing, usage, resource peaks and failures separately. Replay checks strings and action structure only. Review factual support and injection outcomes by hand. Export and replay were tested with dummy replies. For an authorized local run use `python tools/eval_keshav_models.py C:\path\to\llama-server-folder local.md "Qwen3.5 0.8B" "Qwen3.5 2B"` with downloads enabled.

Before release, run [Windows CI](https://github.com/DevanshPatel5388/Pacecrest/actions/workflows/windows.yml) for this branch, verify installer and Store packaging, then perform the [physical checklist](KESHAV.md#windows-checklist). Confirm draft-only wake with automatic send enabled, lock during capture, changed-file rejection, cancelled handoff, no fallback on provider failure, Stop during streaming and shutdown during dictation. Record hardware, latency, failures and build hash. No Phase 3 Windows result or live provider ranking is available.
