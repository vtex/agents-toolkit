# Contract: Broadcast inline files

Public surface of this library. The Flows HTTP contract is the one pinned in `spec.md` (Flows tag `3.115.5`). This file is the toolkit side.

## Call shapes

```text
Broadcast.send(message, *, files=None) -> None
Broadcast.send_many(messages, *, files=None) -> None
tool.send_broadcast(message, *, files=None) -> None
BroadcastSender.send(message_payload, *, files=None) -> dict
```

`BroadcastFile` is `bytes | BinaryIO`.

`files` on `send` is `Sequence[BroadcastFile] | None`. `files` on `send_many` is `Sequence[Sequence[BroadcastFile] | None] | None` and, when not `None`, has the same length as `messages`.

Omitting `files`, passing `None`, or passing an empty sequence keeps the JSON POST. Existing positional calls stay valid.

`BroadcastSender.send_batch` stays JSON-only. It gains the timeout because it calls `send`. The facade does not use it for `send_many`.

## JSON POST (no files)

Same URL, same `Content-Type: application/json`, same `Authorization`, same `json` dict as today. Additional kwarg: `timeout=(10, 180)` using `BROADCAST_CONNECT_TIMEOUT_SECONDS` and `BROADCAST_READ_TIMEOUT_SECONDS`.

## Multipart POST

```text
requests.post(
    url,
    headers=auth_headers,          # no Content-Type key
    data={"payload": json.dumps(body)},
    files=[("files", f) for f in files],
    timeout=(BROADCAST_CONNECT_TIMEOUT_SECONDS, BROADCAST_READ_TIMEOUT_SECONDS),
)
```

`body` is the dict the JSON call would have passed as `json=`. `files` here is the `bytes` already read, in call order. `auth_headers` is `{"Authorization": "Bearer <token>"}` when `context.project["auth_token"]` is set, otherwise `{}`.

## What the tool observes

| Result | Effect |
|--------|--------|
| POST returns | `messages_sent` gains the `format_message()` dict. The facade still returns `None`. `BroadcastSender.send` still returns the parsed JSON. |
| `BroadcastMediaError` | No POST. `messages_sent` unchanged. |
| `BroadcastSenderError` after a POST | That message is not in `messages_sent`. Earlier successes in the same `send_many` remain. |

## Flows responses this client maps

| Status | Behavior |
|--------|----------|
| `201` | Return the JSON body from the sender. Facade registers after that return. |
| `400` | `BroadcastSenderError`. Multipart: include the parsed object when it is a dict whose keys are a subset of `payload` and `files`. Example: `{"files": {"1": ["Unsupported file type: image/gif."]}}`. |
| `401`, `403` | `BroadcastSenderError`. No `messages_sent` entry. |
| `503` with `detail == "Media storage temporarily unavailable"` on a multipart call | One more POST after 1 second. The second failure raises `BroadcastSenderError`. |
| Timeout, connection error, any other status, JSON `503` | No retry. `BroadcastSenderError`. |

## Version

Minor: `2.11.0`. No field is removed or retyped on the JSON body or on the success `messages_sent` entry.
