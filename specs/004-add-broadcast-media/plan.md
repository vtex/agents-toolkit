# Implementation Plan: Broadcast Inline Media

**Branch**: `004-add-broadcast-media` | **Date**: 2026-12-18 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/004-add-broadcast-media/spec.md`

**Note**: This template is filled in by the `/speckit-plan` command. See `.specify/templates/plan-template.md` for the execution workflow.

## Summary

Add optional inline media to `weni.broadcasts` without a new dependency and without moving the POST onto `FlowsClient`. `Broadcast` stays the facade and `BroadcastSender` stays the HTTP boundary. A call with no files still POSTs JSON through `requests` `json=`. A call with files POSTs multipart as `data={"payload": json.dumps(body)}` and `files=[("files", f) for f in files]`, and does not set `Content-Type`. `messages_sent` is appended only after that message's POST succeeds, for both paths. The public version becomes `2.11.0`.

## Technical Context

**Language/Version**: Python >= 3.10 (`pyproject.toml`). No syntax past 3.10.

**Primary Dependencies**: `requests` `^2.31.0`, already pinned. `types-requests` is already a dev dependency. No new runtime or dev dependency. Do not touch `poetry.lock`.

**Storage**: None. File bytes live on a private attribute for the duration of one send and are not written to disk, module globals, or `messages_sent`.

**Testing**: pytest, pytest-mock, pytest-cov, already configured (`addopts` includes `--cov=weni`). Tests live in `weni/broadcasts/tests/`. Mock only `weni.broadcasts.sender.requests.post`. Coverage of `weni` stays at or above 95% and does not drop relative to the base branch.

**Target Platform**: The published library, running inside a tool execution (Lambda or local). Same process model as today.

**Project Type**: Python library. One existing subpackage (`weni/broadcasts/`), facade → sender split kept.

**Performance Goals**: One multipart POST per message, not per file. At most one retry, and only for the storage `503`. Declared peak is 60 file-bearing executions per minute for 15 minutes, at most 120 POSTs per minute if every attempt returns that `503`.

**Constraints**:

- Facade → sender split. `Message.format_message()` stays a JSON dict. Files are a keyword-only argument, not a `Message` field.
- Multipart call shape, and no `Content-Type` key on that call's headers.
- Match the existing style of the `weni/broadcasts` file being edited (double quotes, 4-space indent, as `sender.py` is today). Do not run `ruff format` on those files. Do not reformat untouched lines. `poetry run ruff check .` must still pass. New lines stay within 119 characters.
- One pull request, under 2,000 changed lines excluding `poetry.lock`. No lockfile change is in scope.
- Timeouts are the named tuple `(10, 180)`. Retry is one extra POST of the exact multipart storage `503` after 1 second.
- `FlowsClient` is not edited and is not stacked on this branch.

**Scale/Scope**: `weni/broadcasts/sender.py`, `weni/broadcasts/broadcast.py`, `weni/broadcasts/__init__.py`, tests under `weni/broadcasts/tests/`, a "Sending media files" section in `docs/user-guide/broadcasts.md`, a `2.11.0` changelog entry, and the `pyproject.toml` version. No other package.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Gate | Status |
|-----------|------|--------|
| I. Explicitness | Named constants for limits, timeouts, and retry. Docstrings on the new public parameters and `BroadcastMediaError`. English. | PASS. New lines match the broadcasts file style instead of reformatting the module to tabs and single quotes. That reformat is forbidden by the planning constraint and by XVII. See Complexity Tracking. |
| II. mypy | Annotations on every new signature. `BroadcastFile = bytes \| BinaryIO`. `poetry run mypy weni` stays at zero errors. | PASS |
| III. pytest | Colocated tests. Real `Tool` and real `Context` in `test_integration.py`. Success and the failure paths listed below. Coverage >= 95% and not lower than the base branch. | PASS |
| IV. ruff | `poetry run ruff check .` zero violations. No lint-config change. | PASS. `ruff format` is not run on `weni/broadcasts`. |
| V. Package structure | Change stays in `weni/broadcasts/`. Facade → sender kept. | PASS with a justified departure: the POST stays on `BroadcastSender` and `requests`, not `FlowsClient`. See Complexity Tracking. |
| VI. SemVer | `2.10.1` → `2.11.0`. New arguments are optional and keyword-only. | PASS. The failure-path `messages_sent` correction is announced under `Fixed` and is not deprecated, because the old order reported a send that did not happen. |
| VII. Changelog | `## [2.11.0] - YYYY-MM-DD` with `Added` and `Fixed`. Docs section in the same change. Older headings are not rewritten. | PASS |
| VIII. External input | Type, count, emptiness, and total size checked before any POST. Paths and strings rejected. No interpolation of bytes into the URL or headers. | PASS |
| IX. Timeouts and atomicity | Every `requests.post` in the sender passes the named timeout. `messages_sent` is recorded only after that POST succeeds, JSON and multipart. | PASS |
| X. Bounded retry | One retry, 1 second backoff, only the multipart storage `503`. | PASS with a justified departure for every other failure. See Complexity Tracking. |
| XI. Peak load | Stateless. One POST per message. Peak copied from the spec and checked by tests that count POSTs. | PASS |
| XII. Observability | Structured `ERROR` on multipart failure with `project_uuid`, status, file count, total size, attempt. No file bytes, token, or URN. | PASS with a justified departure: `Context` has no account, user, or correlation id. See Complexity Tracking. |
| XIII. Secrets | Token stays in `Authorization` only. Tests keep `"test-token"`. | PASS |
| XIV. Traceability | Spec opens with Origin Without Product Spec. This plan points at that spec. | PASS |
| XV. Divergence | No product spec. | PASS |
| XVI. Review size | One PR. Count changed lines excluding `poetry.lock` before opening it. Stop and split only if that count would exceed 2,000. Do not split the media behavior itself unless the cap forces it. | PASS |
| XVII. Contained | No `FlowsClient` edit, no tracer edit, no `Attachment` / `ListMessage` work, no SQS-diagram rewrite, no format sweep. | PASS |
| XIX. Proportional | Validation lives in the sender. The facade checks only the `send_many` length pairing. | PASS |
| XX. Hermetic tests | New flow tests mock `requests.post` only. | PASS |
| XXI. Authorization | Bearer token, URN, and channel still come from `Context`. `401` / `403` leave `messages_sent` unchanged. | PASS |
| XXII. Data evolution | JSON body and the success `messages_sent` dict are unchanged. | PASS |

**Initial gate evaluation**: PASS. Four constitution departures are justified in `spec.md` (I, V, X, XII) and repeated in Complexity Tracking. No unjustified gate failure.

**Post-design re-evaluation**: PASS. `research.md`, `data-model.md`, `contracts/broadcast-files.md`, and `quickstart.md` add no dependency, no second HTTP stack, and no change to `FlowsClient`. The multipart call shape in the contract matches the planning input.

## Project Structure

### Documentation (this feature)

```text
specs/004-add-broadcast-media/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── broadcast-files.md
├── checklists/
│   └── requirements.md
└── tasks.md             # /speckit-tasks, not this command
```

### Source Code (repository root)

```text
weni/broadcasts/
├── broadcast.py         # files keyword, prepare-all, register after each success
├── sender.py            # validate, timeout, multipart, storage retry, errors
├── messages.py          # unchanged
├── __init__.py          # export BroadcastMediaError and BroadcastFile
└── tests/
    ├── golden_payloads.py       # unchanged
    ├── test_integration.py      # real Tool, real Context, mock requests.post
    ├── test_sender.py           # validation edges, timeout, retry bounds
    ├── test_broadcast.py        # stop requiring register-before-send
    └── test_media_release.py    # version, changelog Added, docs heading

docs/user-guide/broadcasts.md    # new "Sending media files" section only
CHANGELOG.md
pyproject.toml                   # version 2.11.0
```

**Structure Decision**: Edit the existing facade and sender. Do not add a module for MIME sniffing, a client wrapper, or a files field on `Message`. `weni/flows/client.py` and `weni/tool/tool.py` stay as they are. The `send_broadcast` shorthand already forwards keywords.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| V. New Flows calls go through `FlowsClient` | `FlowsClient` defaults to staging, requires `auth_token`, ignores `context.contact`, and always sets `Content-Type: application/json`. | Using it here would change JSON broadcasts that omit `flows_url` or the token, and it cannot leave the multipart boundary to `requests` without an edit to the shared client. That migration is a later PR, not stacked on this branch. |
| X. Retry every retriable REST failure, and make a broadcast POST idempotent | The public route has no `Idempotency-Key`. A connection error or a timeout may mean the broadcast already exists. | Retrying those duplicates a WhatsApp message. The internal route's key uses another credential. This plan retries only the multipart `503` whose body is `{"detail": "Media storage temporarily unavailable"}`, once, after 1 second. |
| XII. Error reports carry account, user, and correlation ids | `Context` does not have them. | Adding them is a platform-context change. The log carries `project_uuid` plus status, file count, total size, and attempt. |
| I. Formatting follows `ruff format` (single quotes, tabs) | `weni/broadcasts` is double quotes and 4-space indent. A format pass rewrites untouched lines. | The planning constraint forbids that diff. New lines match the file. `ruff check` still has to pass. |

## Inherited Context

- Product Spec: none
- Engineering Spec: `specs/004-add-broadcast-media/spec.md`

## Delivery Sequence

1. **Sender** — constants, `BroadcastMediaError`, read-and-validate, the timeout on the existing JSON `requests.post`, and the multipart branch with the storage retry. Sender tests assert the exact kwargs and the failure paths that never leave the process.
2. **Facade** — `files` on `send` and `send_many`, prepare every message before the first POST, register `messages_sent` only after each POST returns. Integration tests go through a real `Tool` and a real `Context`.
3. **Release surface** — export the error and the type alias, bump `2.11.0`, changelog `Added` and `Fixed`, and the docs section. `test_media_release.py` locks those three files.

**Cross-repository coordination**: Flows `>= 3.115.0` must already be running in an environment before a tool passes `files`. This pull request does not change Flows. JSON callers are safe against older Flows. Do not roll Flows back below `3.115.0` while any `2.11.0` agent still passes `files`.

## Peak Load Plan

- Declared peak: 60 tool executions per minute that pass `files`, for a 15-minute promotional burst. One multipart POST per message. The storage retry raises the ceiling to 120 POSTs per minute.
- How this plan sustains it: no fan-out, no per-file HTTP, no cache, no process, no disk. `BROADCAST_MEDIA_MAX_ATTEMPTS = 2` and `BROADCAST_MEDIA_RETRY_BACKOFF_SECONDS = 1` are the only amplification.
- How it is verified: `test_integration.py` asserts one `requests.post` per message and two posts when the first response is the storage `503` and the second is `201`. There is no load test in this library. The check is that the client cannot exceed that ceiling by itself.

## Observability Plan

- Structured logs added: `logging.getLogger("weni.broadcasts.sender")` at `ERROR` when a multipart attempt fails and will not be retried, or when the storage retry is exhausted. `extra` keys: `project_uuid`, `status_code`, `file_count`, `total_bytes`, `attempt`.
- Correlation identifier: none is available on `Context`. Do not invent one. The host already receives the typed exception.
- Error reports: `BroadcastMediaError` for local rejection (position, count, or total size, never bytes). `BroadcastSenderError` for HTTP and transport, with the parsed `files` / `payload` object on a multipart `400` when the body is that object. `project_uuid` is the only opaque id in the log.
- Signals watched after rollout: the host's count of `BroadcastSenderError` and `BroadcastMediaError` on broadcast executions, and that `messages_sent` on a caught failure does not contain the rejected message. This library does not emit metrics.

## Rollout and Rollback Plan

- Rollout: merge to `main`, tag `2.11.0`, publish with `.github/workflows/cd.yml`. No flag. `files` is opt-in. Ship the library only where Flows is already `>= 3.115.0` if tool authors will pass `files` immediately. JSON-only callers can take `2.11.0` earlier.
- Backward compatibility window: callers that omit `files` keep the same JSON dict, URL, `Content-Type: application/json`, and `Authorization`. The success `messages_sent` entry stays `format_message()`.
- Rollback: install `2.10.1` again, or stop passing `files`. Broadcasts Flows already accepted stay accepted.
- Migration reversibility: this repository owns no schema. Nothing survives in a toolkit store that a rollback would have to undo.
