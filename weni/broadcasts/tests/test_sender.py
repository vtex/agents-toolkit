"""
Tests for BroadcastSender class (HTTP-based).
"""

import io
import logging
import os
import pathlib
from unittest.mock import MagicMock, patch

import pytest
import requests

from weni.broadcasts.sender import (
    BroadcastMediaError,
    BroadcastSender,
    BroadcastSenderError,
)
from weni.context import Context

TIMEOUT = (
    BroadcastSender.BROADCAST_CONNECT_TIMEOUT_SECONDS,
    BroadcastSender.BROADCAST_READ_TIMEOUT_SECONDS,
)


def create_context(
    project: dict | None = None,
    credentials: dict | None = None,
    globals: dict | None = None,
    contact: dict | None = None,
    parameters: dict | None = None,
) -> Context:
    """Helper to create a Context for testing."""
    return Context(
        credentials=credentials or {},
        parameters=parameters or {},
        globals=globals or {},
        contact=contact or {},
        project=project or {},
        constants={},
    )


def _default_project(**overrides) -> dict:
    base = {"flows_url": "https://flows.weni.ai", "auth_token": "test-token"}
    base.update(overrides)
    return base


class TestBroadcastSenderInit:
    def test_init_with_project_config(self):
        context = create_context(project=_default_project(uuid="proj-123", channel_uuid="ch-456"))
        sender = BroadcastSender(context)

        assert sender.flows_url == "https://flows.weni.ai"
        assert sender.auth_token == "test-token"
        assert sender.project_uuid == "proj-123"
        assert sender.channel_uuid == "ch-456"

    def test_init_with_credentials(self):
        context = create_context(credentials={"flows_url": "https://flows.creds.ai"}, project={"auth_token": "tk"})
        sender = BroadcastSender(context)

        assert sender.flows_url == "https://flows.creds.ai"

    def test_init_with_globals(self):
        context = create_context(globals={"flows_url": "https://flows.globals.ai"}, project={"auth_token": "tk"})
        sender = BroadcastSender(context)

        assert sender.flows_url == "https://flows.globals.ai"

    @patch.dict(os.environ, {"FLOWS_BASE_URL": "https://flows.env.ai"})
    def test_init_with_env_var(self):
        context = create_context(project={"auth_token": "tk"})
        sender = BroadcastSender(context)

        assert sender.flows_url == "https://flows.env.ai"

    def test_init_project_overrides_credentials(self):
        context = create_context(
            project={"flows_url": "https://flows.project", "auth_token": "tk"},
            credentials={"flows_url": "https://flows.creds"},
        )
        sender = BroadcastSender(context)

        assert sender.flows_url == "https://flows.project"

    def test_init_falls_back_to_default_flows_url(self):
        context = create_context(project={"auth_token": "tk"})
        sender = BroadcastSender(context)

        assert sender.flows_url == BroadcastSender.DEFAULT_FLOWS_URL

    def test_init_auth_token_optional(self):
        context = create_context(project={"flows_url": "https://flows.weni.ai"})
        sender = BroadcastSender(context)

        assert sender.auth_token is None

    def test_flows_url_trailing_slash_stripped(self):
        context = create_context(project=_default_project(flows_url="https://flows.weni.ai/"))
        sender = BroadcastSender(context)

        assert sender.flows_url == "https://flows.weni.ai"


class TestBroadcastSenderContactUrn:
    def test_from_urns_list(self):
        context = create_context(
            project=_default_project(),
            contact={"urns": ["whatsapp:5511999999999", "tel:+5511999999999"]},
        )
        sender = BroadcastSender(context)
        assert sender._get_contact_urn() == "whatsapp:5511999999999"

    def test_from_urn_field(self):
        context = create_context(project=_default_project(), contact={"urn": "whatsapp:5511999999999"})
        sender = BroadcastSender(context)
        assert sender._get_contact_urn() == "whatsapp:5511999999999"

    def test_from_parameters_fallback(self):
        context = create_context(project=_default_project(), parameters={"contact_urn": "whatsapp:5584988242399"})
        sender = BroadcastSender(context)
        assert sender._get_contact_urn() == "whatsapp:5584988242399"

    def test_contact_takes_priority_over_parameters(self):
        context = create_context(
            project=_default_project(),
            contact={"urns": ["whatsapp:5511999999999"]},
            parameters={"contact_urn": "whatsapp:5584988242399"},
        )
        sender = BroadcastSender(context)
        assert sender._get_contact_urn() == "whatsapp:5511999999999"

    def test_empty_urns_list(self):
        context = create_context(project=_default_project(), contact={"urns": []})
        sender = BroadcastSender(context)
        assert sender._get_contact_urn() is None

    def test_no_contact_no_parameters(self):
        context = create_context(project=_default_project())
        sender = BroadcastSender(context)
        assert sender._get_contact_urn() is None


class TestBroadcastSenderBuildRequestBody:
    def test_basic_body(self):
        context = create_context(
            project=_default_project(channel_uuid="ch-123"),
            contact={"urns": ["whatsapp:5511999999999"]},
        )
        sender = BroadcastSender(context)
        body = sender._build_request_body({"text": "Hello"})

        assert body == {
            "msg": {"text": "Hello"},
            "urns": ["whatsapp:5511999999999"],
            "channel": "ch-123",
        }

    def test_body_without_urn(self):
        context = create_context(project=_default_project())
        sender = BroadcastSender(context)
        body = sender._build_request_body({"text": "Hello"})

        assert "urns" not in body

    def test_body_without_channel(self):
        context = create_context(project=_default_project())
        sender = BroadcastSender(context)
        body = sender._build_request_body({"text": "Hello"})

        assert "channel" not in body


class TestBroadcastSenderURL:
    def test_build_url(self):
        context = create_context(project=_default_project())
        sender = BroadcastSender(context)

        assert sender._build_url() == "https://flows.weni.ai/api/v2/whatsapp_broadcasts.json"

    def test_build_url_no_double_slash(self):
        context = create_context(project=_default_project(flows_url="https://flows.weni.ai/"))
        sender = BroadcastSender(context)

        assert sender._build_url() == "https://flows.weni.ai/api/v2/whatsapp_broadcasts.json"


class TestBroadcastSenderHeaders:
    def test_headers_with_token(self):
        context = create_context(project=_default_project())
        sender = BroadcastSender(context)
        headers = sender._build_headers()

        assert headers == {
            "Content-Type": "application/json",
            "Authorization": "Bearer test-token",
        }

    def test_headers_without_token(self):
        context = create_context(project={"flows_url": "https://flows.weni.ai"})
        sender = BroadcastSender(context)
        headers = sender._build_headers()

        assert headers == {"Content-Type": "application/json"}
        assert "Authorization" not in headers


class TestBroadcastSenderSend:
    @patch("weni.broadcasts.sender.requests.post")
    def test_send_success(self, mock_post):
        mock_response = MagicMock()
        mock_response.status_code = 201
        mock_response.json.return_value = {"id": 5104}
        mock_response.raise_for_status.return_value = None
        mock_post.return_value = mock_response

        context = create_context(
            project=_default_project(channel_uuid="ch-123"),
            contact={"urns": ["whatsapp:5511999999999"]},
        )
        sender = BroadcastSender(context)
        result = sender.send({"text": "Hello!"})

        assert result == {"id": 5104}
        mock_post.assert_called_once_with(
            "https://flows.weni.ai/api/v2/whatsapp_broadcasts.json",
            headers={"Content-Type": "application/json", "Authorization": "Bearer test-token"},
            json={"msg": {"text": "Hello!"}, "urns": ["whatsapp:5511999999999"], "channel": "ch-123"},
            timeout=TIMEOUT,
        )

    @patch("weni.broadcasts.sender.requests.post")
    def test_send_http_error(self, mock_post):
        mock_response = MagicMock()
        mock_response.status_code = 400
        mock_response.text = '{"detail": "Invalid URN"}'
        mock_response.raise_for_status.side_effect = __import__("requests").exceptions.HTTPError(response=mock_response)
        mock_post.return_value = mock_response

        context = create_context(project=_default_project())
        sender = BroadcastSender(context)

        with pytest.raises(BroadcastSenderError) as exc_info:
            sender.send({"text": "Hello"})

        assert "400" in str(exc_info.value)

    @patch("weni.broadcasts.sender.requests.post")
    def test_send_connection_error(self, mock_post):
        mock_post.side_effect = __import__("requests").exceptions.ConnectionError("Connection refused")

        context = create_context(project=_default_project())
        sender = BroadcastSender(context)

        with pytest.raises(BroadcastSenderError) as exc_info:
            sender.send({"text": "Hello"})

        assert "Failed to send broadcast" in str(exc_info.value)
        assert mock_post.call_count == 1


class TestBroadcastSenderSendBatch:
    @patch("weni.broadcasts.sender.requests.post")
    def test_send_batch(self, mock_post):
        mock_response = MagicMock()
        mock_response.status_code = 201
        mock_response.json.return_value = {"id": 1}
        mock_response.raise_for_status.return_value = None
        mock_post.return_value = mock_response

        context = create_context(project=_default_project(), contact={"urns": ["whatsapp:5511999999999"]})
        sender = BroadcastSender(context)
        results = sender.send_batch([{"text": "Msg 1"}, {"text": "Msg 2"}])

        assert len(results) == 2
        assert mock_post.call_count == 2
        assert all(call.kwargs["timeout"] == TIMEOUT for call in mock_post.call_args_list)

    @patch("weni.broadcasts.sender.requests.post")
    def test_send_batch_empty(self, mock_post):
        context = create_context(project=_default_project())
        sender = BroadcastSender(context)
        results = sender.send_batch([])

        assert results == []
        mock_post.assert_not_called()


class TestBroadcastSenderMedia:
    @patch("weni.broadcasts.sender.requests.post")
    def test_json_503_is_not_retried(self, mock_post):
        mock_post.return_value = _error_response(503, {"detail": "Media storage temporarily unavailable"})
        sender = BroadcastSender(create_context(project=_default_project()))

        with pytest.raises(BroadcastSenderError):
            sender.send({"text": "Hello"})

        assert mock_post.call_count == 1

    @patch("weni.broadcasts.sender.requests.post")
    def test_empty_bytes_path_text_read_and_bytearray(self, mock_post):
        sender = BroadcastSender(create_context(project=_default_project()))

        with pytest.raises(BroadcastMediaError, match="empty"):
            sender.send({"text": "Hello"}, files=[b""])

        with pytest.raises(BroadcastMediaError, match="path or string"):
            # Path is not BroadcastFile; the ignore marks a call the runtime must reject.
            sender.send({"text": "Hello"}, files=[pathlib.Path("photo.png")])  # type: ignore[list-item]

        class TextFile:
            def read(self) -> str:
                return "hello"

        with pytest.raises(BroadcastMediaError, match="bytes"):
            # A text-mode read is not BroadcastFile; the runtime must reject it.
            sender.send({"text": "Hello"}, files=[TextFile()])  # type: ignore[list-item]

        with pytest.raises(BroadcastMediaError, match="bytearray"):
            # bytearray is not BroadcastFile; the runtime must reject it.
            sender.send({"text": "Hello"}, files=[bytearray(b"ab")])  # type: ignore[list-item]

        mock_post.assert_not_called()

    @patch("weni.broadcasts.sender.requests.post")
    def test_total_size_over_cap_does_not_post(self, mock_post):
        assert BroadcastSender.MAX_BROADCAST_FILES_TOTAL_BYTES == 100 * 1024 * 1024
        sender = BroadcastSender(create_context(project=_default_project()))
        # The check uses the instance attribute. A small stand-in avoids a 100 MiB allocation.
        sender.MAX_BROADCAST_FILES_TOTAL_BYTES = 4

        with pytest.raises(BroadcastMediaError, match="total"):
            sender.send({"text": "Hello"}, files=[b"12345"])

        mock_post.assert_not_called()

    @patch("weni.broadcasts.sender.requests.post")
    def test_binary_file_is_not_closed(self, mock_post):
        mock_post.return_value = _ok_response()
        handle = io.BytesIO(b"abc")
        sender = BroadcastSender(create_context(project=_default_project()))

        sender.send({"text": "Hello"}, files=[handle])

        assert not handle.closed
        assert mock_post.call_args.kwargs["files"] == [("files", b"abc")]

    @patch("weni.broadcasts.sender.time.sleep")
    @patch("weni.broadcasts.sender.requests.post")
    def test_exhausted_retry_logs_metadata_without_bytes(self, mock_post, _sleep, caplog):
        unavailable = _error_response(503, {"detail": "Media storage temporarily unavailable"})
        mock_post.side_effect = [unavailable, unavailable]
        sender = BroadcastSender(create_context(project=_default_project(uuid="proj-9")))
        blob = b"secret-bytes"

        with caplog.at_level(logging.ERROR, logger="weni.broadcasts.sender"):
            with pytest.raises(BroadcastSenderError):
                sender.send({"text": "Hello"}, files=[blob])

        assert mock_post.call_count == 2
        record = caplog.records[-1]
        # LogRecord has no static fields for logging extras.
        assert record.project_uuid == "proj-9"  # type: ignore[attr-defined]
        assert record.status_code == 503  # type: ignore[attr-defined]
        assert record.file_count == 1  # type: ignore[attr-defined]
        assert record.total_bytes == len(blob)  # type: ignore[attr-defined]
        assert record.attempt == 2  # type: ignore[attr-defined]
        assert blob not in record.getMessage().encode()
        assert not any(isinstance(value, bytes) for value in record.__dict__.values())

    @patch("weni.broadcasts.sender.requests.post")
    def test_multipart_without_token_omits_authorization(self, mock_post):
        mock_post.return_value = _ok_response()
        sender = BroadcastSender(create_context(project={"flows_url": "https://flows.weni.ai"}))

        sender.send({"text": "Hello"}, files=[b"abc"])

        assert mock_post.call_args.kwargs["headers"] == {}

    @patch("weni.broadcasts.sender.requests.post")
    def test_non_file_input_is_rejected(self, mock_post):
        sender = BroadcastSender(create_context(project=_default_project()))

        with pytest.raises(BroadcastMediaError, match="binary file"):
            # An int is not BroadcastFile; the runtime must reject it.
            sender.send({"text": "Hello"}, files=[1])  # type: ignore[list-item]

        mock_post.assert_not_called()

    @patch("weni.broadcasts.sender.requests.post")
    def test_non_json_503_is_not_retried(self, mock_post):
        response = _error_response(503, {"detail": "something else"})
        response.json.side_effect = ValueError("not json")
        mock_post.return_value = response
        sender = BroadcastSender(create_context(project=_default_project()))

        with pytest.raises(BroadcastSenderError, match="503"):
            sender.send({"text": "Hello"}, files=[b"abc"])

        assert mock_post.call_count == 1

    @patch("weni.broadcasts.sender.requests.post")
    def test_multipart_http_error_without_a_response_body(self, mock_post):
        response = MagicMock()
        response.status_code = 400
        error = requests.exceptions.HTTPError("boom")
        error.response = None  # type: ignore[assignment]  # HTTPError.response is optional at runtime
        response.raise_for_status.side_effect = error
        mock_post.return_value = response
        sender = BroadcastSender(create_context(project=_default_project()))

        with pytest.raises(BroadcastSenderError, match="request failed"):
            sender.send({"text": "Hello"}, files=[b"abc"])

    @patch("weni.broadcasts.sender.requests.post")
    def test_multipart_400_with_unreadable_body_omits_the_body(self, mock_post):
        response = _error_response(400, {"files": {"0": ["nope"]}})
        response.json.side_effect = ValueError("not json")
        mock_post.return_value = response
        sender = BroadcastSender(create_context(project=_default_project()))

        with pytest.raises(BroadcastSenderError, match="returned 400$"):
            sender.send({"text": "Hello"}, files=[b"abc"])


def _ok_response() -> MagicMock:
    response = MagicMock()
    response.status_code = 201
    response.json.return_value = {"id": 1}
    response.raise_for_status.return_value = None
    return response


def _error_response(status: int, body: dict) -> MagicMock:
    response = MagicMock()
    response.status_code = status
    response.text = str(body)
    response.json.return_value = body
    response.raise_for_status.side_effect = requests.exceptions.HTTPError(response=response)
    return response
