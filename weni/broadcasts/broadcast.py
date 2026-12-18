"""
Broadcast class for sending messages during tool execution.

This provides the foundation for sending WhatsApp messages
during tool execution via the Flows WhatsApp Broadcasts API.
"""

from collections.abc import Sequence
from typing import TYPE_CHECKING

from weni.broadcasts.messages import Message
from weni.broadcasts.sender import BroadcastSender

if TYPE_CHECKING:
    from weni.broadcasts.sender import BroadcastFile, BroadcastSender
    from weni.tool import Tool

# Context variable for storing pending messages per execution context.
# This provides proper isolation between:
# - Concurrent tool executions
# - Sequential invocations in warm Lambda starts
# - Multiple requests in long-running processes
# Note: Default is None to avoid mutable default value sharing issues


class Broadcast:
    """
    Static class for sending broadcast messages during tool execution.

    Messages sent via Broadcast.send() are POSTed directly to the
    Flows WhatsApp Broadcasts API.

    Setup:
        The sender is automatically configured by Tool.__new__() using
        the execution context. No manual setup is needed.

    Example:
        ```python
        from weni.broadcasts import Broadcast, Text
        from weni.responses import FinalResponse

        class MyTool(Tool):
            def execute(self, context: Context):
                Broadcast(self).send(Text(text="Processing your request..."))
                result = do_work()
                return FinalResponse()
        ```

    Shorthand via Tool:
        ``self.send_broadcast(message)`` is equivalent to ``self.broadcasts.send(message)``.
    """

    # Exposes self.send_broadcast on any Tool instance without adding a method to Tool.
    _tool_methods: dict[str, str] = {"send_broadcast": "send"}
    def __init__(self, tool: "Tool"):
        self._tool = tool

    def _get_sender(self) -> "BroadcastSender":
        from weni.broadcasts.sender import BroadcastSender
        return BroadcastSender(self._tool.context)

    def send(self, message: Message, *, files: Sequence["BroadcastFile"] | None = None) -> None:
        """
        Send a broadcast message to the contact via the Flows API.

        Args:
            message: The Message object to send (Text, QuickReply, and the rest).
            files: Optional bytes or binary files. None or empty keeps the JSON
                POST. File bytes are not stored in messages_sent.
        """
        payload = message.format_message()
        sender = self._get_sender()
        sender.send(payload, files=files)
        self._tool._register_operation("messages_sent", payload)

    def send_many(
        self,
        messages: list[Message],
        *,
        files: Sequence[Sequence["BroadcastFile"] | None] | None = None,
    ) -> None:
        """
        Send multiple broadcast messages.

        Args:
            messages: List of Message objects to send.
            files: Optional sequence aligned by index with messages. None keeps
                every message on JSON. A different length is rejected before
                any file is read and before any POST.

        Raises:
            BroadcastMediaError: If files and messages have different lengths,
                or a file fails local checks.
        """
        from weni.broadcasts.sender import BroadcastMediaError

        if files is not None and len(files) != len(messages):
            raise BroadcastMediaError(
                f"files length {len(files)} does not match messages length {len(messages)}."
            )
        if not messages:
            return

        sender = self._get_sender()
        prepared_jobs = []
        for index, message in enumerate(messages):
            payload = message.format_message()
            message_files = None if files is None else files[index]
            prepared_jobs.append((payload, sender.prepare(payload, message_files)))
        for payload, prepared in prepared_jobs:
            sender.post(prepared)
            self._tool._register_operation("messages_sent", payload)
