"""The HTTP client of the operator's LLM provider, with one total deadline."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx


class DeadlineClient(httpx.AsyncClient):
    """End each non-streamed request at ``seconds``, from connection to last body byte.

    An httpx timeout limits each step alone (connect, write, each read, pool), so a
    server that answers in slow pieces can exceed it. The expiry is an
    ``httpx.TimeoutException``; the adapters already turn it into ``LLMProviderError``.
    """

    def __init__(self, seconds: float) -> None:
        super().__init__(timeout=seconds)
        self._deadline_seconds = seconds

    async def send(self, request: httpx.Request, **kwargs: Any) -> httpx.Response:
        try:
            async with asyncio.timeout(self._deadline_seconds):
                return await super().send(request, **kwargs)
        except TimeoutError as error:
            raise httpx.TimeoutException(
                f"No complete response within {self._deadline_seconds:g} s", request=request
            ) from error
