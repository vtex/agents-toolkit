"""
Tests for Broadcast class.
"""

from unittest.mock import MagicMock, patch

import pytest

from weni.broadcasts.broadcast import Broadcast
from weni.broadcasts.messages import Text
from weni.broadcasts.sender import BroadcastMediaError, BroadcastSenderError
from weni.context import Context


def create_context(
    project: dict | None = None,
    credentials: dict | None = None,
    globals: dict | None = None,
    contact: dict | None = None,
) -> Context:
    """Helper to create a Context for testing."""
    return Context(
        credentials=credentials or {},
        parameters={},
        globals=globals or {},
        contact=contact or {},
        project=project or {},
        constants={},
    )


class TestBroadcast:
    """Tests for Broadcast instance-based API."""

    def test_broadcast_requires_tool(self):
        """Test that Broadcast takes a tool instance."""
        mock_tool = MagicMock()
        mock_tool.context = create_context()
        mock_tool._pending_operations = {"messages_sent": []}

        broadcast = Broadcast(mock_tool)
        assert broadcast._tool is mock_tool

    @patch("weni.broadcasts.sender.BroadcastSender")
    def test_send_registers_and_sends(self, mock_sender_class):
        """Test that send registers the message on the tool and sends via HTTP."""
        order: list[str] = []
        mock_sender = MagicMock()
        mock_sender.send.side_effect = lambda *args, **kwargs: order.append("send") or {"id": 1}
        mock_sender_class.return_value = mock_sender

        mock_tool = MagicMock()
        mock_tool.context = create_context(project={"auth_token": "tk"})
        mock_tool._pending_operations = {"messages_sent": []}
        mock_tool._register_operation.side_effect = lambda *args, **kwargs: order.append("register")

        with patch.object(Broadcast, '_get_sender', return_value=mock_sender):
            broadcast = Broadcast(mock_tool)
            broadcast.send(Text(text="Hello!"))

        assert order == ["send", "register"]
        mock_tool._register_operation.assert_called_once_with("messages_sent", {"text": "Hello!"})
        mock_sender.send.assert_called_once_with({"text": "Hello!"}, files=None)

    @patch("weni.broadcasts.sender.BroadcastSender")
    def test_send_does_not_register_when_sender_fails(self, mock_sender_class):
        mock_sender = MagicMock()
        mock_sender.send.side_effect = BroadcastSenderError("rejected")
        mock_sender_class.return_value = mock_sender

        mock_tool = MagicMock()
        mock_tool.context = create_context(project={"auth_token": "tk"})
        mock_tool._pending_operations = {"messages_sent": []}

        with patch.object(Broadcast, "_get_sender", return_value=mock_sender):
            broadcast = Broadcast(mock_tool)
            with pytest.raises(BroadcastSenderError):
                broadcast.send(Text(text="Hello!"))

        mock_tool._register_operation.assert_not_called()

    @patch("weni.broadcasts.sender.BroadcastSender")
    def test_send_many_registers_all_and_sends_batch(self, mock_sender_class):
        """Test that send_many registers all messages and sends as batch."""
        order: list[tuple[str, str]] = []
        mock_sender = MagicMock()

        def prepare(payload, files=None):
            order.append(("prepare", payload["text"]))
            return payload

        def post(prepared):
            order.append(("post", prepared["text"]))
            return {"id": 1}

        mock_sender.prepare.side_effect = prepare
        mock_sender.post.side_effect = post
        mock_sender_class.return_value = mock_sender

        mock_tool = MagicMock()
        mock_tool.context = create_context(project={"auth_token": "tk"})
        mock_tool._pending_operations = {"messages_sent": []}
        mock_tool._register_operation.side_effect = lambda key, value: order.append(("register", value["text"]))

        with patch.object(Broadcast, '_get_sender', return_value=mock_sender):
            broadcast = Broadcast(mock_tool)
            broadcast.send_many([Text(text="Msg 1"), Text(text="Msg 2")])

        assert order == [
            ("prepare", "Msg 1"),
            ("prepare", "Msg 2"),
            ("post", "Msg 1"),
            ("register", "Msg 1"),
            ("post", "Msg 2"),
            ("register", "Msg 2"),
        ]
        mock_sender.send_batch.assert_not_called()

    def test_send_many_rejects_a_files_length_mismatch(self):
        mock_tool = MagicMock()
        mock_tool.context = create_context()
        mock_tool._pending_operations = {"messages_sent": []}
        broadcast = Broadcast(mock_tool)

        with pytest.raises(BroadcastMediaError):
            broadcast.send_many([Text(text="Msg 1")], files=[[b"a"], [b"b"]])

        mock_tool._register_operation.assert_not_called()

    def test_send_many_empty_does_nothing(self):
        """Test that send_many with empty list does nothing."""
        mock_tool = MagicMock()
        mock_tool.context = create_context()
        mock_tool._pending_operations = {"messages_sent": []}

        broadcast = Broadcast(mock_tool)
        broadcast.send_many([])

        mock_tool._register_operation.assert_not_called()


class TestBroadcastIsolation:
    """Tests that broadcasts are isolated per tool execution."""

    def test_register_operation_appends(self):
        """Test that _register_operation appends to the named list."""
        from weni.tool import Tool

        mock_instance = object.__new__(Tool)
        mock_instance._pending_operations = {"messages_sent": []}

        mock_instance._register_operation("messages_sent", {"text": "Hello"})
        mock_instance._register_operation("messages_sent", {"text": "World"})

        assert len(mock_instance._pending_operations["messages_sent"]) == 2
        assert mock_instance._pending_operations["messages_sent"][0]["text"] == "Hello"
        assert mock_instance._pending_operations["messages_sent"][1]["text"] == "World"

    def test_separate_tools_have_separate_operations(self):
        """Test that two tool instances don't share pending operations."""
        from weni.tool import Tool

        tool1 = object.__new__(Tool)
        tool1._pending_operations = {"messages_sent": []}

        tool2 = object.__new__(Tool)
        tool2._pending_operations = {"messages_sent": []}

        tool1._register_operation("messages_sent", {"text": "From tool 1"})
        tool2._register_operation("messages_sent", {"text": "From tool 2"})

        assert len(tool1._pending_operations["messages_sent"]) == 1
        assert tool1._pending_operations["messages_sent"][0]["text"] == "From tool 1"
        assert len(tool2._pending_operations["messages_sent"]) == 1
        assert tool2._pending_operations["messages_sent"][0]["text"] == "From tool 2"
