# Research: Broadcast Inline Media

## Multipart encoding

- **Decision**: When `files` is non-empty, call `requests.post` with `data={"payload": json.dumps(body)}`, `files=[("files", f) for f in files]`, the auth headers only, and `timeout=(BROADCAST_CONNECT_TIMEOUT_SECONDS, BROADCAST_READ_TIMEOUT_SECONDS)`. Do not put `Content-Type` in the headers dict. Each `f` is `bytes` produced by the single read during validation. When `files` is `None` or empty, keep today's `json=body` call and add only the timeout.
- **Rationale**: `requests` treats a non-tuple file value as the part body and names the part from the field (`"files"`). It sets the multipart boundary itself, which it cannot do if we set `Content-Type`. `json.dumps(body)` uses the default separators (`", "` and `": "`). For the dicts `_build_request_body` builds (strings, numbers, lists, objects, bools, null), that text matches the body `requests` sends for `json=`. Flows ignores the filename and the part content type, and appends parts in order.
- **Alternatives considered**: `("files", ("", blob))` and `json.dumps(body, allow_nan=False)` were the earlier spec sketch. The planning input replaces both. `allow_nan=False` changes nothing for these payloads. A filename tuple adds a value Flows discards. Setting a sniffed part type would duplicate Flows' libmagic check.

## Where the code lives

- **Decision**: Keep `Broadcast` as the facade and `BroadcastSender` as the only module that calls `requests`. Do not edit `weni/flows/client.py`. Do not stack a `FlowsClient` migration on this branch.
- **Rationale**: `FlowsClient.DEFAULT_FLOWS_URL` is `https://flows.stg.cloud.weni.ai`. `BroadcastSender.DEFAULT_FLOWS_URL` is `https://flows.weni.ai`. `FlowsClient` requires `auth_token`, does not read `context.contact`, and always sets `Content-Type: application/json`. Changing any of that is a behavior change for existing broadcasts and for contacts.
- **Alternatives considered**: Migrating in this feature, or as the next PR in this stack. Both ship the URL and auth change with the media work. Rejected in the 2026-12-18 clarification.

## Retry

- **Decision**: `BROADCAST_MEDIA_MAX_ATTEMPTS = 2` and `BROADCAST_MEDIA_RETRY_BACKOFF_SECONDS = 1`. Retry only a multipart response whose parsed JSON is `{"detail": "Media storage temporarily unavailable"}`. Compare the parsed `detail`, do not search the raw body. Do not retry connection errors, timeouts, other statuses, or any JSON POST.
- **Rationale**: Flows' public contract says that specific `503` means no broadcast was created. The route has no `Idempotency-Key`. A missing response can mean the broadcast exists. One extra attempt bounds the worst case at two read stalls of 180 seconds plus 1 second.
- **Alternatives considered**: Retry connection errors as well. Rejected because a reset after Flows accepted the body can duplicate the WhatsApp message. No retry at all. Rejected because the storage `503` is safe to resend and constitution X requires a bounded retry for that case.

## Timeout

- **Decision**: `BROADCAST_CONNECT_TIMEOUT_SECONDS = 10` and `BROADCAST_READ_TIMEOUT_SECONDS = 180`, passed as a tuple on every `requests.post` in `sender.py`, including JSON.
- **Rationale**: Flows' media worker stops at 120 seconds (`BROADCAST_MEDIA_WORKER_TIMEOUT_SECONDS` in Flows `temba/msgs/usecases/broadcast_media.py`). A read timeout under that turns a storage failure into a client timeout, and this client does not retry timeouts. urllib3 applies the read timeout between socket operations, so a 100 MiB upload that keeps sending is not cut off at 180 seconds. A stall of 180 seconds fails the call.
- **Alternatives considered**: 60 seconds (fails inside a short tool budget, misses the `503`). 300 seconds (the worker has already killed the request). A second, shorter timeout for JSON (two policies for one call site).

## `messages_sent` order

- **Decision**: `Broadcast.send` and `Broadcast.send_many` call the sender first and `_register_operation("messages_sent", payload)` only after that call returns. `send_many` validates and reads every message's files before the first POST. The registered value is the `format_message()` dict.
- **Rationale**: Both paths share those methods. A files-only delay would still record a JSON send that Flows rejected. A caught `401` or `403` must leave the list unchanged. Preparing the whole batch first avoids creating message 1 and then failing locally on message 2.
- **Alternatives considered**: Fix only the multipart path. Leave both paths registering before the POST. Both were rejected in the 2026-12-18 clarification.

## Local limits

- **Decision**: `MAX_BROADCAST_FILES = 10` and `MAX_BROADCAST_FILES_TOTAL_BYTES = 100 * 1024 * 1024` on `BroadcastSender`. Reject `str`, `os.PathLike`, `bytearray`, `memoryview`, and a `read()` that returns `str`, before any POST. Read each accepted object once. Reject an empty read and a running total over the cap at that position. Do not sniff MIME and do not enforce the per-type caps.
- **Rationale**: Those two caps are the ones this process can know without disagreeing with Flows' libmagic. Per-type limits and the Office Open XML fallback stay in Flows and come back as a `400` keyed by file position.
- **Alternatives considered**: A local MIME library. That is a new dependency and a second opinion of the bytes.

## Style and size

- **Decision**: Edit `weni/broadcasts` in the style already in those files. Do not run `ruff format` there. Keep this feature in one pull request under 2,000 changed lines excluding `poetry.lock`.
- **Rationale**: `ruff format` is configured for single quotes and tabs. The broadcasts modules are double quotes and 4-space indent. Formatting them rewrites lines this feature does not change. `ruff check` uses the default rule set and does not enforce quote style. The line cap is constitution XVI.
- **Alternatives considered**: Reformat the package to the ruff format settings in this PR. Rejected by the planning constraint and by XVII.

## Tests

- **Decision**: Extend `weni/broadcasts/tests/`. Mock `weni.broadcasts.sender.requests.post` only. `test_integration.py` builds a real `Tool` with a real `Context`, as it does today. `golden_payloads.py` is not edited. Assertions required on the multipart call: `data["payload"] == json.dumps(body)`, `files` equal to `[("files", f) for f in files]` in order, no `Content-Type` in the headers argument, `Authorization` unchanged, `timeout` equal to the named tuple. Failure paths that must be covered: local validation with no POST, Flows `400` with a file-position body, `401`, `403`, the storage `503` (one retry, then failure), a network error, and a timeout. `401` and `403` raise `BroadcastSenderError` and do not add `messages_sent`.
- **Rationale**: Constitution III and XX. The existing integration file is the seam that already proves the JSON body through a real tool. Coverage is `poetry run pytest` (`--cov=weni` is already in `addopts`). Compare the total with the base branch and with 95%.
- **Alternatives considered**: Mocking `BroadcastSender` as the proof of the new flow. The existing `test_broadcast.py` does that and must be updated so it no longer requires registration before `send`, but it is not the flow proof.
