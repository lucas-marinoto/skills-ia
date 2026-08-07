#!/usr/bin/env python3
"""
main.py — Jarvis Agent entry point.

Usage examples:
  python main.py "fix the failing tests in tests/test_auth.py"
  python main.py --workspace ~/projects/myapp "add type hints to src/utils.py"
  python main.py --max-turns 100 "refactor the payment module"
  python main.py --fresh "start a new conversation"
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import click
from rich.console import Console

from jarvis.config import load_config
from jarvis.core.engine import Engine, EngineHooks
from jarvis.core.session_store import SessionStore
from jarvis.display.console import Display
from jarvis.providers import ProviderError          # common error type for all providers
from jarvis.providers.stackspot import StackSpotClient
from jarvis.skills import SkillError, SkillRegistry
from jarvis.toolbox.catalog import ActionCatalog

console = Console(highlight=False)


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.argument("task", required=False)
@click.option(
    "--workspace", "-w",
    default=".",
    show_default=True,
    type=click.Path(exists=True, file_okay=False, resolve_path=True),
    help="Project directory to work in.",
)
@click.option(
    "--max-turns", "-t",
    default=None,
    type=int,
    help="Override the step limit (default from .env: 50).",
)
@click.option(
    "--fresh", "-n",
    is_flag=True,
    default=False,
    help="Start a new StackSpot conversation instead of resuming the last one.",
)
@click.option(
    "--rollback-on-failure",
    is_flag=True,
    default=False,
    help="Restore only files changed by Jarvis if the run errors or hits its step limit.",
)
@click.option(
    "--skill", "selected_skills",
    multiple=True,
    help="Explicitly request one or more Agent Skills before working (repeatable).",
)
@click.option(
    "--list-skills",
    is_flag=True,
    default=False,
    help="List skills available to this workspace and exit (no StackSpot credentials required).",
)
@click.option(
    "--show-skill",
    metavar="NAME",
    default=None,
    help="Show a skill and its active profile, then exit.",
)
@click.option(
    "--init-skill",
    metavar="NAME",
    default=None,
    help="Create a portable .claude/skills/NAME scaffold in the workspace and exit.",
)
@click.option(
    "--install-skill",
    metavar="NAME",
    default=None,
    help="Copy an existing built-in/user skill to .claude/skills/NAME for Claude/Copilot/Jarvis reuse.",
)
@click.option(
    "--init-skill-profile",
    metavar="NAME",
    default=None,
    help="Copy a skill's profile.example.json to .jarvis/profiles/NAME.json and exit.",
)
@click.option(
    "--profile-preset",
    metavar="PRESET",
    default=None,
    help="Optional preset used with --init-skill-profile (for example full-autoscaling).",
)
@click.option(
    "--non-interactive",
    is_flag=True,
    default=False,
    help="Never prompt for approvals or model-requested input; pause/deny instead.",
)
@click.option(
    "--context-mode",
    type=click.Choice(["lean", "balanced", "full"], case_sensitive=False),
    default=None,
    help="Model-context budget: lean, balanced (default), or full/debug.",
)
@click.option(
    "--verbose", "-v",
    is_flag=True,
    default=False,
    help="Write debug logs to stderr.",
)
def main(
    task: str | None,
    workspace: str,
    max_turns: int | None,
    fresh: bool,
    rollback_on_failure: bool,
    selected_skills: tuple[str, ...],
    list_skills: bool,
    show_skill: str | None,
    init_skill: str | None,
    install_skill: str | None,
    init_skill_profile: str | None,
    profile_preset: str | None,
    non_interactive: bool,
    context_mode: str | None,
    verbose: bool,
) -> None:
    """
    ⚡ Jarvis — autonomous AI coding agent powered by StackSpot AI.

    TASK is a natural-language description of what to accomplish.
    Omit it to enter interactive prompt mode.

    \b
    Examples:
      jarvis "fix the failing tests in tests/test_auth.py"
      jarvis -w ~/projects/app "add docstrings to every public function"
      jarvis --max-turns 100 "migrate models to SQLAlchemy 2"
      jarvis --skill terraform-ecs-service "create my ECS Terraform stack"
      jarvis --install-skill terraform-ecs-service
      jarvis --list-skills
    """
    _configure_logging(verbose)

    workspace_dir = str(Path(workspace).resolve())
    skills = SkillRegistry(workspace_dir)
    if profile_preset and not init_skill_profile:
        console.print("[bold red]Skill error:[/bold red] --profile-preset requires --init-skill-profile")
        sys.exit(1)

    if list_skills or show_skill or init_skill or install_skill or init_skill_profile:
        try:
            if list_skills:
                console.print("\n[bold]Available Agent Skills[/bold]")
                for skill in skills.all():
                    mode = "explicit-only" if skill.source.startswith("workspace:") else "auto-eligible"
                    console.print(
                        f"  [cyan]/{skill.name}[/cyan]  {skill.description} "
                        f"[dim]({skill.source}; {mode})[/dim]"
                    )
                if not skills.all():
                    console.print("  [dim]No skills discovered.[/dim]")
            elif show_skill:
                result = skills.load_for_model(show_skill)
                if not result.success:
                    raise SkillError(result.output)
                console.print(result.output)
                presets = skills.profile_presets(show_skill)
                if presets:
                    console.print("\n[bold]Profile presets[/bold]")
                    for preset in presets:
                        console.print(f"  [cyan]{preset}[/cyan]")
            elif init_skill:
                target = skills.scaffold(init_skill)
                console.print(f"[green]Created skill:[/green] {target}")
            elif install_skill:
                target = skills.install_to_workspace(install_skill)
                console.print(
                    f"[green]Installed portable skill:[/green] {target}\n"
                    "[dim]Claude Code, compatible Copilot surfaces and Jarvis can now discover the same SKILL.md.[/dim]"
                )
            elif init_skill_profile:
                target = skills.create_profile_from_example(init_skill_profile, preset=profile_preset)
                suffix = f" from preset '{profile_preset}'" if profile_preset else ""
                console.print(f"[green]Created skill profile{suffix}:[/green] {target}")
        except (SkillError, OSError, ValueError) as exc:
            console.print(f"[bold red]Skill error:[/bold red] {exc}")
            sys.exit(1)
        return

    # Load and validate settings only for an actual agent run.
    try:
        config = load_config()
    except ValueError as exc:
        console.print(f"\n[bold red]Configuration error:[/bold red] {exc}\n")
        sys.exit(1)

    if max_turns is not None:
        config.max_turns = max_turns
    if rollback_on_failure:
        config.rollback_on_failure = True
    if context_mode is not None:
        config.context_mode = context_mode.lower()

    # Prompt interactively if no task was passed on the command line
    if not task:
        console.print("\n[bold magenta]⚡ JARVIS AGENT[/bold magenta]")
        task = click.prompt("  What should I work on?", prompt_suffix="\n  › ")
        if not task.strip():
            console.print("[yellow]Nothing to do — exiting.[/yellow]")
            sys.exit(0)

    # Explicit skill selection uses the same /skill-name syntax understood by
    # the prompt, while keeping the user's original task intact.
    if selected_skills:
        unknown = [name for name in selected_skills if name not in {s.name for s in skills.all()}]
        if unknown:
            console.print(f"[bold red]Unknown skill(s):[/bold red] {', '.join(unknown)}")
            sys.exit(1)
        selected = " ".join(f"/{name}" for name in selected_skills)
        task = f"Use these Agent Skills before the specialized workflow: {selected}\n\n{task}"

    # Set up components
    llm = StackSpotClient(config)
    session_store = SessionStore(workspace_dir)
    if fresh:
        session_store.clear()
        llm.reset()
    else:
        previous_conversation = session_store.load_conversation_id()
        if previous_conversation:
            llm.resume(previous_conversation)

    catalog = ActionCatalog(config, workspace=workspace_dir)
    display = Display(console)

    hooks = EngineHooks(
        on_step_start=display.on_step_start,
        on_step_end=display.on_step_end,
        on_action_start=display.on_action_start,
        on_action_end=display.on_action_end,
        on_approval_required=(lambda _a, _r: False) if non_interactive else display.confirm_action,
        on_input_required=(lambda _q, _c: None) if non_interactive else display.ask_user,
        on_limit_reached=display.show_limit_warning,
    )

    engine = Engine(config, llm, catalog, hooks)

    # Run
    display.show_header(task)

    try:
        result = engine.run(task)
    except ProviderError as exc:
        display.show_error(str(exc))
        sys.exit(1)
    except KeyboardInterrupt:
        console.print("\n\n[yellow]  Interrupted.[/yellow]\n")
        sys.exit(130)

    session_store.save_conversation_id(llm.conversation_id)

    if result.rollback:
        rb = result.rollback
        console.print(
            f"[yellow]Rollback:[/yellow] restored={len(rb.restored)} "
            f"removed={len(rb.removed)} skipped={len(rb.skipped)}"
        )
        for item in rb.skipped:
            console.print(f"  [yellow]Skipped:[/yellow] {item}")

    stats = {
        "turns_taken": result.turns_taken,
        "actions_executed": result.actions_executed,
        "conversation_id": llm.conversation_id,
        "tokens": llm.total_usage,
        "context": result.context_stats or {},
    }

    if result.outcome == "error":
        display.show_error(result.error_detail or "Unknown error")
        sys.exit(1)
    elif result.outcome == "input_required":
        display.show_error(
            "The run paused because user input was required but no interactive answer was available. "
            + result.final_response
        )
        sys.exit(2)
    elif result.outcome == "limit_reached":
        display.show_limit_warning(config.max_turns)
    else:
        display.show_result(result.final_response, stats)


def _configure_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stderr,
    )
    for noisy in ("urllib3", "requests", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


if __name__ == "__main__":
    main()
