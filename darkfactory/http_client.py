"""HTTP client with retry logic for dark factory scenario execution."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any

import httpx

logger = logging.getLogger("darkfactory.http")


@dataclass
class StepResponse:
    """Result of a single HTTP step."""
    status: int
    json_body: Any | None
    body_text: str
    headers: dict[str, str] = field(default_factory=dict)


async def health_check(
    client: httpx.AsyncClient,
    base_url: str,
    health_path: str = "/health",
    timeout_seconds: int = 30,
) -> None:
    """Check the health endpoint of the target service.

    Raises:
        RuntimeError: If health check fails or times out.
    """
    url = f"{base_url.rstrip('/')}{health_path}"
    logger.info("Checking health endpoint: %s (timeout: %ds)", url, timeout_seconds)

    deadline = asyncio.get_event_loop().time() + timeout_seconds
    last_error: Exception | None = None

    while asyncio.get_event_loop().time() < deadline:
        try:
            resp = await client.get(url, timeout=5.0)
            if 200 <= resp.status_code < 300:
                logger.info("Health check passed: %d", resp.status_code)
                return
            last_error = RuntimeError(f"Health check returned {resp.status_code}: {resp.text[:200]}")
        except (httpx.HTTPError, OSError) as exc:
            last_error = exc
        await asyncio.sleep(2.0)

    raise RuntimeError(f"Health check timed out after {timeout_seconds}s: {last_error}")


async def send_with_retry(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    json_body: Any | None = None,
    headers: dict[str, str] | None = None,
    timeout_seconds: float = 10.0,
    max_attempts: int = 3,
    backoff_ms: int = 1000,
) -> StepResponse:
    """Send an HTTP request with retry logic.

    Returns:
        StepResponse with status, parsed JSON (if applicable), raw body text, and headers.

    Raises:
        RuntimeError: If all attempts fail.
    """
    last_error: Exception | None = None

    for attempt in range(1, max_attempts + 1):
        try:
            kwargs: dict[str, Any] = {"timeout": timeout_seconds}
            if json_body is not None:
                kwargs["json"] = json_body
            if headers:
                kwargs["headers"] = headers

            resp = await client.request(method.upper(), url, **kwargs)

            body_text = resp.text
            try:
                json_parsed = resp.json()
            except Exception:
                json_parsed = None

            resp_headers = dict(resp.headers)

            return StepResponse(
                status=resp.status_code,
                json_body=json_parsed,
                body_text=body_text,
                headers=resp_headers,
            )

        except (httpx.HTTPError, OSError) as exc:
            last_error = exc
            if attempt < max_attempts:
                logger.warning(
                    "Request failed (attempt %d/%d): %s. Retrying in %dms...",
                    attempt, max_attempts, exc, backoff_ms,
                )
                await asyncio.sleep(backoff_ms / 1000.0)
            else:
                logger.error("Request failed after %d attempts: %s", max_attempts, exc)

    raise RuntimeError(f"Request failed after {max_attempts} attempts: {last_error}")


def build_client(
    auth_header: str | None = None,
    auth_key: str | None = None,
) -> httpx.AsyncClient:
    """Build an httpx async client with optional default auth header."""
    default_headers: dict[str, str] = {}
    if auth_header and auth_key and auth_key.strip():
        default_headers[auth_header] = auth_key
    return httpx.AsyncClient(headers=default_headers, follow_redirects=True)
