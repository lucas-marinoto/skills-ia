"""
providers/base.py — Provider interface and shared error type.

Defines the contract that every LLM provider must satisfy.

Adding a new provider (e.g. Anthropic, OpenAI, Ollama) means writing a
class that implements these three members. No base class to inherit from —
Python's structural subtyping (Protocol) handles the check automatically.

Example — minimal provider skeleton:
    class AnthropicClient:
        def send_message(self, text: str) -> str:
            ...  # call Anthropic API, return reply text

        def reset(self) -> None:
            ...  # clear conversation state

        @property
        def conversation_id(self) -> str | None:
            ...  # return session ID or None
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable


class ProviderError(Exception):
    """
    Raised by any LLM provider on unrecoverable communication errors.

    Catching this in main.py handles all providers uniformly —
    no need to import provider-specific error classes.
    """


@runtime_checkable
class LLMProvider(Protocol):
    """
    Structural interface for LLM providers.

    Any class that implements these three members is a valid provider.
    No inheritance required — structural subtyping (duck typing) applies.

    Engine accepts LLMProvider, not a concrete class, so providers are
    swappable without touching the engine or any other module.
    """

    def send_message(self, text: str) -> str:
        """
        Send a message and return the model's plain-text reply.

        Implementations are responsible for authentication, session
        management, retries, and any async/polling mechanics. The engine
        only cares about the returned string.

        Args:
            text: The message to send.

        Returns:
            The model's reply as a plain string.

        Raises:
            ProviderError: On unrecoverable communication failure.
        """
        ...

    def reset(self) -> None:
        """
        Clear the current session so the next send_message starts fresh.

        Implementations should discard any cached conversation ID,
        session token, or equivalent state.
        """
        ...

    @property
    def conversation_id(self) -> str | None:
        """
        Current session or conversation identifier, or None before the
        first message. Used for display and diagnostics only.
        """
        ...
