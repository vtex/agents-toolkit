# Engineering Specification: Broadcast Inline Media

**Repository**: weni-agents-toolkit (`vtex/agents-toolkit`) — backend

**Feature Branch**: `004-add-broadcast-media`

**Created**: 2026-12-18

**Status**: Draft

## Origin Without Product Spec

- Product Spec: none
- Problem: `weni.broadcasts` can attach media to a WhatsApp broadcast only as public URLs inside `msg.attachments`. The Flows S3 buckets are private, so those URLs no longer resolve for customer images, and the toolkit has no way to send the file bytes with the broadcast.
- Acceptance criteria:
  1. A send that does not pass files POSTs the same JSON object, URL, `Content-Type: application/json`, and `Authorization` header as today. `weni/broadcasts/tests/golden_payloads.py` is not edited. `messages_sent` stores that `format_message()` dict.
  2. A send that passes `bytes` or a binary file object POSTs `multipart/form-data` to `BroadcastSender.BROADCASTS_PATH`. The body has one text field `payload` whose text is the JSON body from criterion 1, plus one part named `files` per file, in call order. The sender does not set the request `Content-Type` (so `requests` can set the boundary). `Authorization` is unchanged.
  3. File bytes do not appear in `messages_sent`, in logs, in exception messages, or in any trace this change emits. Those records carry at most file count and total size.
  4. Before any HTTP call, the sender rejects more than 10 files, a total size above 100 MiB, an empty file, and any input that is not `bytes` or a binary file object (including `str`, `os.PathLike`, and base64 text) by raising `BroadcastMediaError`.
  5. A Flows `400` whose JSON body reports file errors by position (for example `{"files": {"1": ["Unsupported file type: image/gif."]}}`) is raised as `BroadcastSenderError` and does not add a `messages_sent` entry.
  6. A multipart `503` whose JSON body is `{"detail": "Media storage temporarily unavailable"}` is retried once. Timeouts, connection errors, other `5xx` responses, and every `4xx` are not retried. When the retry is exhausted, the caller receives `BroadcastSenderError` and that message is not in `messages_sent`.
  7. A `401` or `403` from Flows is raised as `BroadcastSenderError` and does not add a `messages_sent` entry.
  8. Every `requests` call in `weni/broadcasts/sender.py` passes `timeout=(BROADCAST_CONNECT_TIMEOUT_SECONDS, BROADCAST_READ_TIMEOUT_SECONDS)`.
  9. `pyproject.toml` version is `2.11.0`, `CHANGELOG.md` has an `Added` entry for sending media files, and `docs/user-guide/broadcasts.md` has a "Sending media files" section.

## Clarifications

### Session 2026-12-18

- Q: How should a tool pass media bytes, and how does `send_many` attach files to each message? → A: Keyword-only `files` on `Broadcast.send` and `BroadcastSender.send`. `send_many(messages, *, files=...)` takes a sequence aligned by index. `None` or empty keeps that message JSON. Files are not a field on `Message`.
- Q: Should this feature send the broadcast through `FlowsClient`, or leave that move to another pull request? → A: This feature keeps `requests` inside `BroadcastSender`. A `FlowsClient` migration is a later pull request and is not stacked on this branch.
- Q: Which failures should `BroadcastSender` retry, given the public route has no `Idempotency-Key`? → A: Retry only a multipart `503` whose `detail` is `Media storage temporarily unavailable`, once, after 1 second. Do not retry connection errors, timeouts, other `5xx`, any `4xx`, or a JSON POST.
- Q: What timeout should every `requests` call in `BroadcastSender` use, including a body of up to 100 MiB? → A: Connect 10 seconds, read 180 seconds, as one tuple on both the JSON and the multipart POST. The read limit is the gap between socket reads.
- Q: Should `messages_sent` be recorded only after the POST succeeds for both JSON and multipart, or only for multipart? → A: Both paths. Each message is appended only after that message's POST succeeds. A caught failure no longer lists that message. Announced under `Fixed`.

## Scope in This Repository

**This repository implements**: optional inline files on the broadcast facade and sender. `Broadcast.send(message, *, files=...)`, `Broadcast.send_many(messages, *, files=...)`, and the `self.send_broadcast` shorthand gain a keyword-only `files` argument. `BroadcastSender` encodes multipart only when that argument contains at least one file, validates the limits it can know without sniffing bytes, and translates Flows' file-position `400` and storage `503`.

**Out of scope here**:

- Flows' storage, byte sniffing, and per-type size caps (`image/jpeg` and `image/png` 5 MiB, `image/webp` 500 KiB, video and audio 16 MiB, documents 100 MiB). Those stay in Flows (`temba/msgs/usecases/broadcast_media.py`). This client does not detect MIME types and does not re-implement those caps.
- Adding `Idempotency-Key` to the public route, and moving callers to `POST /api/v2/internals/whatsapp_broadcasts`. The internal route uses a different credential and a different `503` body (`error`, not `detail`).
- Migrating `BroadcastSender` onto `weni.flows.FlowsClient`. That client defaults to `https://flows.stg.cloud.weni.ai`, requires `auth_token`, never reads `context.contact`, and always sends `Content-Type: application/json`. Adopting it would change broadcasts that omit `flows_url` or the token. Confirmed 2026-12-18: the migration is a later pull request and is not stacked on this branch.
- The pre-existing user-guide drift: `Attachment` and `ListMessage` are documented in `docs/user-guide/broadcasts.md` and are not implemented, and the "How It Works" diagram still describes SQS. This change adds a "Sending media files" section and does not rewrite those parts.
- Redacting the existing JSON-path exception text, which already embeds `response.text` (constitution follow-up `TODO(ERROR_PII)`). New multipart errors must not include file bytes. Rewriting the JSON error text is not part of this change.
- Adding account, user, or correlation identifiers to `Context` (constitution follow-up `TODO(ERROR_IDENTIFIERS)`).

**Depends on**: Flows at or above tag `3.115.0` in the target environment. The contract this client implements was read from the local clone at tag `3.115.5` (`1e51a6cfa2204bd5671c1221b6bc60036285fa55`), which is a clean checkout. The public multipart contract is unchanged from commit `b9e50e8a6d41bfd3358e903182c6ad2a8e15effd` (an ancestor of both `3.115.0` and `3.115.5`):

- Engineering spec: `https://github.com/weni-ai/flows/blob/3.115.5/specs/019-broadcast-inline-media/spec.md`
- OpenAPI fragment: `https://github.com/weni-ai/flows/blob/3.115.5/specs/019-broadcast-inline-media/contracts/whatsapp-broadcasts-multipart.openapi.yaml`
- Endpoint prose: `temba/api/v2/views.py`, `WhatsappBroadcastsEndpoint`, section "Sending media files"
- Limits: `temba/msgs/usecases/broadcast_media.py` (`MAX_BROADCAST_FILES = 10`, `MAX_BROADCAST_FILES_TOTAL_BYTES = 100 * 1024 * 1024`)

Flows appends each stored file to `msg.attachments` after the entries already present in `payload`, in part order. Template headers use `attachments[0]`; carousel card N uses `attachments[N]`. This client does not compute those URLs and does not write them back into `messages_sent`.

## Current State

- `weni/broadcasts/sender.py` — `BroadcastSender.send` POSTs JSON with `requests.post(url, headers=headers, json=body)` and no `timeout`. `_build_headers` always sets `Content-Type: application/json` and, when `context.project['auth_token']` is present, `Authorization: Bearer <token>`. A missing token omits the header; construction does not fail. `DEFAULT_FLOWS_URL` is `https://flows.weni.ai`. `BROADCASTS_PATH` is `/api/v2/whatsapp_broadcasts.json`. `_build_request_body` builds `{"msg": <format_message dict>}` plus `urns` (from `contact.urns`, then `contact.urn`, then `parameters.contact_urn`) and `channel` (from `channel_uuid`). `send_batch` loops `send`. HTTP failures become `BroadcastSenderError` with the status and `response.text`; transport failures become `BroadcastSenderError` with `"Failed to send broadcast: ..."`.
- `weni/broadcasts/broadcast.py` — `Broadcast.send` calls `format_message()`, registers that dict under `messages_sent`, then POSTs. `send_many` registers every payload and then calls `send_batch`. A tool that catches the sender error and still returns therefore reports a message Flows did not accept. `Contact.update` in `weni/contacts/contact.py` already registers only after the sender returns.
- `weni/broadcasts/messages.py` — `Message.format_message` returns a JSON-ready dict. `Message.__init_subclass__` wraps every subclass so keyword-only `custom_data` is injected. `WhatsAppCarousel` is the message type that already puts caller-supplied attachment URL strings in `msg.attachments`. No message type accepts file bytes.
- `weni/broadcasts/__init__.py` — exports `Broadcast`, `BroadcastSender`, `BroadcastSenderError`, `BroadcastSenderConfigError`, and the message classes. `weni/__init__.py` registers the facade as `Tool` integration `"broadcasts"`. `Broadcast._tool_methods` maps `send_broadcast` to `send`, so keyword arguments passed to `self.send_broadcast` already reach `Broadcast.send` without a `Tool` change (`weni/tool/tool.py`).
- `weni/broadcasts/tests/golden_payloads.py` — exact `format_message()` dicts. `test_integration.py` runs a real `Tool` and asserts `requests.post` kwargs and `messages_sent`. `test_sender.py` covers URL, headers, body, and JSON error translation. `test_broadcast.py` mocks `BroadcastSender` (existing tests; new flow coverage must not).
- `weni/flows/client.py` — JSON-only `FlowsClient`. `DEFAULT_FLOWS_URL` is `https://flows.stg.cloud.weni.ai`. `_send` calls `requests.request` without `timeout` and always sets `Content-Type: application/json`. `_resolve_config` does not consult `context.contact`. A missing `auth_token` raises `FlowsClientConfigError`.
- `docs/user-guide/broadcasts.md` — documents `self.broadcasts.send`, `send_many`, and `custom_data`. It also documents `Attachment` and `ListMessage`, which are not in `weni/broadcasts/__init__.py`, and it describes an SQS enqueue that the sender no longer does.
- `pyproject.toml` version is `2.10.1`. `CHANGELOG.md` entries since `2.3.2` are flat bullets; new entries still have to use Keep a Changelog categories. The `2.10.1` heading is not rewritten here.
- The package does not call `logging` today. `Context` (`weni/context/context.py`) exposes `project`, `contact`, `credentials`, `parameters`, `globals`, and `constants`. It has no account, user, or correlation field. `BroadcastSender.project_uuid` is `context.project['uuid']` when that key is present.
- `@trace` is opt-in on the tool author's methods (`weni/tracing/tracer.py`). `Broadcast.send` is not traced. `_serialize_value` turns `bytes` into `str(value)[:1000]`, so a traced method that receives file bytes would record a prefix of those bytes. This change must not add a trace that does that.

## Technical Approach

### Components Affected

| Component | Change | Why |
|-----------|--------|-----|
| `weni/broadcasts/sender.py` | modified | Multipart encoding, local file checks, timeout, `503` retry, typed media error |
| `weni/broadcasts/broadcast.py` | modified | `files` keyword, register `messages_sent` only after a successful POST |
| `weni/broadcasts/__init__.py` | modified | Export `BroadcastMediaError` and the `BroadcastFile` alias |
| `weni/broadcasts/messages.py` | unchanged | `format_message()` stays a pure JSON dict |
| `weni/broadcasts/tests/golden_payloads.py` | unchanged | JSON payloads stay byte-for-byte the same dicts |
| `weni/broadcasts/tests/test_integration.py` | modified | Flow coverage through a real `Tool`, mock only `requests.post` |
| `weni/broadcasts/tests/test_sender.py` | modified | Validation, multipart shape, timeout, retry bounds |
| `weni/broadcasts/tests/test_broadcast.py` | modified | Stop asserting that registration happens before the POST |
| `weni/broadcasts/tests/test_media_release.py` | added | Asserts version `2.11.0`, the changelog `Added` entry, and the docs section |
| `docs/user-guide/broadcasts.md` | modified | New "Sending media files" section only |
| `CHANGELOG.md` | modified | `Added` for the `files` argument; `Fixed` for registration order |
| `pyproject.toml` | modified | `version` `2.10.1` → `2.11.0` |
| `weni/flows/client.py` | unchanged | Migration would change URL and auth behavior |
| `weni/tool/tool.py` | unchanged | Shorthand already forwards keywords |

### Flow

`BroadcastFile` is `bytes | typing.BinaryIO`, defined in `weni/broadcasts/sender.py` and re-exported from `weni.broadcasts`.

`Broadcast.send(message, *, files=None)` formats the message, asks the sender to prepare files, POSTs, and only then calls `_register_operation("messages_sent", payload)`. The registered value is the dict from `format_message()`, never the file bytes and never the attachment URLs from the `201` body. The facade still returns `None`. `BroadcastSender.send` still returns the parsed JSON for direct callers.

`Broadcast.send_many(messages, *, files=None)` pairs files by index. `files is None` means every message is JSON, as today. When `files` is passed, its length must equal `len(messages)`; a mismatch raises `BroadcastMediaError` before any POST. `files[i] is None` or empty means message `i` stays JSON. The facade prepares every message's files (reading each binary object once) before the first POST, then POSTs one message at a time and registers that message only after its POST succeeds. A later failure leaves earlier successes registered, because each POST is its own broadcast on Flows. `send_many` stops calling `send_batch` so registration can follow each POST. `BroadcastSender.send_batch` stays public and JSON-only; it picks up the timeout because it calls `send`.

`None` and an empty sequence are JSON mode. Multipart is used only when at least one file was passed. That keeps the JSON `requests.post` on `json=` with the same dict `_build_request_body` already builds.

Preparation, all before the socket:

1. Reject `str` and `os.PathLike` (paths and base64 text) without opening anything.
2. Reject any other object that is not `bytes` and has no binary `read`. A `read()` that returns `str` is rejected. `bytearray` and `memoryview` are rejected.
3. Reject a count above `MAX_BROADCAST_FILES` (`10`) before reading the rest.
4. Read each accepted object once into `bytes`. Do not close the caller's file. An empty read raises `BroadcastMediaError` with the zero-based position.
5. Add sizes as files are read. When the running total passes `MAX_BROADCAST_FILES_TOTAL_BYTES` (`100 * 1024 * 1024`), raise `BroadcastMediaError` with the position that crossed the cap. Do not buffer the remainder and do not POST.

The bytes live on a private attribute of the prepared request. They are not a field of the `messages_sent` dict. Exception text and log records name the position, the count, and the total size. They do not include `repr` of the bytes, the request body, or `Authorization`.

JSON POST (no files), same call site as today plus the timeout:

- URL: `{flows_url}/api/v2/whatsapp_broadcasts.json`
- Headers: `Content-Type: application/json`, and `Authorization: Bearer <token>` when the token exists
- `json`: the dict from `_build_request_body`
- `timeout`: `(BROADCAST_CONNECT_TIMEOUT_SECONDS, BROADCAST_READ_TIMEOUT_SECONDS)`

Multipart POST:

- Same URL and the same `Authorization` header
- The headers dict passed to `requests` has no `Content-Type`
- `data={"payload": json.dumps(body)}` with default separators (`", "` and `": "`). For the dicts this sender builds, that text is the same encoding `requests` uses for `json=`
- `files=[("files", f) for f in files]` in call order, where each `f` is the `bytes` already read. No filename tuple and no part content type are set by this code (`requests` may default the part; Flows ignores the filename and the part type)
- Same timeout tuple
- No `Idempotency-Key`

Response handling:

- `201`: parse JSON as today and return it from the sender. The facade registers `messages_sent` after that return.
- `400`: raise `BroadcastSenderError`. For a multipart response, the message includes the status and the parsed object only when it is a dict whose keys are a subset of `payload` and `files`. Otherwise it includes the status and not the raw body. File positions stay the keys Flows sent (`"0"`, `"1"`, ...).
- `401` and `403`: raise `BroadcastSenderError` with the status. Do not register `messages_sent`.
- Multipart `503` with a JSON object `{"detail": "Media storage temporarily unavailable"}`: sleep `BROADCAST_MEDIA_RETRY_BACKOFF_SECONDS` and POST the same prepared body once more (`BROADCAST_MEDIA_MAX_ATTEMPTS = 2`). A second `503` of that shape raises `BroadcastSenderError`. The log line is emitted only when the attempts are exhausted.
- Any other status, a timeout, and a connection error: no retry. Raise `BroadcastSenderError`. A timeout is not retried even though a slow storage failure would have been a safe `503`: retrying without a response can duplicate a broadcast that Flows already created.

Named constants on `BroadcastSender`:

| Constant | Value | Why |
|----------|-------|-----|
| `MAX_BROADCAST_FILES` | `10` | Same cap as Flows, so the client fails before reading an 11th file |
| `MAX_BROADCAST_FILES_TOTAL_BYTES` | `100 * 1024 * 1024` | Same 100 MiB total as Flows. Per-type caps stay on Flows because this client does not sniff |
| `BROADCAST_CONNECT_TIMEOUT_SECONDS` | `10` | Bound on connecting to Flows. A dead host fails in seconds, not for the whole read budget |
| `BROADCAST_READ_TIMEOUT_SECONDS` | `180` | Flows aborts the media worker at `BROADCAST_MEDIA_WORKER_TIMEOUT_SECONDS = 120` (`temba/msgs/usecases/broadcast_media.py`). 180 seconds stays above that, plus the S3 connect (5s) and read (30s) timeouts inside it, so a storage failure still arrives as the documented `503` instead of a client timeout. urllib3 applies this between socket operations, so a 100 MiB upload that keeps sending is not cut off at 180 seconds; a stall of 180 seconds is |
| `BROADCAST_MEDIA_MAX_ATTEMPTS` | `2` | One try plus one retry of the only failure Flows defines as safe to resend |
| `BROADCAST_MEDIA_RETRY_BACKOFF_SECONDS` | `1` | Short fixed backoff. One extra attempt does not need exponential growth |
| `MEDIA_STORAGE_UNAVAILABLE_DETAIL` | `"Media storage temporarily unavailable"` | Exact `detail` from the public contract. A different `503` body is not retried |

The JSON call uses the same timeout tuple. It is the one `requests.post` this change edits, and constitution IX forbids leaving it without a timeout. A JSON body is far smaller than 100 MiB and finishes inside this budget. A second, shorter timeout would be a second policy for one call site.

Worst case for one file-bearing message: two read stalls of 180 seconds plus 1 second of backoff, on top of upload time that is making progress. That can exceed a short tool budget. The client does not start a third attempt, and the error reaches the caller. The platform's Lambda limit is not defined in this repository.

On exhausted retry, and on a multipart failure that is not retried, log with the stdlib logger `weni.broadcasts.sender` at `ERROR`. The record is one message plus `extra` fields: `project_uuid` (the existing `BroadcastSender.project_uuid`, or `None`), `status_code` when a response exists, `file_count`, `total_bytes`, and `attempt`. No file bytes, token, URN, or response body.

### Rejected Alternatives

- **Route the POST through `FlowsClient`**: `FlowsClient.DEFAULT_FLOWS_URL` is staging, `BroadcastSender.DEFAULT_FLOWS_URL` is production (`CHANGELOG` `2.8.1`). `FlowsClient` raises when `auth_token` is missing; the sender today omits `Authorization` and still POSTs. `FlowsClient` does not read `context.contact`, which the sender still uses for `channel_uuid`. The client also forces `Content-Type: application/json` and has no multipart argument. Teaching it multipart would change the client contacts already use. Confirmed 2026-12-18: this branch does not migrate, and the migration is not stacked on it. It waits until `FlowsClient` matches the production URL, the optional token, and the contact channel lookup.
- **Hang file bytes on `Message` or return them from `format_message()`**: the golden JSON dicts would change, and `messages_sent` would store the bytes. The operation log is the formatted message, not the upload.
- **Accept filesystem paths or base64 strings**: a path hides disk IO and is not the Flows contract. Base64 is a `str`, inflates the body, and is the input this API is rejecting. Callers pass `bytes` or an open binary file.
- **Sniff MIME and enforce per-type caps in the toolkit**: Flows detects type from the bytes with libmagic (and, since `3.115.5`, an Office Open XML fallback). A second sniffer can disagree. The client enforces only count, total size, emptiness, and Python type, then surfaces Flows' `400`.
- **Retry every `5xx`, timeout, and connection error**: the public route has no `Idempotency-Key`. A lost `201` followed by another POST delivers a second WhatsApp message. The internal route's key is not available to the project Bearer token this sender uses.
- **Register `messages_sent` after success only when files are present**: the same `send` / `send_many` methods would record a failed JSON send and hide a failed file send. Both paths are edited by this feature, and a `401`/`403` must leave the log unchanged for the new flow. One order does that without a second code path.
- **Change `send_many` to a list of `(message, files)` pairs**: that breaks existing `send_many([Text(...), ...])` callers. A parallel keyword sequence keeps the positional argument.

## Contracts

| Interface | Change | Version impact | Backward compatible |
|-----------|--------|----------------|---------------------|
| `Broadcast.send(message, *, files=None)` | added keyword | minor | yes — omitting `files` keeps the JSON POST and the success `messages_sent` payload |
| `Broadcast.send_many(messages, *, files=None)` | added keyword | minor | yes — omitting `files` still sends each message as JSON |
| `self.send_broadcast(message, *, files=None)` | added keyword, forwarded by the existing shorthand | minor | yes |
| `BroadcastSender.send(payload, *, files=None)` | added keyword | minor | yes — positional `send(payload)` stays JSON |
| `BroadcastSender.send_batch` | unchanged signature; the POST it loops gains `timeout` | minor | yes — still JSON, still one POST per payload |
| `BroadcastFile` | added type alias | minor | yes |
| `BroadcastMediaError(BroadcastSenderError)` | added | minor | yes — callers that catch `BroadcastSenderError` still catch it |
| JSON body of a file-less POST | unchanged | none | yes — same dict, same headers; the only new `requests` argument is `timeout` |
| `messages_sent` after a failed POST | changed | minor | success payloads are unchanged. A caller that catches the error inside `execute` and still returns no longer sees the failed message in `messages_sent`. The previous order reported a send Flows did not accept. It is announced under `Fixed` and is not given a deprecation window |
| `Message.format_message()` | unchanged | none | yes |

`BroadcastMediaError` is raised only for local file checks (type, count, empty, total size, `send_many` length mismatch). Its message includes the zero-based position when a single file is at fault, plus the count or total size. It does not include bytes.

Flows' `400` and `503` stay `BroadcastSenderError`, not `BroadcastMediaError`. Local mistakes and upstream rejection are different types so a tool can tell "this process never called Flows" from "Flows refused the bytes".

**Consumers affected**: tool authors who import `Broadcast`, `BroadcastSender`, or call `self.broadcasts` / `self.send_broadcast`. They learn the new argument from the `2.11.0` changelog `Added` entry and from `docs/user-guide/broadcasts.md`. Callers that never pass `files` keep the same JSON body. The `pyproject.toml` version moves from `2.10.1` to `2.11.0`.

## Data Model and Migrations

This repository owns no database table. The state a broadcast touches is the Flows broadcast (owned by Flows) and the in-execution `messages_sent` list on `Tool._pending_operations`.

- **`messages_sent` entry**: still the `format_message()` dict (`msg` contents, including existing `attachments` URL strings and `custom_data`). File bytes are not a field. The unsigned storage URLs Flows appends are not copied back into the list. Agents on `2.10.1` and `2.11.0` read the same success shape.
- **Flows JSON body**: unchanged for calls without files. A multipart call sends that same object as the `payload` field. Flows stores files and appends attachment strings on its side. Rolling this library back to `2.10.1` stops sending `files` (the argument does not exist there) and keeps JSON calls valid, because Flows left the JSON variant of `POST /api/v2/whatsapp_broadcasts.json` unchanged.
- **No expand-and-contract**: nothing in the JSON payload is renamed, removed, or retyped.

There is no migration. A process restart drops `messages_sent` with the execution, as it does today. File bytes are not written to module globals, class attributes, or `/tmp`.

## Non-Functional Requirements

### Peak Load

Peak is 60 tool executions per minute that pass `files`, over a 15-minute promotional burst (a sales hour in which replies attach a receipt, coupon, or product image). Each such execution issues one multipart POST per message. A conversation sends to the single contact URN already on the context; this client does not fan out to a recipient list. `send_many` does not add a POST per file: one message is one POST, whatever its file count (at most 10 files and 100 MiB).

At that peak the client originates 60 multipart POSTs per minute toward `POST /api/v2/whatsapp_broadcasts.json`. The one storage retry raises the ceiling to 120 POSTs per minute if every attempt returns the storage `503`. The client does not queue, cache, or spawn processes. JSON broadcasts without files are the existing load and are not part of this peak.

### Observability

Log only from `weni.broadcasts.sender` on a multipart failure (including a storage `503` whose retry is exhausted). Each record is a structured `logging` `ERROR` with `extra`: `project_uuid`, `status_code`, `file_count`, `total_bytes`, `attempt`. `project_uuid` is the opaque project id already resolved by the sender. Do not log `auth_token`, `Authorization`, contact URNs, file names, or file bytes.

`messages_sent` remains the message dict. This change does not decorate `Broadcast.send` or `BroadcastSender.send` with `@trace`. No new trace payload carries file bytes.

`Context` has no account, user, or correlation identifier. Those fields are not added here. The exception the caller sees is the correlation the host already forwards: exception type, HTTP status, and, for a multipart `400`, the `files` / `payload` error object. File bytes are not part of that message.

### Failure Handling

| Failure | Timeout | Retry | Caller sees | `messages_sent` |
|---------|---------|-------|-------------|-----------------|
| Bad type, path, string, empty file, count > 10, total > 100 MiB, `send_many` length mismatch | no HTTP | no | `BroadcastMediaError` | unchanged |
| Connect or read stall | 10s connect, 180s between socket reads | no | `BroadcastSenderError` | unchanged for that message |
| Connection error | the same timeout | no | `BroadcastSenderError` | unchanged for that message |
| `400`, including file-position errors | the same timeout | no | `BroadcastSenderError` whose text includes the parsed `files` / `payload` object when the body is that object | unchanged for that message |
| `401`, `403` | the same timeout | no | `BroadcastSenderError` | unchanged for that message |
| Other `4xx` / `5xx` | the same timeout | no | `BroadcastSenderError` | unchanged for that message |
| Multipart `503` with `detail` equal to `MEDIA_STORAGE_UNAVAILABLE_DETAIL` | the same timeout on each attempt | one more POST after 1s | `BroadcastSenderError` if the second attempt fails the same way | unchanged for that message |
| JSON POST `503` or any JSON transport failure | the same timeout | no | `BroadcastSenderError`, same texts as today (`"400"` stays in the HTTP message; `"Failed to send broadcast"` stays in the transport message) | unchanged for that message (this is the order fix) |

Idempotency: the public endpoint does not accept `Idempotency-Key`. The storage `503` is the one response whose contract says no broadcast was created and the request can be resent. Every other failure may mean the broadcast exists and the response was lost, so it is not retried. A JSON POST is not retried, including a JSON `503`: that body is specified for media storage, and a file-less call does not enter that path.

Local validation is not retried. It will fail the same way on a second attempt.

### Security and Authorization

File objects and the message dict cross the trust boundary at `Broadcast.send` / `BroadcastSender.send`. Type, count, emptiness, and total size are checked in the sender before the POST. MIME and per-type limits are checked by Flows, which sniffs the bytes and ignores the filename and the part content type. This client does not put file bytes, file names, or caller strings into the URL, the path, or a header.

`Authorization` is still `Bearer` plus `context.project['auth_token']` when that value exists, and it is still omitted when it does not. The token is not taken from `files` or from tool parameters. The contact URN and `channel_uuid` still come from the context resolution already in `_get_contact_urn` and `_get_config`. `files` cannot retarget the project or the contact.

Flows enforces `msgs.broadcast_api` on `POST /api/v2/whatsapp_broadcasts.json`. This library does not add a local allow-check and does not skip the token. A `401` or `403` fails the send and leaves `messages_sent` without that message.

Tests use fake tokens (the existing `"test-token"`). No real credential is added to fixtures, docs, or this spec.

## Test Strategy

| Success / acceptance criterion | How this repository proves it |
|--------------------------------|-------------------------------|
| 1. File-less POST matches today's JSON body, URL, content type, and Authorization; golden payloads are untouched; `messages_sent` is the `format_message()` dict | `test_integration.py` real `Tool` tests keep asserting `json=`, headers, and `messages_sent` against `GOLDEN_CASES`, and gain `timeout=(BROADCAST_CONNECT_TIMEOUT_SECONDS, BROADCAST_READ_TIMEOUT_SECONDS)`. `golden_payloads.py` has no diff |
| 2. Bytes and binary file objects POST multipart: `payload` text equals `json.dumps(body)`, `files` is `[("files", f) for f in files]` in order, the headers argument has no `Content-Type`, `Authorization` is unchanged, and `timeout` is the named tuple | `test_integration.py`: `self.broadcasts.send` and `self.send_broadcast` with `bytes` and with `io.BytesIO`, asserting `data`, `files`, headers, and `timeout` on the mocked `requests.post` |
| 3. File bytes stay out of `messages_sent`, logs, exception text, and traces this change emits | The same flow test asserts `messages_sent` equals the JSON dict and that `str` of the raised errors has no byte prefix. A sender test asserts the `ERROR` log `extra` has `file_count` and `total_bytes` and no `bytes` value. No new `@trace` on the sender or facade |
| 4. Count, total size, empty file, and illegal input raise `BroadcastMediaError` before HTTP | `test_integration.py` for one path through a real `Tool` (a `str` path and an 11th file) asserting `requests.post` was not called and `messages_sent == []`. `test_sender.py` for the remaining edges: empty `bytes`, total size just over 100 MiB, `pathlib.Path`, text-mode `read`, `bytearray` |
| 5. Flows file-position `400` is `BroadcastSenderError` and does not register `messages_sent` | `test_integration.py` mocks `400` with `{"files": {"1": ["Unsupported file type: image/gif."]}}` and asserts the position key is in the message, the bytes are not, and `messages_sent == []` |
| 6. Storage `503` retries once; other failures do not; exhaustion leaves `messages_sent` unchanged | `test_integration.py`: first `503` then `201` registers one entry and POSTs twice; two storage `503`s raise and register nothing; a multipart `Timeout` and a connection error POST once |
| 7. `401` and `403` raise `BroadcastSenderError` and do not register | `test_integration.py` for a file send, both statuses |
| 8. Every sender `requests` call passes the named timeout | `test_sender.py` and the updated `test_integration.py` JSON assertions include the timeout tuple. `send_batch` is covered by the same `send` call |
| 9. Version `2.11.0`, changelog `Added`, docs section "Sending media files" | `weni/broadcasts/tests/test_media_release.py` reads `pyproject.toml`, `CHANGELOG.md`, and `docs/user-guide/broadcasts.md` as text (no `tomllib`, so it stays on Python 3.10). It asserts `version = "2.11.0"`, a `## [2.11.0]` heading, an `### Added` block that mentions media files, and a `## Sending media files` section that mentions `files`, Flows `3.115.0`, 10 files, and 100 MiB |

**Flow coverage**: a real `Tool`, real `Broadcast` / `BroadcastSender`, and a mocked `requests.post`, from `execute` to the outbound call and to `messages_sent`. Cover `self.broadcasts.send`, `self.send_broadcast`, and `self.broadcasts.send_many` with a mix of one JSON message and one message with files. Success, local rejection, Flows `400`, `401`, `403`, storage `503`, and transport failure are all in that file.

**Failure paths covered**: illegal input and oversize input never call `requests`. `400` / `401` / `403` / transport errors call it once and leave that message out of `messages_sent`. Storage `503` calls it at most twice. `send_many` registers only the messages whose POST succeeded when a later message fails.

**Stubbed at the boundary**: `weni.broadcasts.sender.requests.post` only. Tests do not mock `BroadcastSender`, `Broadcast`, or `format_message` for these flows. The existing `test_broadcast.py` tests that patch `BroadcastSender` are updated so they no longer require registration to happen before `send`; they are not the flow proof. `poetry run pytest` stays hermetic. No new marker and no live Flows call.

The registration-order fix has a regression in `test_integration.py`: a JSON `400` raised through a real `Tool` whose `execute` catches `BroadcastSenderError` and returns `FinalResponse` yields `messages_sent == []`. Today that catch path would contain the payload, because `Broadcast.send` registers before `sender.send`.

## Rollout and Rollback

Ship order: the target environment runs Flows `>= 3.115.0` before tool authors pass `files`. A `2.11.0` client that still sends JSON is safe against older Flows, because the JSON variant is unchanged. A `files` call against Flows older than `3.115.0` is not: that version has no multipart broadcast parser.

Release is the usual library release. `pyproject.toml` becomes `2.11.0`, `CHANGELOG.md` gains `## [2.11.0] - YYYY-MM-DD` (the date of the version bump, `YYYY-MM-DD`) with `Added` and `Fixed`, the change merges to `main`, and the tag `2.11.0` publishes via `.github/workflows/cd.yml`. There is no feature flag. The new behavior is opt-in by passing `files`.

Rollback is reverting the library to `2.10.1` (or not passing `files`). No stored toolkit schema changes. Broadcasts already accepted by Flows stay accepted. Agents that never passed `files` behave as before, including after a rollback. Do not roll Flows back below `3.115.0` while any agent on `2.11.0` still passes `files`.

The `2.10.1` changelog heading is left as it is. New text uses Keep a Changelog categories and does not reformat older entries.

## Constitution Alignment

| Principle | How this spec complies | Exception + justification |
|-----------|------------------------|---------------------------|
| I. Python code quality and explicitness | New public parameters and `BroadcastMediaError` get docstrings. Limits, timeouts, and retry bounds are the named constants above. Comments, docs, and the changelog entry are English. Line length stays 119 | **Departure from the `ruff format` quote and indent settings.** New lines in `weni/broadcasts` match that package's existing style (double quotes, 4-space indent). Reformatting those modules to single quotes and tabs would rewrite untouched lines, which XVII forbids. `poetry run ruff check .` still has to pass |
| II. Static typing with mypy | `files` is `Sequence[BroadcastFile] \| None`. `BroadcastFile` is `bytes \| BinaryIO`. No new `Any` on the public signature | none |
| III. Testing with pytest | Flow tests in `weni/broadcasts/tests/test_integration.py` through a real `Tool`. Success, validation, HTTP, transport, and `401`/`403` refusal paths are required. Coverage stays at or above 95% | none |
| IV. Linting with ruff | The change uses the existing `pyproject.toml` ruff config. No lint-config edit | none |
| V. Consistency with the `weni` package structure | The work stays inside `weni/broadcasts/` and extends the facade → sender split. `Tool` is not given a new method | **Departure.** The new POST is not sent through `FlowsClient`. Moving it would retarget omitted `flows_url` from `https://flows.weni.ai` to `https://flows.stg.cloud.weni.ai`, would start rejecting a missing token, would stop reading `channel_uuid` from `context.contact`, and would force `Content-Type: application/json` on a call that must leave the multipart boundary to `requests`. `FlowsClient` is also missing timeouts today. Matching those behaviors is a later pull request, not stacked on this branch. This feature keeps `BroadcastSender`'s request stack and adds multipart beside the existing JSON POST |
| VI. Versioned public contracts | Minor bump `2.10.1` → `2.11.0`. New arguments are keyword-only and optional. `BroadcastMediaError` subclasses `BroadcastSenderError` | The failure-path `messages_sent` correction is announced under `Fixed`. It has no deprecation window: the old order reported a send that did not happen, which IX forbids. The success payload is not broken |
| VII. Changelog maintenance | `## [2.11.0] - YYYY-MM-DD` with `Added` (media files) and `Fixed` (registration after a successful POST). The user-guide page gains "Sending media files" in the same change | none. Older changelog headings are not rewritten |
| VIII. Never trust external input | Type, count, emptiness, and total size are checked before the POST. Paths and strings are rejected so they cannot be opened or decoded. File bytes are not interpolated into the URL or headers. The base URL still comes from context or environment | none. Per-type size and MIME remain Flows' checks, on purpose, so this client does not disagree with libmagic |
| IX. Fail gracefully and predictably | Both `requests` uses in the sender (`send`, and `send_batch` through `send`) pass the named timeout. Failures raise `BroadcastSenderError` or `BroadcastMediaError`. `messages_sent` is appended only after the POST for that message succeeds, for JSON and for multipart | none |
| X. Bounded retry over REST | Storage `503` on a multipart call is retried once after 1 second, because Flows' public contract says no broadcast was created. The attempt cap and backoff are named constants. Exhaustion is logged and raised | **Departure for every other failure.** The public route has no `Idempotency-Key`, so a timeout, a connection error, or a non-storage `5xx` cannot be retried without risking a second WhatsApp message. The internal route's key uses a different credential and a different `503` shape (`error` instead of `detail`); switching routes is out of scope. A JSON POST is not retried for the same reason. This is the gap already recorded as `TODO(RETRY_POLICY)`: a broadcast POST needs a deduplication key before it can be retried in general. This change retries only the failure the public contract marks as safe |
| XI. Stateless execution and peak load | No globals, no disk, no cache. One POST per message, not per file. Peak is 60 file-bearing executions per minute for 15 minutes, at most 120 POSTs per minute with the single retry | none |
| XII. Observability and diagnosable errors | Multipart failures log `project_uuid`, status, file count, total size, and attempt. Errors are not swallowed. File bytes, tokens, and URNs are not logged | **Departure for account, user, and correlation ids.** `Context` does not carry them (`TODO(ERROR_IDENTIFIERS)`). Inventing those fields would widen this change into the platform context. The host still receives the typed exception, the status, and the Flows `files`/`payload` object. The pre-existing JSON path that embeds `response.text` is left as it is (`TODO(ERROR_PII)`, XVII); new multipart messages do not embed file bytes |
| XIII. Security and secrets | The token stays in the `Authorization` header and out of logs, traces, and exception text. Tests keep using fake tokens. No new dependency | none |
| XIV. Specification traceability | This spec opens with `Origin Without Product Spec` | none |
| XV. No silent divergence | No product spec is inherited, so there is nothing to diverge from | none |
| XVI. Version control and review | One feature PR, under the 2,000-line limit excluding `poetry.lock`. No lockfile change is expected (no new dependency) | none |
| XVII. Contained changes | No `FlowsClient` migration, no tracer rewrite, no `Attachment` / `ListMessage` implementation, no SQS-diagram rewrite, no changelog rewrite of `2.10.1`, no lint-config change | none |
| XVIII. Commit messages | Implementation commits use `feat`, `test`, `docs`, and `chore` as appropriate, imperative, at most 50 characters | none |
| XIX. Proportional design | File checks live once, in the sender. The facade checks only the `send_many` pairing length, which the sender cannot see. No MIME sniffer, no new HTTP stack, no `send_batch` files API | none |
| XX. Verification integrity | New flow tests mock `requests.post` only. They do not mock the sender or the facade | none |
| XXI. Explicit, scoped authorization | The Bearer token, URN, and channel still come from `Context`. `files` cannot replace them. `401`/`403` leave `messages_sent` unchanged. No local check replaces Flows' `msgs.broadcast_api` | none |
| XXII. Backward-compatible data evolution | The JSON payload and the success `messages_sent` entry are not retyped. Older agents keep POSTing JSON. Rollback to `2.10.1` does not strand a toolkit-owned field | none |

## Implementation Decisions

- **Keep `BroadcastSender` on `requests`.** Confirmed in the 2026-12-18 clarification. `FlowsClient` stays untouched in this feature and is not migrated in a pull request stacked on this branch.
- **Keyword-only `files` on the facade and on `BroadcastSender.send`.** Confirmed in the 2026-12-18 clarification. `Message` does not grow a `files` field, and `format_message()` stays the JSON dict. `send_many(messages, *, files=...)` takes a sequence aligned by index with `messages`, not a list of `(message, files)` pairs. `None` or an empty sequence keeps that message on the JSON POST.
- **Empty means JSON.** `files=None` and an empty sequence do not switch the call to multipart. A multipart body with zero file parts would change `Content-Type` and the wire body of a file-less send.
- **Prepare every `send_many` message before the first POST.** A bad file on message 2 must not leave message 1 already created. Each binary object is read once during prepare. The POST uses those bytes.
- **Do not copy Flows' `201` attachment URLs into `messages_sent`.** The log stays the dict the tool built. Golden payloads stay comparable. The facade return type stays `None`.
- **Do not require `auth_token`.** A missing token still omits `Authorization`, matching the sender's current behavior. Tightening that is a behavior change for existing callers and belongs with a `FlowsClient` migration, not here.
- **Payload text uses `json.dumps(body)`.** Default separators match `requests`' `json=` encoding for these dicts. Compact separators would make the multipart `payload` differ from the JSON body of the same dict. The call is `data={"payload": json.dumps(body)}`.
- **File parts are `files=[("files", f) for f in files]`.** Each `f` is `bytes`. This code sets no filename and no part content type. Flows ignores both. Setting a sniffed type would pretend this client knows the MIME.
- **One timeout tuple for JSON and multipart.** Confirmed in the 2026-12-18 clarification: connect 10 seconds, read 180 seconds. The edited `requests.post` is a single call site. 180 seconds stays above the Flows media worker (120 seconds) so a storage failure still arrives as the retried `503`, not as a client timeout.
- **Retry only the exact storage `503` on a multipart call, and only once.** Confirmed in the 2026-12-18 clarification. Connection errors, timeouts, other `5xx`, every `4xx`, and JSON POSTs are not retried. The detail string is compared against parsed JSON, not searched for inside a raw body.
- **Register after success for JSON and for multipart.** Confirmed in the 2026-12-18 clarification. Both paths append `messages_sent` only after that message's POST succeeds. A caught failure no longer lists that message. The success payload stays the `format_message()` dict. It matches `Contact.update` and is not a rewrite of `Tool._register_operation`.
- **Leave the user-guide's `Attachment`, `ListMessage`, and SQS diagram in place.** The new section describes the synchronous POST. Correcting the older sections is a docs-only change.
- **Stdlib `logging` only.** The package has no logger today. One `ERROR` on multipart failure does not introduce a logging framework.
