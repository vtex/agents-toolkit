# Data Model: Broadcast Inline Media

This repository has no database. The objects below exist for one tool execution.

## BroadcastFile

Accepted input to `files`.

| Field | Rule |
|-------|------|
| Type | `bytes` or an object with `read()` that returns `bytes` (`typing.BinaryIO`, including `io.BytesIO` and a binary file) |
| Rejected | `str` (paths and base64), `os.PathLike`, `bytearray`, `memoryview`, a `read()` that returns `str`, anything else |

Not a field on `Message`. `format_message()` does not receive it and does not return it.

## File list on one send

| Rule | Constant |
|------|----------|
| Count | `MAX_BROADCAST_FILES = 10`. Checked before the rest of the list is read. |
| Empty file | A read of length 0 raises `BroadcastMediaError` at that zero-based position. |
| Total size | Running sum. The file that crosses `MAX_BROADCAST_FILES_TOTAL_BYTES` (`100 * 1024 * 1024`) raises, and the remainder is not read. |
| Order | Part order is list order. Flows appends these after `msg.attachments` already in the payload. |

`None` and an empty sequence are not a file list. They select the JSON POST.

## send_many pairing

`files` is either `None` or a sequence the same length as `messages`. Index `i` belongs to message `i`. `None` or empty at `i` keeps message `i` on JSON. A length mismatch raises `BroadcastMediaError` before any file is read and before any POST.

## Prepared send

Private to the sender. Not returned to the tool and not registered.

| Attribute | Content |
|-----------|---------|
| `body` | The dict `_build_request_body` already builds: `msg`, optional `urns`, optional `channel` |
| `_blobs` | `tuple[bytes, ...]`. Private so a trace of public attributes does not record the bytes |

Lifecycle for one message: validate and read → POST → on success the facade registers `body["msg"]` → discard the prepared value. For `send_many`: prepare every message, then POST and register one at a time. A later failure leaves earlier successes registered.

## messages_sent entry

Unchanged shape. One dict per successful POST: the return value of `format_message()`, including existing attachment URL strings and `custom_data`. No file bytes. No storage URLs from the `201` body.

A failed POST does not append an entry. Entries from earlier messages in the same `send_many` stay.

## Errors

| Type | When | Message contains | Message does not contain |
|------|------|------------------|--------------------------|
| `BroadcastMediaError` | Local rejection, before HTTP | Position when one file is at fault, count, or total size | File bytes, token, URN |
| `BroadcastSenderError` | HTTP or transport, including Flows `400` and an exhausted storage `503` | Status. On multipart `400`, the parsed object when its keys are only `payload` and/or `files` | File bytes, `Authorization`, the request body |

`BroadcastMediaError` subclasses `BroadcastSenderError`. Flows' `400` and `503` stay `BroadcastSenderError`, not `BroadcastMediaError`.

## Outbound bodies

JSON mode: the dict passed as `json=` to `requests`. Unchanged aside from the new `timeout` argument.

Multipart mode: `data={"payload": json.dumps(body)}` and `files=[("files", f) for f in files]` with each `f` the `bytes` from `_blobs`. Same URL. Headers carry `Authorization` when a token exists and do not carry `Content-Type`.

## State transitions

```text
files absent or empty → JSON POST → success: append messages_sent
                                  → failure: raise, do not append

files present → validate all (send_many: every message)
             → invalid: BroadcastMediaError, no POST
             → POST multipart
                 → 201: append messages_sent
                 → storage 503: wait 1s, POST once more
                     → 201: append
                     → failure: raise, do not append
                 → any other failure: raise, do not append
```
