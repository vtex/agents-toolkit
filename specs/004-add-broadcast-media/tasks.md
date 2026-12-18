# Tasks: Broadcast Inline Media

**Input**: Design documents from `/specs/004-add-broadcast-media/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/broadcast-files.md, quickstart.md

**Tests**: Required. The spec and the planning input require pytest, and each story below writes its tests first so they fail before the implementation.

**Pull requests**: One pull request, branch `004-add-broadcast-media`. No second PR is planned, and the `FlowsClient` migration is not part of this stack. Tasks are ordered for that single PR. Do not split the media behavior across pull requests unless `git diff --stat` excluding `poetry.lock` would exceed 2,000 changed lines.

**Organization**: Stories follow the acceptance criteria. Tests for a story are listed before its implementation. Stories share `weni/broadcasts/sender.py` and `weni/broadcasts/broadcast.py`, so they run in order, not in parallel.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on an incomplete task)
- **[Story]**: User story label. Setup, foundational, and polish tasks have none.

## Path Conventions

- Library code: `weni/broadcasts/`
- Tests: `weni/broadcasts/tests/`
- Docs: `docs/user-guide/broadcasts.md`, `CHANGELOG.md`, `pyproject.toml`
- Match the existing style of each `weni/broadcasts` file (double quotes, 4-space indent). Do not run `ruff format` on those files. Do not reformat untouched lines.

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Lock the boundaries of the single pull request before any behavior change

- [x] T001 Leave `poetry.lock`, `weni/flows/client.py`, `weni/broadcasts/messages.py`, and `weni/broadcasts/tests/golden_payloads.py` unmodified for this feature, and add no dependency in `pyproject.toml`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Names and the error type every story imports

**⚠️ CRITICAL**: No user story work starts until this phase is complete

- [x] T002 Add `BroadcastFile`, `BroadcastMediaError(BroadcastSenderError)`, and the named constants `MAX_BROADCAST_FILES` (10), `MAX_BROADCAST_FILES_TOTAL_BYTES` (`100 * 1024 * 1024`), `BROADCAST_CONNECT_TIMEOUT_SECONDS` (10), `BROADCAST_READ_TIMEOUT_SECONDS` (180), `BROADCAST_MEDIA_MAX_ATTEMPTS` (2), `BROADCAST_MEDIA_RETRY_BACKOFF_SECONDS` (1), and `MEDIA_STORAGE_UNAVAILABLE_DETAIL` on `BroadcastSender` in `weni/broadcasts/sender.py`, with docstrings on `BroadcastMediaError` and `BroadcastFile`
- [x] T003 Export `BroadcastMediaError` and `BroadcastFile` from `weni/broadcasts/__init__.py` and list both in `__all__`

**Checkpoint**: The new names import. No POST behavior has changed yet.

---

## Phase 3: User Story 1 - JSON send stays the same and records only a success (Priority: P1)

**Goal**: A file-less POST keeps the same JSON body, URL, `Content-Type`, and `Authorization`, and gains `timeout=(10, 180)`. `messages_sent` is appended only after that POST returns. A caught JSON failure leaves the list empty. This is acceptance criteria 1 and 8, and the JSON half of the registration fix.

**Independent Test**: `poetry run pytest weni/broadcasts/tests/test_integration.py weni/broadcasts/tests/test_sender.py weni/broadcasts/tests/test_broadcast.py` with no `files` argument. Golden payloads are unchanged. A tool that catches a JSON `400` returns `messages_sent == []`.

### Tests for User Story 1

> Write these first. They must fail before T007 and T008.

- [x] T004 [P] [US1] Extend the golden JSON cases in `weni/broadcasts/tests/test_integration.py` so `requests.post` is asserted with `timeout=(BROADCAST_CONNECT_TIMEOUT_SECONDS, BROADCAST_READ_TIMEOUT_SECONDS)` and with the same `json` dict, URL, and headers as today, and add a real `Tool` / real `Context` test that catches a JSON `400` inside `execute` and asserts `messages_sent == []`
- [x] T005 [P] [US1] Update `weni/broadcasts/tests/test_sender.py` so the successful JSON `send` and `send_batch` assertions include that timeout, and a JSON `503` and a connection error each call `requests.post` once
- [x] T006 [P] [US1] Update `weni/broadcasts/tests/test_broadcast.py` so `send` and `send_many` register `messages_sent` only after `sender.send` returns, and a sender failure does not call `_register_operation`

### Implementation for User Story 1

- [x] T007 [US1] Pass `timeout=(BROADCAST_CONNECT_TIMEOUT_SECONDS, BROADCAST_READ_TIMEOUT_SECONDS)` on the existing `requests.post` in `weni/broadcasts/sender.py` without changing the JSON body, URL, or headers
- [x] T008 [US1] In `weni/broadcasts/broadcast.py`, call the sender before `_register_operation("messages_sent", payload)` in `send` and once per message in `send_many`, and stop calling `send_batch` from `send_many`

**Checkpoint**: JSON callers still match `golden_payloads.py`. The only new `requests` argument is `timeout`. A failed JSON POST is not listed in `messages_sent`.

---

## Phase 4: User Story 2 - Send file bytes as multipart (Priority: P2)

**Goal**: `Broadcast.send(message, *, files=...)`, `send_many(messages, *, files=...)`, and `self.send_broadcast` POST `data={"payload": json.dumps(body)}` and `files=[("files", f) for f in files]` when files are present. Headers carry `Authorization` and no `Content-Type`. `messages_sent` stores the `format_message()` dict only. This is acceptance criteria 2 and 3.

**Independent Test**: A real `Tool` with a real `Context` in `weni/broadcasts/tests/test_integration.py` sends `bytes` and an `io.BytesIO`. The mocked `requests.post` kwargs match the contract in `specs/004-add-broadcast-media/contracts/broadcast-files.md`. `send_many` can mix one JSON message and one message with files.

### Tests for User Story 2

> Write these first. They must fail before T010 and T011.

- [x] T009 [US2] Add failing tests in `weni/broadcasts/tests/test_integration.py` for `self.broadcasts.send` and `self.send_broadcast` with `bytes` and `io.BytesIO`, asserting `data["payload"] == json.dumps(body)`, `files == [("files", f) for f in files]` in call order, no `Content-Type` in the headers argument, unchanged `Authorization`, the named timeout, and a `messages_sent` entry equal to the JSON dict with no file bytes; include `send_many` with one JSON message and one message that has files

### Implementation for User Story 2

- [x] T010 [US2] In `weni/broadcasts/sender.py`, add one function that is the only caller of `read()`: it reads each file once into `bytes`, does not close the caller's file, and does not decorate the sender with `@trace`. When that list is non-empty, POST `data={"payload": json.dumps(body)}` and `files=[("files", f) for f in files]` using those bytes, with auth headers that omit `Content-Type` and with the named timeout. Keep `None` and an empty sequence on the JSON `json=` path
- [x] T011 [US2] Add keyword-only `files` to `send` and `send_many` in `weni/broadcasts/broadcast.py`, with docstrings on the new parameters. Prepare every `send_many` message before the first POST, and register each `format_message()` dict only after that message's POST returns. Do not add `@trace` on `Broadcast.send` or `send_many`, and do not add a `files` field to `Message`

**Checkpoint**: A tool can attach bytes, and the JSON path from User Story 1 still passes. This checkpoint is not releasable: an invalid file can still be uploaded until T014 lands.

---

## Phase 5: User Story 3 - Reject bad files before any POST (Priority: P3)

**Goal**: More than 10 files, a total above 100 MiB, an empty file, and any input that is not `bytes` or a binary file object raise `BroadcastMediaError` before `requests.post`. `send_many` rejects a `files` sequence whose length differs from `messages`. This is acceptance criterion 4.

**Independent Test**: The cases below issue no HTTP call and leave `messages_sent` unchanged.

### Tests for User Story 3

> Write these first. They must fail before T014 and T015.

- [x] T012 [P] [US3] Add a real `Tool` test in `weni/broadcasts/tests/test_integration.py` where a `str` path and an 11th file each raise `BroadcastMediaError`, `requests.post` is not called, and `messages_sent == []`
- [x] T013 [P] [US3] Add tests in `weni/broadcasts/tests/test_sender.py` for empty `bytes`, a total just over `MAX_BROADCAST_FILES_TOTAL_BYTES`, `pathlib.Path`, a `read()` that returns `str`, and `bytearray`, each raising `BroadcastMediaError` with no `requests.post`

### Implementation for User Story 3

- [x] T014 [US3] Replace the body of the single `read()` function from T010 in `weni/broadcasts/sender.py` with the validator. Do not add a second read of the same stream and do not close the caller's file. Reject `str`, `os.PathLike`, `bytearray`, and `memoryview`; enforce the count before reading further; reject an empty read and a running total over the cap at that zero-based position; store the bytes on a private attribute; keep the T010 POST using the bytes this function returns; do not include bytes in the exception
- [x] T015 [US3] In `weni/broadcasts/broadcast.py`, raise `BroadcastMediaError` when `send_many` is given a `files` sequence whose length is not `len(messages)`, before any prepare call

**Checkpoint**: Illegal input never leaves the process. A valid multipart send from User Story 2 still passes.

---

## Phase 6: User Story 4 - Surface Flows failures and retry only the storage 503 (Priority: P4)

**Goal**: A multipart `400` with file-position errors, `401`, `403`, a timeout, and a network error raise `BroadcastSenderError`, do not retry, and do not add `messages_sent`. A multipart `503` whose `detail` is `Media storage temporarily unavailable` is retried once after 1 second. This is acceptance criteria 5, 6, and 7.

**Independent Test**: Flow tests in `weni/broadcasts/tests/test_integration.py` mock only `requests.post` and assert the call counts and the operation log.

### Tests for User Story 4

> Write these first. They must fail before T018.

- [x] T016 [P] [US4] Add failing flow tests in `weni/broadcasts/tests/test_integration.py` for a multipart `400` body `{"files": {"1": ["Unsupported file type: image/gif."]}}`, for `401`, for `403`, for a storage `503` followed by `201`, for two storage `503` responses, for `requests.Timeout`, and for `requests.ConnectionError`, asserting `BroadcastSenderError`, no file bytes in the message, one POST except two for the storage `503`, and `messages_sent` unchanged except the single entry after `503` then `201`
- [x] T017 [P] [US4] Add a test in `weni/broadcasts/tests/test_sender.py` that an exhausted storage retry logs `ERROR` on `weni.broadcasts.sender` with `extra` containing `project_uuid`, `status_code`, `file_count`, `total_bytes`, and `attempt`, and with no `bytes` value

### Implementation for User Story 4

- [x] T018 [US4] In `weni/broadcasts/sender.py`, map multipart `400` to `BroadcastSenderError` including the parsed `files` / `payload` object, map `401` and `403` to `BroadcastSenderError` so the facade does not append `messages_sent`, retry only a multipart `503` whose parsed `detail` equals `MEDIA_STORAGE_UNAVAILABLE_DETAIL` once after `BROADCAST_MEDIA_RETRY_BACKOFF_SECONDS`, and log the exhausted or non-retried multipart failure without bytes, the token, or a URN

**Checkpoint**: All failure paths in `specs/004-add-broadcast-media/quickstart.md` pass. JSON behavior from User Story 1 still passes.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: The `2.11.0` release surface. Acceptance criterion 9.

- [x] T019 Write `weni/broadcasts/tests/test_media_release.py` so it fails until `pyproject.toml` contains `version = "2.11.0"`, `CHANGELOG.md` has a `## [2.11.0]` heading and an `### Added` block that mentions media files, and `docs/user-guide/broadcasts.md` has `## Sending media files` mentioning `files`, Flows `3.115.0`, 10 files, and 100 MiB
- [x] T020 [P] Add `## [2.11.0] - YYYY-MM-DD` to `CHANGELOG.md` with `### Added` for the `files` argument and `### Fixed` for recording `messages_sent` only after a successful POST, without rewriting older headings
- [x] T021 [P] Add a `## Sending media files` section to `docs/user-guide/broadcasts.md` and do not rewrite the `Attachment`, `ListMessage`, or SQS sections
- [x] T022 Set `version = "2.11.0"` in `pyproject.toml` and leave every dependency line unchanged
- [x] T023 Run the checks in `specs/004-add-broadcast-media/quickstart.md` (`poetry run pytest`, `poetry run ruff check .`, `poetry run mypy weni`) and confirm coverage of `weni` is at least 95% and not below the base branch, and that changed lines excluding `poetry.lock` are under 2,000

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies.
- **Foundational (Phase 2)**: Depends on Setup. Blocks every story.
- **User Stories (Phases 3–6)**: One after another in this PR. They edit the same sender and facade, so they are not parallel.
- **Polish (Phase 7)**: Depends on Phases 3–6. T023 is last.

### User Story Dependencies

- **User Story 1 (P1)**: Starts after Foundational. No dependency on later stories.
- **User Story 2 (P2)**: Starts after User Story 1. The multipart branch is the same `requests.post` that User Story 1 already times out.
- **User Story 3 (P3)**: Starts after User Story 2. Validation wraps the read that User Story 2 introduced.
- **User Story 4 (P4)**: Starts after User Story 2. It can follow User Story 3 so the error tests use the finished validator. It does not change the JSON body.

### Within Each User Story

- Tests are written and fail before that story's implementation tasks.
- `weni/broadcasts/sender.py` changes before `weni/broadcasts/broadcast.py` changes in the same story when both exist.
- Do not start the next story's implementation until the current story's tests pass.

### Parallel Opportunities

- T004, T005, and T006 touch different test files and can be written together.
- T012 and T013 can be written together.
- T016 and T017 can be written together.
- T020 and T021 can be written together after T019.
- No implementation task is marked [P]. `sender.py` and `broadcast.py` are shared.

---

## Parallel Example: User Story 1

```text
T004 failing JSON timeout and caught-400 assertions in weni/broadcasts/tests/test_integration.py
T005 failing timeout assertions in weni/broadcasts/tests/test_sender.py
T006 failing register-after-send assertions in weni/broadcasts/tests/test_broadcast.py
```

Then T007, then T008.

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1 and Phase 2.
2. Complete Phase 3 (tests first).
3. Stop and run the User Story 1 independent test. JSON broadcasts are still valid, and a failed POST is no longer logged as sent.

### Incremental Delivery

1. User Story 1 merges nothing by itself. This stack is one PR.
2. Add User Story 2 so a tool can send bytes.
3. Add User Story 3 so bad files never reach Flows.
4. Add User Story 4 so storage `503` retries once and refusal paths stay out of `messages_sent`.
5. Complete Phase 7, then tag `2.11.0` only after T023 is green.

### Parallel Team Strategy

One implementer is the fit. Test tasks inside a story can be drafted together. Do not assign User Stories 2, 3, and 4 to different people at the same time. They would conflict in `weni/broadcasts/sender.py`.

---

## Notes

- [P] means a different file and no unfinished dependency.
- Story labels map to acceptance criteria, not to separate pull requests.
- Mock only `weni.broadcasts.sender.requests.post` in new flow tests. Do not mock `BroadcastSender` or `Broadcast` there.
- `Message.format_message()` stays a JSON dict. Do not add a `files` field to `weni/broadcasts/messages.py`.
- Commit after each story once its tests pass. Commit subjects stay within the constitution's 50-character imperative form.
