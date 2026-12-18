"""
HTTP-based broadcast sender.

Sends broadcast messages directly to the Flows WhatsApp Broadcasts API
via HTTP POST during tool execution.

BroadcastFile is the accepted media input: bytes or a binary file object.
Paths and strings are rejected before any request is sent.
"""

import json
import logging
import os
import time
from collections.abc import Sequence
from typing import Any, BinaryIO

import requests

from weni.context import Context

logger = logging.getLogger("weni.broadcasts.sender")

# bytes or a binary file. Documented here because a type alias cannot carry a docstring.
BroadcastFile = bytes | BinaryIO


class BroadcastSenderError(Exception):
    """Raised when there's an error sending a broadcast."""

    pass


class BroadcastSenderConfigError(BroadcastSenderError):
    """Raised when the sender is not properly configured."""

    pass


class BroadcastMediaError(BroadcastSenderError):
    """Raised when file inputs fail local checks before any HTTP call.

    The message names the zero-based file position, the file count, or the
    total size. It does not include file bytes.

    BroadcastFile, the value this error rejects, is bytes or a binary file
    object. A path, a string, a bytearray, or a memoryview is not a BroadcastFile.
    """

    pass


class _PreparedBroadcast:
    """One POST that has already had its files read.

    File bytes live on ``_blobs`` so they are not a public attribute.
    """

    def __init__(self, body: dict[str, Any], blobs: tuple[bytes, ...] | None) -> None:
        self.body = body
        self._blobs = blobs


class BroadcastSender:
    """
    Sends broadcast messages directly to the Flows WhatsApp Broadcasts API.

    The sender extracts configuration from the Context and environment variables,
    builds the request payload, and POSTs to the Flows API.

    Configuration priority:
        1. context.project
        2. context.credentials
        3. context.globals
        4. Environment variables

    Required configuration:
        - Flows URL: `flows_url` or `FLOWS_BASE_URL` env var
        - Auth Token: `auth_token` in context.project

    Optional configuration:
        - Channel UUID: `channel_uuid` or `BROADCAST_CHANNEL_UUID` env var
    """

    BROADCASTS_PATH = "/api/v2/whatsapp_broadcasts.json"
    DEFAULT_FLOWS_URL = "https://flows.weni.ai"
    MAX_BROADCAST_FILES = 10
    MAX_BROADCAST_FILES_TOTAL_BYTES = 100 * 1024 * 1024
    BROADCAST_CONNECT_TIMEOUT_SECONDS = 10
    BROADCAST_READ_TIMEOUT_SECONDS = 180
    BROADCAST_MEDIA_MAX_ATTEMPTS = 2
    BROADCAST_MEDIA_RETRY_BACKOFF_SECONDS = 1
    MEDIA_STORAGE_UNAVAILABLE_DETAIL = "Media storage temporarily unavailable"

    def __init__(self, context: Context):
        self.context = context

        flows_url = self._get_config("flows_url", "FLOWS_BASE_URL", required=False) or self.DEFAULT_FLOWS_URL
        self.flows_url: str = flows_url.rstrip("/")

        self.auth_token = self._get_auth_token()
        self.project_uuid = self._get_config("uuid", "PROJECT_UUID", required=False)
        self.channel_uuid = self._get_config("channel_uuid", "BROADCAST_CHANNEL_UUID", required=False)

    def _get_config(self, key: str, env_var: str, required: bool = True) -> str | None:
        """
        Get a configuration value from context or environment.

        Priority: project > credentials > globals > environment
        """
        value = (
            self.context.project.get(key)
            or self.context.credentials.get(key)
            or self.context.contact.get(key)
            or self.context.globals.get(key)
            or os.environ.get(env_var)
        )

        if required and not value:
            raise BroadcastSenderConfigError(
                f"Missing required configuration: '{key}' not found in context "
                f"and '{env_var}' environment variable not set."
            )

        return value

    def _get_auth_token(self) -> str | None:
        """Get the auth token from context.project."""
        return self.context.project.get("auth_token")

    def _get_contact_urn(self) -> str | None:
        """
        Get the contact URN from context.

        Priority: contact.urns > contact.urn > parameters.contact_urn
        """
        urns = self.context.contact.get("urns")
        if urns and isinstance(urns, (list, tuple)) and len(urns) > 0:
            return urns[0]
        return self.context.contact.get("urn") or self.context.parameters.get("contact_urn")

    def _build_url(self) -> str:
        return f"{self.flows_url}{self.BROADCASTS_PATH}"

    def _build_headers(self) -> dict[str, str]:
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.auth_token:
            headers["Authorization"] = f"Bearer {self.auth_token}"
        return headers

    def _build_request_body(self, message_payload: dict[str, Any]) -> dict[str, Any]:
        """
        Build the JSON body for the Flows WhatsApp Broadcasts API.

        Args:
            message_payload: The formatted message from Message.format_message().

        Returns:
            The request body dict.
        """
        contact_urn = self._get_contact_urn()

        body: dict[str, Any] = {"msg": message_payload}

        if contact_urn:
            body["urns"] = [contact_urn]

        if self.channel_uuid:
            body["channel"] = self.channel_uuid

        return body

    def _timeout(self) -> tuple[int, int]:
        return (self.BROADCAST_CONNECT_TIMEOUT_SECONDS, self.BROADCAST_READ_TIMEOUT_SECONDS)

    def _auth_headers(self) -> dict[str, str]:
        """Authorization only. Multipart must not set Content-Type."""
        if self.auth_token:
            return {"Authorization": f"Bearer {self.auth_token}"}
        return {}

    def _read_files(self, files: Sequence[BroadcastFile] | None) -> tuple[bytes, ...] | None:
        """Read each file once. This is the only method that calls read().

        None or an empty sequence selects the JSON POST. The caller's file
        objects are not closed.

        Raises:
            BroadcastMediaError: On a bad type, an empty file, too many files,
                or a total size above the cap.
        """
        if not files:
            return None
        if len(files) > self.MAX_BROADCAST_FILES:
            raise BroadcastMediaError(
                f"File {self.MAX_BROADCAST_FILES} exceeds the limit of {self.MAX_BROADCAST_FILES} files."
            )
        blobs: list[bytes] = []
        total = 0
        for position, item in enumerate(files):
            blob = self._read_one_file(item, position)
            total += len(blob)
            if total > self.MAX_BROADCAST_FILES_TOTAL_BYTES:
                raise BroadcastMediaError(
                    f"File {position} takes the total over {self.MAX_BROADCAST_FILES_TOTAL_BYTES} bytes."
                )
            blobs.append(blob)
        return tuple(blobs)

    def _read_one_file(self, item: BroadcastFile, position: int) -> bytes:
        if isinstance(item, (str, os.PathLike)):
            raise BroadcastMediaError(
                f"File {position} must be bytes or a binary file, not a path or string."
            )
        if isinstance(item, (bytearray, memoryview)):
            raise BroadcastMediaError(
                f"File {position} must be bytes or a binary file, got {type(item).__name__}."
            )
        if isinstance(item, bytes):
            data: Any = item
        elif hasattr(item, "read"):
            data = item.read()
        else:
            raise BroadcastMediaError(
                f"File {position} must be bytes or a binary file, got {type(item).__name__}."
            )
        if not isinstance(data, bytes):
            raise BroadcastMediaError(f"File {position} must be read as bytes, got {type(data).__name__}.")
        if len(data) == 0:
            raise BroadcastMediaError(f"File {position} is empty.")
        return data

    def prepare(
        self,
        message_payload: dict[str, Any],
        files: Sequence[BroadcastFile] | None = None,
    ) -> _PreparedBroadcast:
        """Build the request body and read files. Does not call Flows.

        Args:
            message_payload: The dict from Message.format_message().
            files: Optional media inputs. None or empty stays on JSON.

        Returns:
            A prepared request whose file bytes are private.

        Raises:
            BroadcastMediaError: If files fail local checks.
        """
        body = self._build_request_body(message_payload)
        return _PreparedBroadcast(body, self._read_files(files))

    def post(self, prepared: _PreparedBroadcast) -> dict[str, Any]:
        """POST a prepared broadcast.

        Args:
            prepared: The value returned by prepare().

        Returns:
            The parsed JSON response from Flows.

        Raises:
            BroadcastSenderError: If the POST fails.
        """
        if prepared._blobs is None:
            return self._post_json(prepared.body)
        return self._post_multipart(prepared)

    def _post_json(self, body: dict[str, Any]) -> dict[str, Any]:
        url = self._build_url()
        headers = self._build_headers()
        try:
            response = requests.post(url, headers=headers, json=body, timeout=self._timeout())
            response.raise_for_status()
            return response.json()
        except requests.exceptions.HTTPError as e:
            raise BroadcastSenderError(
                f"Flows API returned {e.response.status_code}: {e.response.text}"
            ) from e
        except requests.exceptions.RequestException as e:
            raise BroadcastSenderError(f"Failed to send broadcast: {e}") from e

    def _post_multipart(self, prepared: _PreparedBroadcast) -> dict[str, Any]:
        url = self._build_url()
        blobs = prepared._blobs or ()
        attempt = 1
        while True:
            try:
                response = requests.post(
                    url,
                    headers=self._auth_headers(),
                    data={"payload": json.dumps(prepared.body)},
                    files=[("files", blob) for blob in blobs],
                    timeout=self._timeout(),
                )
                response.raise_for_status()
                return response.json()
            except requests.exceptions.HTTPError as e:
                response = e.response
                if (
                    response is not None
                    and response.status_code == 503
                    and self._is_storage_unavailable(response)
                    and attempt < self.BROADCAST_MEDIA_MAX_ATTEMPTS
                ):
                    time.sleep(self.BROADCAST_MEDIA_RETRY_BACKOFF_SECONDS)
                    attempt += 1
                    continue
                status = response.status_code if response is not None else None
                self._log_media_failure(status, blobs, attempt)
                raise BroadcastSenderError(self._multipart_error_message(response)) from e
            except requests.exceptions.RequestException as e:
                self._log_media_failure(None, blobs, attempt)
                raise BroadcastSenderError(f"Failed to send broadcast: {e}") from e

    def _is_storage_unavailable(self, response: requests.Response) -> bool:
        try:
            payload = response.json()
        except ValueError:
            return False
        return isinstance(payload, dict) and payload.get("detail") == self.MEDIA_STORAGE_UNAVAILABLE_DETAIL

    def _multipart_error_message(self, response: requests.Response | None) -> str:
        if response is None:
            return "Flows API request failed"
        try:
            parsed = response.json()
        except ValueError:
            parsed = None
        if isinstance(parsed, dict) and set(parsed).issubset({"payload", "files"}):
            return f"Flows API returned {response.status_code}: {parsed}"
        return f"Flows API returned {response.status_code}"

    def _log_media_failure(self, status_code: int | None, blobs: tuple[bytes, ...], attempt: int) -> None:
        logger.error(
            "Broadcast media send failed",
            extra={
                "project_uuid": self.project_uuid,
                "status_code": status_code,
                "file_count": len(blobs),
                "total_bytes": sum(len(blob) for blob in blobs),
                "attempt": attempt,
            },
        )

    def send(
        self,
        message_payload: dict[str, Any],
        *,
        files: Sequence[BroadcastFile] | None = None,
    ) -> dict[str, Any]:
        """
        Send a broadcast message via HTTP POST to the Flows API.

        Args:
            message_payload: The formatted message from Message.format_message().
            files: Optional bytes or binary files. None or empty keeps the JSON POST.
                Each file is read once and the caller's file is not closed.

        Returns:
            The parsed JSON response from Flows.

        Raises:
            BroadcastMediaError: If files fail local checks. No request is sent.
            BroadcastSenderError: If the request fails or returns non-2xx.
        """
        prepared = self.prepare(message_payload, files)
        return self.post(prepared)

    def send_batch(self, message_payloads: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """
        Send multiple broadcast messages sequentially.

        Args:
            message_payloads: List of formatted messages.

        Returns:
            List of JSON responses from Flows.
        """
        results = []
        for payload in message_payloads:
            results.append(self.send(payload))
        return results
