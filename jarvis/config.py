"""Configuration for Jarvis Agent."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

load_dotenv()


@dataclass
class Config:
    client_id: str = ""
    client_key: str = ""
    realm: str = ""
    agent_id: str = ""

    api_url: str = "https://genai-inference-app.stackspot.com"
    auth_url_template: str = "https://idm.stackspot.com/{realm}/oidc/oauth/token"

    max_turns: int = 50
    request_timeout: float = 120.0
    max_retries: int = 3
    stagnation_threshold: int = 3
    max_protocol_repairs: int = 3
    max_actions_per_turn: int = 20
    rollback_on_failure: bool = False
    audit_enabled: bool = True
    stackspot_knowledge: bool = True

    # Model-context efficiency. ``balanced`` is the default; ``lean`` is useful
    # for exploratory/large-output work and ``full`` is primarily a debugging aid.
    context_mode: str = "balanced"
    result_store_max_items: int = 200
    context_pin_interval: int = 8

    blocked_commands: list[str] = field(default_factory=list)

    @property
    def auth_url(self) -> str:
        return self.auth_url_template.format(realm=self.realm)

    def validate(self) -> None:
        missing = [
            name
            for name, val in [
                ("CLIENT_ID", self.client_id),
                ("CLIENT_KEY", self.client_key),
                ("STACKSPOT_REALM", self.realm),
                ("STACKSPOT_AGENT_ID", self.agent_id),
            ]
            if not val
        ]
        if missing:
            raise ValueError(
                "Missing required environment variables: " + ", ".join(missing) + "\n"
                "Copy .env.example to .env and fill in your credentials."
            )
        if self.max_turns < 1:
            raise ValueError("JARVIS_MAX_TURNS must be >= 1")
        if self.stagnation_threshold < 2:
            raise ValueError("JARVIS_STAGNATION_THRESHOLD must be >= 2")
        if self.max_actions_per_turn < 1:
            raise ValueError("JARVIS_MAX_ACTIONS_PER_TURN must be >= 1")
        if self.context_mode not in {"lean", "balanced", "full"}:
            raise ValueError("JARVIS_CONTEXT_MODE must be lean, balanced, or full")
        if self.result_store_max_items < 20:
            raise ValueError("JARVIS_RESULT_STORE_MAX_ITEMS must be >= 20")
        if self.context_pin_interval < 3:
            raise ValueError("JARVIS_CONTEXT_PIN_INTERVAL must be >= 3")


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def load_config() -> Config:
    cfg = Config(
        client_id=os.getenv("CLIENT_ID", ""),
        client_key=os.getenv("CLIENT_KEY", ""),
        realm=os.getenv("STACKSPOT_REALM", ""),
        agent_id=os.getenv("STACKSPOT_AGENT_ID", ""),
        api_url=os.getenv("STACKSPOT_API_URL", "https://genai-inference-app.stackspot.com").rstrip("/"),
        auth_url_template=os.getenv(
            "STACKSPOT_AUTH_URL",
            "https://idm.stackspot.com/{realm}/oidc/oauth/token",
        ),
        max_turns=int(os.getenv("JARVIS_MAX_TURNS", "50")),
        request_timeout=float(os.getenv("JARVIS_REQUEST_TIMEOUT", "120")),
        max_retries=int(os.getenv("JARVIS_MAX_RETRIES", "3")),
        stagnation_threshold=int(os.getenv("JARVIS_STAGNATION_THRESHOLD", "3")),
        max_protocol_repairs=int(os.getenv("JARVIS_MAX_PROTOCOL_REPAIRS", "3")),
        max_actions_per_turn=int(os.getenv("JARVIS_MAX_ACTIONS_PER_TURN", "20")),
        rollback_on_failure=_env_bool("JARVIS_ROLLBACK_ON_FAILURE", False),
        audit_enabled=_env_bool("JARVIS_AUDIT_ENABLED", True),
        stackspot_knowledge=_env_bool("STACKSPOT_KNOWLEDGE", True),
        context_mode=os.getenv("JARVIS_CONTEXT_MODE", "balanced").strip().lower(),
        result_store_max_items=int(os.getenv("JARVIS_RESULT_STORE_MAX_ITEMS", "200")),
        context_pin_interval=int(os.getenv("JARVIS_CONTEXT_PIN_INTERVAL", "8")),
    )
    extra = os.getenv("JARVIS_BLOCKED_COMMANDS", "")
    if extra:
        cfg.blocked_commands = [p.strip() for p in extra.split(",") if p.strip()]
    cfg.validate()
    return cfg
