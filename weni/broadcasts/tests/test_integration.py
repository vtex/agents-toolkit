"""
Broadcast integration: a real Tool, the real sender, and a mocked HTTP call.

The body posted to Flows and the messages_sent log must match the golden
payload, with custom_data nested inside msg when it is provided.
"""

import json
from typing import Any, cast
from unittest.mock import MagicMock, patch

import pytest

import io

import requests

import weni  # noqa: F401  -- registers the broadcasts facade on Tool
from weni.broadcasts.messages import Text
from weni.broadcasts.sender import BroadcastMediaError, BroadcastSender, BroadcastSenderError
from weni.broadcasts.tests.golden_payloads import GOLDEN_CASES
from weni.context import Context
from weni.responses import FinalResponse
from weni.tool import Tool

TIMEOUT = (
    BroadcastSender.BROADCAST_CONNECT_TIMEOUT_SECONDS,
    BroadcastSender.BROADCAST_READ_TIMEOUT_SECONDS,
)

CURL_CUSTOM_DATA = {
    "order_id": "1234567890-01",
    "coupon": {"code": "BLACKFRIDAY10", "expires_at": "2026-11-30T23:59:59Z"},
    "tags": ["vip", "recovery"],
}

EXPECTED_HEADERS = {
    "Content-Type": "application/json",
    "Authorization": "Bearer test-token",
}


def _context() -> Context:
    return Context(
        credentials={},
        parameters={},
        globals={},
        contact={"urns": ["whatsapp:5511999999999"]},
        project={
            "auth_token": "test-token",
            "channel_uuid": "ch-123",
            "flows_url": "https://flows.weni.ai",
        },
        constants={},
    )


def _mock_response() -> MagicMock:
    response = MagicMock()
    response.status_code = 201
    response.json.return_value = {"id": 1}
    response.raise_for_status.return_value = None
    return response


def _body(message_payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "msg": message_payload,
        "urns": ["whatsapp:5511999999999"],
        "channel": "ch-123",
    }


def _run(send: Any) -> dict[str, Any]:
    class SendingTool(Tool):
        def execute(self, context: Context):
            send(self)
            return FinalResponse()

    result, _format, _events, _traces = cast(tuple, SendingTool(_context()))
    return result


class TestBroadcastIntegration:
    @pytest.mark.parametrize("case", GOLDEN_CASES, ids=lambda case: case.name)
    @patch("weni.broadcasts.sender.requests.post")
    def test_send_broadcast_without_custom_data(self, mock_post, case):
        mock_post.return_value = _mock_response()

        result = _run(lambda tool: tool.send_broadcast(case.build_min()))

        assert result["messages_sent"] == [case.expected_min]
        mock_post.assert_called_once_with(
            "https://flows.weni.ai/api/v2/whatsapp_broadcasts.json",
            headers=EXPECTED_HEADERS,
            json=_body(case.expected_min),
            timeout=TIMEOUT,
        )
        body = mock_post.call_args.kwargs["json"]
        assert "custom_data" not in body
        assert "custom_data" not in body["msg"]

    @pytest.mark.parametrize("case", GOLDEN_CASES, ids=lambda case: case.name)
    @patch("weni.broadcasts.sender.requests.post")
    def test_send_broadcast_nests_custom_data_inside_msg(self, mock_post, case):
        mock_post.return_value = _mock_response()
        expected = {**case.expected_min, "custom_data": CURL_CUSTOM_DATA}

        result = _run(lambda tool: tool.send_broadcast(case.build_min(custom_data=CURL_CUSTOM_DATA)))

        assert result["messages_sent"] == [expected]
        body = mock_post.call_args.kwargs["json"]
        assert body == _body(expected)
        assert "custom_data" not in body
        assert body["msg"]["custom_data"] == CURL_CUSTOM_DATA

    @patch("weni.broadcasts.sender.requests.post")
    def test_broadcasts_send_posts_the_same_body(self, mock_post):
        mock_post.return_value = _mock_response()
        message = Text(text="Hello", custom_data={"a": 1})

        result = _run(lambda tool: tool.broadcasts.send(message))

        expected = {"text": "Hello", "custom_data": {"a": 1}}
        assert result["messages_sent"] == [expected]
        mock_post.assert_called_once_with(
            "https://flows.weni.ai/api/v2/whatsapp_broadcasts.json",
            headers=EXPECTED_HEADERS,
            json=_body(expected),
            timeout=TIMEOUT,
        )

    @patch("weni.broadcasts.sender.requests.post")
    def test_send_many_posts_each_message(self, mock_post):
        mock_post.return_value = _mock_response()
        messages = [Text(text="Hello"), Text(text="Hello", custom_data={"a": 1})]

        result = _run(lambda tool: tool.broadcasts.send_many(messages))

        first = {"text": "Hello"}
        second = {"text": "Hello", "custom_data": {"a": 1}}
        assert result["messages_sent"] == [first, second]
        assert mock_post.call_count == 2
        bodies = [call.kwargs["json"] for call in mock_post.call_args_list]
        assert bodies == [_body(first), _body(second)]
        assert all(call.kwargs["timeout"] == TIMEOUT for call in mock_post.call_args_list)
        assert "custom_data" not in bodies[0]["msg"]
        assert bodies[1]["msg"]["custom_data"] == {"a": 1}

    @patch("weni.broadcasts.sender.requests.post")
    def test_json_400_caught_inside_execute_records_nothing(self, mock_post):
        mock_post.return_value = _http_error(400, "bad request")

        def send(tool):
            try:
                tool.send_broadcast(Text(text="Hello"))
            except BroadcastSenderError:
                return

        result = _run(send)

        assert result["messages_sent"] == []
        assert mock_post.call_count == 1

    @patch("weni.broadcasts.sender.requests.post")
    def test_send_posts_bytes_as_multipart(self, mock_post):
        mock_post.return_value = _mock_response()
        payload = b"\xff\xd8jpeg"

        result = _run(lambda tool: tool.broadcasts.send(Text(text="Hello"), files=[payload]))

        body = _body({"text": "Hello"})
        assert result["messages_sent"] == [{"text": "Hello"}]
        assert b"jpeg" not in str(result["messages_sent"]).encode()
        _assert_multipart(mock_post, body, [payload])

    @patch("weni.broadcasts.sender.requests.post")
    def test_send_broadcast_reads_binary_file(self, mock_post):
        mock_post.return_value = _mock_response()
        handle = io.BytesIO(b"png-bytes")

        result = _run(lambda tool: tool.send_broadcast(Text(text="Hello"), files=[handle]))

        assert result["messages_sent"] == [{"text": "Hello"}]
        assert not handle.closed
        _assert_multipart(mock_post, _body({"text": "Hello"}), [b"png-bytes"])

    @patch("weni.broadcasts.sender.requests.post")
    def test_send_many_mixes_json_and_files(self, mock_post):
        mock_post.return_value = _mock_response()
        blob = b"one-file"

        result = _run(
            lambda tool: tool.broadcasts.send_many(
                [Text(text="Hello"), Text(text="Pic")],
                files=[None, [blob]],
            )
        )

        assert result["messages_sent"] == [{"text": "Hello"}, {"text": "Pic"}]
        first, second = mock_post.call_args_list
        assert first.kwargs["json"] == _body({"text": "Hello"})
        assert first.kwargs["timeout"] == TIMEOUT
        assert second.kwargs["data"]["payload"] == json.dumps(_body({"text": "Pic"}))
        assert second.kwargs["files"] == [("files", blob)]
        assert "Content-Type" not in second.kwargs["headers"]

    @patch("weni.broadcasts.sender.requests.post")
    def test_path_string_and_too_many_files_do_not_post(self, mock_post):
        # str is not BroadcastFile; the ignore marks a call the runtime must reject.
        result, error = _run_catching(
            lambda tool: tool.broadcasts.send(Text(text="Hello"), files=["/tmp/photo.png"])  # type: ignore[list-item]
        )
        assert isinstance(error, BroadcastMediaError)
        assert result["messages_sent"] == []
        mock_post.assert_not_called()

        result, error = _run_catching(
            lambda tool: tool.broadcasts.send(Text(text="Hello"), files=[b"a"] * 11)
        )
        assert isinstance(error, BroadcastMediaError)
        assert result["messages_sent"] == []
        mock_post.assert_not_called()

    @patch("weni.broadcasts.sender.requests.post")
    def test_file_position_400_records_nothing(self, mock_post):
        body = {"files": {"1": ["Unsupported file type: image/gif."]}}
        mock_post.return_value = _http_error(400, body)
        blob = b"gif-bytes"

        result, error = _run_catching(
            lambda tool: tool.broadcasts.send(Text(text="Hello"), files=[b"ok", blob])
        )

        assert isinstance(error, BroadcastSenderError)
        assert not isinstance(error, BroadcastMediaError)
        assert "1" in str(error)
        assert blob not in str(error).encode()
        assert result["messages_sent"] == []
        assert mock_post.call_count == 1

    @patch("weni.broadcasts.sender.requests.post")
    @pytest.mark.parametrize("status", [401, 403])
    def test_refusal_records_nothing(self, mock_post, status):
        mock_post.return_value = _http_error(status, {"detail": "nope"})

        result, error = _run_catching(
            lambda tool: tool.broadcasts.send(Text(text="Hello"), files=[b"abc"])
        )

        assert isinstance(error, BroadcastSenderError)
        assert result["messages_sent"] == []
        assert mock_post.call_count == 1

    @patch("weni.broadcasts.sender.time.sleep")
    @patch("weni.broadcasts.sender.requests.post")
    def test_storage_503_then_201_records_one_message(self, mock_post, sleep):
        unavailable = _http_error(503, {"detail": "Media storage temporarily unavailable"})
        mock_post.side_effect = [unavailable, _mock_response()]

        result = _run(lambda tool: tool.broadcasts.send(Text(text="Hello"), files=[b"abc"]))

        assert result["messages_sent"] == [{"text": "Hello"}]
        assert mock_post.call_count == 2
        sleep.assert_called_once_with(BroadcastSender.BROADCAST_MEDIA_RETRY_BACKOFF_SECONDS)

    @patch("weni.broadcasts.sender.time.sleep")
    @patch("weni.broadcasts.sender.requests.post")
    def test_storage_503_twice_records_nothing(self, mock_post, _sleep):
        unavailable = _http_error(503, {"detail": "Media storage temporarily unavailable"})
        mock_post.side_effect = [unavailable, unavailable]

        result, error = _run_catching(
            lambda tool: tool.broadcasts.send(Text(text="Hello"), files=[b"abc"])
        )

        assert isinstance(error, BroadcastSenderError)
        assert result["messages_sent"] == []
        assert mock_post.call_count == 2

    @patch("weni.broadcasts.sender.requests.post")
    def test_timeout_is_not_retried(self, mock_post):
        mock_post.side_effect = requests.exceptions.Timeout("timed out")

        result, error = _run_catching(
            lambda tool: tool.broadcasts.send(Text(text="Hello"), files=[b"abc"])
        )

        assert isinstance(error, BroadcastSenderError)
        assert result["messages_sent"] == []
        assert mock_post.call_count == 1

    @patch("weni.broadcasts.sender.requests.post")
    def test_connection_error_is_not_retried(self, mock_post):
        mock_post.side_effect = requests.exceptions.ConnectionError("reset")

        result, error = _run_catching(
            lambda tool: tool.broadcasts.send(Text(text="Hello"), files=[b"abc"])
        )

        assert isinstance(error, BroadcastSenderError)
        assert result["messages_sent"] == []
        assert mock_post.call_count == 1


def _run_catching(send: Any) -> tuple[dict[str, Any], BaseException | None]:
    caught: dict[str, BaseException] = {}

    def wrapped(tool: Any) -> None:
        try:
            send(tool)
        except (BroadcastSenderError, BroadcastMediaError) as exc:
            caught["error"] = exc

    return _run(wrapped), caught.get("error")


def _http_error(status: int, body: str | dict[str, Any]) -> MagicMock:
    response = MagicMock()
    response.status_code = status
    if isinstance(body, str):
        response.text = body
        response.json.side_effect = ValueError("not json")
    else:
        response.text = json.dumps(body)
        response.json.return_value = body
    response.raise_for_status.side_effect = requests.exceptions.HTTPError(response=response)
    return response


def _assert_multipart(mock_post: MagicMock, body: dict[str, Any], blobs: list[bytes]) -> None:
    mock_post.assert_called_once()
    kwargs = mock_post.call_args.kwargs
    assert kwargs["data"]["payload"] == json.dumps(body)
    assert kwargs["files"] == [("files", blob) for blob in blobs]
    assert kwargs["headers"] == {"Authorization": "Bearer test-token"}
    assert "Content-Type" not in kwargs["headers"]
    assert kwargs["timeout"] == TIMEOUT
    assert "json" not in kwargs
