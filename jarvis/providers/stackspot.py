"""StackSpot AI Agents API provider for Jarvis.

Uses the current REST chat endpoint documented by StackSpot:
POST /v1/agent/{agent_id}/chat
with optional conversation continuity via use_conversation/conversation_id.
"""
from __future__ import annotations

import logging
import random
import time
from typing import Optional

import requests

from jarvis.config import Config
from jarvis.providers.base import ProviderError

logger = logging.getLogger(__name__)


class StackSpotClient:
    def __init__(self, config: Config) -> None:
        self._cfg = config
        self._token: Optional[str] = None
        self._token_expiry: float = 0.0
        self._conversation_id: Optional[str] = None
        self._http = requests.Session()
        self._http.headers.update({"Content-Type": "application/json"})
        self._last_usage: dict = {}
        self._total_usage: dict[str, int] = {"user": 0, "enrichment": 0, "output": 0}

    def send_message(self, text: str) -> str:
        token = self._get_valid_token()
        endpoint = f"{self._cfg.api_url}/v1/agent/{self._cfg.agent_id}/chat"
        payload: dict = {
            "streaming": False,
            "user_prompt": text,
            "stackspot_knowledge": self._cfg.stackspot_knowledge,
            "return_ks_in_response": False,
            "use_conversation": True,
        }
        if self._conversation_id:
            payload["conversation_id"] = self._conversation_id

        response = self._request_with_retry(endpoint, token, payload)
        body = _json_body(response, "agent chat")

        message = body.get("message")
        if isinstance(message, (dict, list)):
            import json
            message = json.dumps(message, ensure_ascii=False)
        if not isinstance(message, str) or not message.strip():
            raise ProviderError(f"StackSpot response contained no message: {body}")

        conversation_id = body.get("conversation_id")
        if conversation_id:
            self._conversation_id = str(conversation_id)

        tokens = body.get("tokens")
        if isinstance(tokens, dict):
            self._last_usage = tokens
            for key in self._total_usage:
                try:
                    self._total_usage[key] += int(tokens.get(key, 0) or 0)
                except (TypeError, ValueError):
                    pass

        return message.strip()

    def reset(self) -> None:
        self._conversation_id = None

    def resume(self, conversation_id: str) -> None:
        self._conversation_id = conversation_id.strip() or None

    @property
    def conversation_id(self) -> Optional[str]:
        return self._conversation_id

    @property
    def last_usage(self) -> dict:
        return dict(self._last_usage)

    @property
    def total_usage(self) -> dict[str, int]:
        return dict(self._total_usage)

    def _get_valid_token(self, force_refresh: bool = False) -> str:
        if not force_refresh and self._token and time.time() < self._token_expiry - 60:
            return self._token

        try:
            resp = self._http.post(
                self._cfg.auth_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self._cfg.client_id,
                    "client_secret": self._cfg.client_key,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=30,
            )
        except requests.RequestException as exc:
            raise ProviderError(f"StackSpot token request failed: {exc}") from exc

        _require_ok(resp, "token request")
        body = _json_body(resp, "token request")
        token = body.get("access_token")
        if not token:
            raise ProviderError("StackSpot token response contained no access_token")
        self._token = str(token)
        self._token_expiry = time.time() + int(body.get("expires_in", 3600))
        return self._token

    def _request_with_retry(self, endpoint: str, token: str, payload: dict) -> requests.Response:
        attempts = max(1, self._cfg.max_retries + 1)
        current_token = token
        refreshed = False

        for attempt in range(1, attempts + 1):
            try:
                resp = self._http.post(
                    endpoint,
                    headers=_bearer(current_token),
                    json=payload,
                    timeout=self._cfg.request_timeout,
                )
            except requests.RequestException as exc:
                if attempt >= attempts:
                    raise ProviderError(f"StackSpot agent request failed: {exc}") from exc
                _sleep_backoff(attempt)
                continue

            if resp.status_code in (401, 403) and not refreshed:
                current_token = self._get_valid_token(force_refresh=True)
                refreshed = True
                continue

            if resp.status_code == 429 or 500 <= resp.status_code < 600:
                if attempt < attempts:
                    retry_after = _retry_after_seconds(resp)
                    time.sleep(retry_after if retry_after is not None else _backoff_seconds(attempt))
                    continue

            _require_ok(resp, "agent chat")
            return resp

        raise ProviderError("StackSpot agent request exhausted retries")


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _json_body(resp: requests.Response, context: str) -> dict:
    try:
        body = resp.json()
    except ValueError as exc:
        raise ProviderError(f"StackSpot {context} returned invalid JSON: {resp.text[:400]}") from exc
    if not isinstance(body, dict):
        raise ProviderError(f"StackSpot {context} returned unexpected JSON: {body!r}")
    return body


def _require_ok(resp: requests.Response, context: str) -> None:
    if not resp.ok:
        raise ProviderError(
            f"StackSpot API error ({context}): HTTP {resp.status_code} — {resp.text[:400]}"
        )


def _retry_after_seconds(resp: requests.Response) -> float | None:
    value = resp.headers.get("Retry-After")
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        return None


def _backoff_seconds(attempt: int) -> float:
    return min(8.0, (2 ** (attempt - 1)) + random.uniform(0, 0.25))


def _sleep_backoff(attempt: int) -> None:
    time.sleep(_backoff_seconds(attempt))
