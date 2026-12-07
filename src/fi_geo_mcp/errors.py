"""Structured domain errors and secret redaction for fi-geo-mcp."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

ErrorCode = Literal[
    "INVALID_INPUT",
    "INVALID_COORDINATES",
    "OUT_OF_FINLAND_BOUNDS",
    "MISSING_API_KEY",
    "UPSTREAM_AUTH_ERROR",
    "UPSTREAM_RATE_LIMITED",
    "UPSTREAM_TIMEOUT",
    "UPSTREAM_HTTP_ERROR",
    "UPSTREAM_PARSE_ERROR",
    "UPSTREAM_RESPONSE_TOO_LARGE",
]

_API_KEY_QUERY_RE = re.compile(r"(api[-_]?key=)([^&\s'\"]+)", re.IGNORECASE)
_BASIC_AUTH_RE = re.compile(r"(Authorization:\s*Basic\s+)(\S+)", re.IGNORECASE)


def redact_secrets(text: str, secret_value: str | None = None) -> str:
    """Scrub API keys and Basic Auth headers from error messages and logs."""
    cleaned = text
    if secret_value:
        cleaned = cleaned.replace(secret_value, "[REDACTED]")
    cleaned = _API_KEY_QUERY_RE.sub(r"\1[REDACTED]", cleaned)
    cleaned = _BASIC_AUTH_RE.sub(r"\1[REDACTED]", cleaned)
    return cleaned


class ToolErrorResponse(BaseModel):
    """Consistent structured error payload returned by all MCP tools."""

    error: ErrorCode = Field(..., description="Machine-readable error code.")
    message: str = Field(
        ..., description="Concise, actionable error message (never contains secrets)."
    )
    details: dict[str, str | int | float | None] | None = Field(
        default=None,
        description="Optional structured context (e.g., retry_after_seconds, upstream_status).",
    )


class FiGeoError(Exception):
    """Base domain exception convertible to ToolErrorResponse."""

    code: ErrorCode = "INVALID_INPUT"

    def __init__(
        self,
        message: str,
        *,
        code: ErrorCode | None = None,
        details: dict[str, str | int | float | None] | None = None,
    ) -> None:
        super().__init__(message)
        if code is not None:
            self.code = code
        self.message = message
        self.details = details

    def to_response(self, secret_value: str | None = None) -> ToolErrorResponse:
        sanitized_details: dict[str, str | int | float | None] | None = None
        if self.details is not None:
            sanitized_details = {
                k: redact_secrets(v, secret_value) if isinstance(v, str) else v
                for k, v in self.details.items()
            }
        return ToolErrorResponse(
            error=self.code,
            message=redact_secrets(self.message, secret_value),
            details=sanitized_details,
        )


class InvalidInputError(FiGeoError):
    code: ErrorCode = "INVALID_INPUT"


class InvalidCoordinateError(FiGeoError):
    code: ErrorCode = "INVALID_COORDINATES"


class OutOfFinlandBoundsError(FiGeoError):
    code: ErrorCode = "OUT_OF_FINLAND_BOUNDS"


class MissingApiKeyError(FiGeoError):
    code: ErrorCode = "MISSING_API_KEY"


class UpstreamAuthError(FiGeoError):
    code: ErrorCode = "UPSTREAM_AUTH_ERROR"


class UpstreamRateLimitError(FiGeoError):
    code: ErrorCode = "UPSTREAM_RATE_LIMITED"


class UpstreamTimeoutError(FiGeoError):
    code: ErrorCode = "UPSTREAM_TIMEOUT"


class UpstreamHttpError(FiGeoError):
    code: ErrorCode = "UPSTREAM_HTTP_ERROR"


class UpstreamParseError(FiGeoError):
    code: ErrorCode = "UPSTREAM_PARSE_ERROR"


class UpstreamResponseTooLargeError(FiGeoError):
    code: ErrorCode = "UPSTREAM_RESPONSE_TOO_LARGE"
