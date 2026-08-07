"""
display/console.py — Terminal output for Jarvis.

Renders the session as a live, color-coded stream so the user always
knows what step the agent is on.

Color scheme
────────────
  Magenta  ──  brand header, section titles
  Cyan     ──  action names (what Jarvis is doing right now)
  Green    ──  successful outcomes
  Red      ──  errors and failures
  Yellow   ──  warnings (step limit, etc.)
  Dim      ──  timing, secondary info, reasoning prose
  White    ──  final answer

Icons per action
────────────────
  📄  read_file      ✏️   write_file     🔧  edit_file
  📁  list_dir       ℹ️   file_info      ⚙️   run_command
  🔍  search_files   🔎  find_files      🛠️  (default)
"""

from __future__ import annotations

import time
from typing import Optional

from rich.console import Console
from rich.prompt import Confirm, Prompt
from rich.markdown import Markdown
from rich.panel import Panel
from rich.rule import Rule
from rich.spinner import Spinner
from rich.live import Live
from rich.text import Text

from jarvis.toolbox.parser import Action
from jarvis.toolbox.result import ActionResult

# Maximum chars shown inline in the action result preview.
PREVIEW_LIMIT = 120

# Icons indexed by action name.
ACTION_ICONS: dict[str, str] = {
    "read_file":    "📄",
    "write_file":   "✏️ ",
    "edit_file":    "🔧",
    "list_dir":     "📁",
    "file_info":    "ℹ️ ",
    "run_command":  "⚙️ ",
    "search_files": "🔍",
    "find_files":   "🔎",
    "terraform_check": "🧪",
    "terraform_format": "🧹",
}
DEFAULT_ICON = "🛠️ "


class Display:
    """Stateful terminal display for a single Jarvis session."""

    def __init__(self, console: Optional[Console] = None) -> None:
        self._con = console or Console(highlight=False)
        self._live: Optional[Live] = None
        self._step_started: float = 0.0
        self._session_started: float = time.monotonic()

    # ── Session header / footer ───────────────────────────────────────────────

    def show_header(self, task: str) -> None:
        """Print the opening banner with the task description."""
        self._con.print()
        self._con.print(
            Panel(
                Text.assemble(
                    Text("⚡ JARVIS AGENT\n", style="bold magenta"),
                    Text("Task: ", style="bold white"),
                    Text(task, style="white"),
                ),
                border_style="magenta",
                padding=(0, 2),
            )
        )
        self._con.print()

    def show_result(self, response: str, stats: dict) -> None:
        """Print the final completion panel."""
        self._con.print()
        self._con.print(Rule(style="green"))

        try:
            body: object = Markdown(response)
        except Exception:  # noqa: BLE001
            body = Text(response, style="white")

        self._con.print(
            Panel(
                body,
                title=Text("✅  Done", style="bold green"),
                border_style="green",
                padding=(1, 2),
            )
        )
        self._print_footer(stats)

    def show_limit_warning(self, limit: int) -> None:
        self._con.print()
        self._con.print(
            Panel(
                Text(
                    f"⚠  Reached the {limit}-step limit.\n"
                    "The StackSpot conversation is preserved — you can continue.",
                    style="bold yellow",
                ),
                border_style="yellow",
                padding=(0, 2),
            )
        )

    def show_error(self, message: str) -> None:
        self._con.print()
        self._con.print(
            Panel(
                Text(f"✗  {message}", style="bold red"),
                title=Text("Error", style="bold red"),
                border_style="red",
                padding=(0, 2),
            )
        )

    # ── Step events ───────────────────────────────────────────────────────────

    def on_step_start(self) -> None:
        """Show an animated spinner while waiting for the model."""
        self._step_started = time.monotonic()
        spinner = Spinner("dots", text=Text(" Thinking…", style="dim white"), style="cyan")
        self._live = Live(spinner, console=self._con, refresh_per_second=10, transient=True)
        self._live.start()

    def on_step_end(self) -> None:
        """Stop the spinner and print how long the model took."""
        duration = time.monotonic() - self._step_started
        if self._live:
            self._live.stop()
            self._live = None
        self._con.print(Text(f"  ● {duration:.1f}s", style="dim"))

    # ── Action events ─────────────────────────────────────────────────────────

    def on_action_start(self, action: Action) -> None:
        """Print the action name and its key parameters."""
        icon = ACTION_ICONS.get(action.name, DEFAULT_ICON)
        params_preview = _format_params(action)
        self._con.print()
        self._con.print(
            Text.assemble(
                Text(f"  {icon} ", style=""),
                Text(action.name, style="bold cyan"),
                Text("  ", style=""),
                Text(params_preview, style="dim white"),
            )
        )

    def on_action_end(self, action: Action, result: ActionResult, elapsed: float) -> None:
        """Print a one-line summary from structured action status."""
        is_error = not result.success
        icon = "✗" if is_error else "✓"
        style = "red" if is_error else "green"
        output = result.display_text()

        first_line = output.split("\n")[0].strip()
        preview = first_line[:PREVIEW_LIMIT] + ("…" if len(first_line) > PREVIEW_LIMIT else "")

        self._con.print(
            Text.assemble(
                Text("     └─ "),
                Text(f"{icon} ", style=style),
                Text(preview, style="dim white"),
                Text(f"  ({elapsed:.2f}s)", style="dim"),
            )
        )

        if is_error:
            detail = output[:300] + ("…" if len(output) > 300 else "")
            self._con.print(Panel(Text(detail, style="red"), border_style="red", padding=(0, 2)))

    def ask_user(self, question: str, choices: list[str]) -> str | None:
        """Ask a focused model-requested question and return the human answer."""
        self._con.print()
        body = [Text(question, style="bold white")]
        if choices:
            body.append(Text("\n\nChoices:", style="dim"))
            for idx, choice in enumerate(choices, 1):
                body.append(Text(f"\n  {idx}. {choice}", style="cyan"))
        self._con.print(Panel(Text.assemble(*body), title="❓ Input needed", border_style="cyan", padding=(0, 2)))

        if choices:
            while True:
                raw = Prompt.ask("  Answer (number or text)", console=self._con).strip()
                if not raw:
                    continue
                if raw.isdigit() and 1 <= int(raw) <= len(choices):
                    return choices[int(raw) - 1]
                return raw
        answer = Prompt.ask("  Answer", console=self._con).strip()
        return answer or None

    def confirm_action(self, action: Action, reason: str) -> bool:
        """Ask the user before executing a state-changing command."""
        command = str(action.params.get("command") or action.params.get("cmd") or "")
        self._con.print()
        self._con.print(Panel(
            Text.assemble(
                Text("⚠ Approval required\n", style="bold yellow"),
                Text(reason + "\n", style="yellow"),
                Text(command, style="bold white"),
            ),
            border_style="yellow",
            padding=(0, 2),
        ))
        return Confirm.ask("  Allow this command?", default=False, console=self._con)

    # ── Footer ────────────────────────────────────────────────────────────────

    def _print_footer(self, stats: dict) -> None:
        elapsed = time.monotonic() - self._session_started
        parts = [
            f"Steps: {stats.get('turns_taken', '?')}",
            f"Actions: {stats.get('actions_executed', '?')}",
            f"Time: {elapsed:.1f}s",
        ]
        if tokens := stats.get("tokens"):
            if isinstance(tokens, dict):
                total = sum(int(tokens.get(k, 0) or 0) for k in ("user", "enrichment", "output"))
                if total:
                    parts.append(f"Tokens: {total:,}")
        if context := stats.get("context"):
            if isinstance(context, dict):
                saved = int(context.get("chars_saved", 0) or 0)
                compacted = int(context.get("compacted_results", 0) or 0)
                if saved:
                    parts.append(f"Context saved: ~{saved:,} chars")
                if compacted:
                    parts.append(f"Compacted: {compacted}")
        if cid := stats.get("conversation_id"):
            parts.append(f"Conv: {str(cid)[:8]}…")

        self._con.print()
        self._con.print(Text("  " + " · ".join(parts), style="dim"))
        self._con.print()


# ── Helpers ───────────────────────────────────────────────────────────────────

def _format_params(action: Action) -> str:
    """Build a compact preview of the action's most informative parameters."""
    priority = ["path", "command", "cmd", "pattern", "query"]
    parts: list[str] = []

    for key in priority:
        if key in action.params:
            val = str(action.params[key])
            if len(val) > 60:
                val = val[:57] + "…"
            parts.append(f"{key}={val!r}")

    for key, val in action.params.items():
        if key not in priority and key != "content":
            val_s = str(val)
            if len(val_s) > 40:
                val_s = val_s[:37] + "…"
            parts.append(f"{key}={val_s!r}")

    return "  ".join(parts[:3])
