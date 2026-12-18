# Quickstart: Broadcast Inline Media

Validation guide for `specs/004-add-broadcast-media`. Implementation detail is in [plan.md](./plan.md), [data-model.md](./data-model.md), and [contracts/broadcast-files.md](./contracts/broadcast-files.md).

## Preconditions

- Python >= 3.10, dependencies from `poetry install` (no new packages).
- Branch `004-add-broadcast-media`.
- Flows `>= 3.115.0` is a runtime dependency for real `files` calls. These checks do not call Flows. They mock `weni.broadcasts.sender.requests.post`.

## Run

From the repository root:

```text
poetry run pytest weni/broadcasts/tests
poetry run pytest
poetry run ruff check .
poetry run mypy weni
```

`poetry run pytest` already passes `--cov=weni`. The total must be at least 95% and not lower than the base branch. Do not run `ruff format` on `weni/broadcasts`.

Before opening the pull request, count changed lines excluding `poetry.lock`. The count must be under 2,000.

## What a passing run proves

JSON, through a real `Tool` and a real `Context` in `test_integration.py`:

- `golden_payloads.py` is unchanged.
- `requests.post` receives the same URL, `Content-Type: application/json`, `Authorization`, and `json` dict as before, plus `timeout=(10, 180)`.
- `messages_sent` equals that `format_message()` dict.
- A JSON `400` whose exception is caught inside `execute` leaves `messages_sent` empty.

Multipart, same file, real `Tool`:

- `data["payload"]` equals `json.dumps(body)` for the dict the JSON call would send.
- `files` equals `[("files", f) for f in files]` in the order given, for both `bytes` and a binary file object.
- The headers argument has `Authorization` and no `Content-Type`.
- `timeout` is the named tuple.
- `messages_sent` is the JSON dict only.

Failures, still mocking only `requests.post`:

| Case | Request | Result |
|------|---------|--------|
| Path string, 11th file, empty bytes, total over 100 MiB | not called | `BroadcastMediaError`, `messages_sent` unchanged |
| `400` body `{"files": {"1": ["Unsupported file type: image/gif."]}}` | called once | `BroadcastSenderError` containing the position, no file bytes, no `messages_sent` entry |
| `401` and `403` | called once | `BroadcastSenderError`, no `messages_sent` entry |
| Storage `503` then `201` | called twice | one `messages_sent` entry |
| Two storage `503` responses | called twice | `BroadcastSenderError`, no entry for that message |
| Connection error and timeout | called once each | `BroadcastSenderError`, no retry, no entry |

`self.send_broadcast(..., files=...)` and `send_many` with one JSON message and one message with files are both in the integration file.
