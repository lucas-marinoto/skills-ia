"""Jarvis autonomous execution engine."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Callable, Literal, Optional

from jarvis.config import Config
from jarvis.core.audit import AuditLog
from jarvis.core.checkpoint import ChangeJournal, RollbackReport
from jarvis.core.completion import CompletionGate, ExecutionState
from jarvis.core.context import ContextManager
from jarvis.core.instructions import (
    build_completion_rejection,
    build_initial_prompt,
    build_result_message,
    build_task_pin,
    build_user_input_message,
)
from jarvis.core.protocol import ProtocolError, parse_model_response, protocol_repair_message
from jarvis.core.session import TurnLog
from jarvis.core.stagnation import StagnationTracker
from jarvis.providers import LLMProvider
from jarvis.toolbox.catalog import ActionCatalog
from jarvis.toolbox.parser import Action
from jarvis.toolbox.result import ActionResult, normalize_result

logger = logging.getLogger(__name__)
Outcome = Literal["done", "input_required", "limit_reached", "error"]


@dataclass
class RunSummary:
    final_response: str
    turns_taken: int
    actions_executed: int
    elapsed_seconds: float
    outcome: Outcome
    error_detail: Optional[str] = None
    rollback: RollbackReport | None = None
    context_stats: dict[str, int] | None = None


@dataclass
class EngineHooks:
    on_step_start: Callable[[], None] = lambda: None
    on_step_end: Callable[[], None] = lambda: None
    on_action_start: Callable[[Action], None] = lambda _: None
    on_action_end: Callable[[Action, ActionResult, float], None] = lambda _a, _r, _e: None
    on_approval_required: Callable[[Action, str], bool] = lambda _a, _r: False
    on_input_required: Callable[[str, list[str]], str | None] = lambda _q, _c: None
    on_limit_reached: Callable[[int], None] = lambda _: None


class Engine:
    """Single-agent ReAct loop with deterministic local execution and proof."""

    def __init__(
        self,
        config: Config,
        llm: LLMProvider,
        catalog: ActionCatalog,
        hooks: Optional[EngineHooks] = None,
        completion_gate: Optional[CompletionGate] = None,
    ) -> None:
        self._config = config
        self._llm = llm
        self._catalog = catalog
        self._hooks = hooks or EngineHooks()
        self._completion = completion_gate or CompletionGate(workspace=catalog.workspace)
        self._journal = ChangeJournal(catalog.workspace or ".")
        self._audit = AuditLog(catalog.workspace or ".", enabled=config.audit_enabled)
        self._context = ContextManager(config.context_mode)

    @property
    def journal(self) -> ChangeJournal:
        return self._journal

    def run(self, task: str) -> RunSummary:
        log = TurnLog()
        state = ExecutionState()
        stagnation = StagnationTracker(threshold=self._config.stagnation_threshold)
        started_at = time.monotonic()
        protocol_failures = 0

        preloaded_skills: list[ActionResult] = []
        for skill_name in self._catalog.skill_registry.explicit_names(task):
            result = self._catalog.load_explicit_skill(skill_name)
            if result.success:
                preloaded_skills.append(result)
                self._audit.event("skill_preloaded", skill=skill_name, source=result.metadata.get("source"))

        initial = build_initial_prompt(
            self._catalog,
            task,
            self._completion.project_profile,
            preloaded_skills=preloaded_skills,
            context=self._context,
        )
        log.record_user(initial)
        self._audit.event(
            "run_started", task_chars=len(task), max_turns=self._config.max_turns,
            context_mode=self._config.context_mode,
        )

        for step in range(1, self._config.max_turns + 1):
            outgoing = self._compose_message(log, initial, step)
            self._context.record_outgoing(outgoing)
            self._hooks.on_step_start()
            try:
                response = self._llm.send_message(outgoing)
            except Exception as exc:  # noqa: BLE001
                logger.exception("Communication error on step %d", step)
                self._audit.event("provider_error", step=step, error_type=type(exc).__name__)
                return self._finish_failure(self._error_summary(step, log, started_at, str(exc)))
            finally:
                self._hooks.on_step_end()

            log.record_model(response)

            try:
                decision = parse_model_response(response)
                if len(decision.actions) > self._config.max_actions_per_turn:
                    raise ProtocolError(
                        f"too many actions in one turn ({len(decision.actions)} > "
                        f"{self._config.max_actions_per_turn}); split the batch"
                    )
                protocol_failures = 0
            except ProtocolError as exc:
                protocol_failures += 1
                if protocol_failures >= self._config.max_protocol_repairs:
                    return self._finish_failure(self._error_summary(
                        step,
                        log,
                        started_at,
                        f"Model violated the Jarvis response protocol {protocol_failures} times: {exc}",
                    ))
                log.record_user(protocol_repair_message(str(exc)))
                continue

            if decision.status == "needs_input":
                self._audit.event(
                    "input_required",
                    step=step,
                    question_chars=len(decision.question),
                    choice_count=len(decision.choices),
                )
                answer = self._hooks.on_input_required(decision.question, decision.choices)
                if answer is None or not answer.strip():
                    return RunSummary(
                        final_response=decision.question,
                        turns_taken=step,
                        actions_executed=log.actions_taken,
                        elapsed_seconds=time.monotonic() - started_at,
                        outcome="input_required",
                        context_stats=self._context.stats.as_dict(),
                    )
                self._audit.event("input_supplied", step=step, answer_chars=len(answer))
                log.record_user(build_user_input_message(decision.question, answer.strip()))
                stagnation.reset()
                continue

            if decision.status == "done":
                gate = self._completion.evaluate(state)
                if gate.accepted:
                    final = decision.message or "Task completed and required checks passed."
                    self._audit.event(
                        "completion_accepted", step=step, actions=log.actions_taken,
                        context_saved_chars=self._context.stats.chars_saved,
                        compacted_results=self._context.stats.compacted_results,
                    )
                    return RunSummary(
                        final_response=final,
                        turns_taken=step,
                        actions_executed=log.actions_taken,
                        elapsed_seconds=time.monotonic() - started_at,
                        outcome="done",
                        context_stats=self._context.stats.as_dict(),
                    )
                self._audit.event("completion_rejected", step=step, missing=gate.missing)
                log.record_user(build_completion_rejection(gate.feedback()))
                stagnation.reset()
                continue

            if stagnation.observe(decision.actions):
                self._audit.event("stagnation_detected", step=step, action_count=len(decision.actions))
                log.record_user(
                    "STAGNATION DETECTED: the same action batch has been requested repeatedly. "
                    "Do not repeat it again. Re-read the latest result, identify why the approach "
                    "is not progressing, and choose a materially different action or explain the blocker."
                )
                continue

            results: list[ActionResult] = []
            for action in decision.actions:
                self._audit.action_requested(action)
                approval = self._catalog.approval_requirement(action)
                if approval is not None:
                    approved = self._hooks.on_approval_required(action, approval)
                    self._audit.event("approval_decision", action=action.name, approved=approved, reason=approval)
                    if not approved:
                        result = ActionResult(
                            action=action.name,
                            success=False,
                            output=f"User did not approve this action. Reason: {approval}",
                            error_code="approval_denied",
                        )
                        log.record_result(action.name, result.display_text())
                        state.record(action, result)
                        results.append(result)
                        continue

                self._journal.before(action)
                t0 = time.monotonic()
                self._hooks.on_action_start(action)
                result = normalize_result(action.name, self._catalog.run(action))
                elapsed = time.monotonic() - t0
                self._journal.after(action, result)
                self._audit.action_result(action, result, elapsed)
                self._hooks.on_action_end(action, result, elapsed)
                log.record_result(action.name, result.display_text())
                state.record(action, result)
                results.append(result)

            log.record_user(build_result_message(results, self._context))

        self._hooks.on_limit_reached(self._config.max_turns)
        return self._finish_failure(RunSummary(
            final_response=(
                f"Stopped after {self._config.max_turns} steps without verified completion. "
                "Increase --max-turns or resume with the last diagnostic output."
            ),
            turns_taken=self._config.max_turns,
            actions_executed=log.actions_taken,
            elapsed_seconds=time.monotonic() - started_at,
            outcome="limit_reached",
            context_stats=self._context.stats.as_dict(),
        ))

    def _finish_failure(self, summary: RunSummary) -> RunSummary:
        if self._config.rollback_on_failure and self._journal.touched_files:
            summary.rollback = self._journal.rollback()
        self._audit.event(
            "run_failed", outcome=summary.outcome, error=summary.error_detail,
            rollback=bool(summary.rollback), touched_files=len(self._journal.touched_files),
        )
        return summary

    def _compose_message(self, log: TurnLog, initial: str, step: int) -> str:
        if step == 1:
            return initial
        last_user = next((t for t in reversed(log.turns) if t.speaker.value == "user"), None)
        body = last_user.text if last_user else ""
        if log.time_for_pin(self._config.context_pin_interval):
            return f"{build_task_pin()}\n\n{body}"
        return body

    def _error_summary(self, step: int, log: TurnLog, started_at: float, detail: str) -> RunSummary:
        return RunSummary(
            final_response="",
            turns_taken=step,
            actions_executed=log.actions_taken,
            elapsed_seconds=time.monotonic() - started_at,
            outcome="error",
            error_detail=detail,
            context_stats=self._context.stats.as_dict(),
        )
