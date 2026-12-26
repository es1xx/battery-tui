"""Command-line entry point."""

import argparse
import curses
import json
import locale
from pathlib import Path
import sys
from . import __version__, backend
from .hardware import demo, snapshot
from .ui import dashboard, preview


def parser():
    result = argparse.ArgumentParser(description="Quiet power profiles for Linux laptops.")
    result.add_argument("--version", action="version", version=__version__)
    result.add_argument("--demo", action="store_true", help="Sample dashboard; never changes system settings")
    group = result.add_mutually_exclusive_group()
    for flag, description in (
        ("status", "Show current readings"),
        ("json", "Print JSON telemetry"),
        ("preview", "Print a text preview"),
        ("doctor", "Check backend support"),
        ("install", "Configure automatic TLP profiles (sudo)"),
        ("rollback", "Restore previous TLP configuration (sudo)"),
        ("enable-no-password", "Allow exact profile commands without a password (sudo once)"),
        ("disable-no-password", "Restore previous profile permissions (sudo)"),
        ("balanced", "Apply Balanced"),
        ("eco", "Apply Eco"),
        ("game", "Apply Game / Performance (CPU Turbo + dGPU max)"),
        ("auto", "Select the profile matching the power source"),
    ):
        if flag == "game":
            group.add_argument("--game", "--performance", dest="game", action="store_true", help=description)
        else:
            group.add_argument("--" + flag, action="store_true", help=description)
    return result


def execute(args, argument_parser):
    mutating = (
        args.install
        or args.rollback
        or args.enable_no_password
        or args.disable_no_password
        or args.balanced
        or args.eco
        or args.game
        or args.auto
    )
    if args.demo and mutating:
        argument_parser.error("--demo cannot be combined with system changes")
    if args.doctor:
        return backend.doctor()
    for flag, action in (
        ("install", "install"),
        ("rollback", "rollback"),
        ("enable_no_password", "permissions"),
        ("disable_no_password", "revoke"),
    ):
        if getattr(args, flag):
            return backend.privileged(
                ["/usr/bin/python3", "-I", str(Path(__file__).with_name("setup.py")), action]
            )
    if args.json or args.status or args.preview:
        state = demo() if args.demo else snapshot()
        print(json.dumps(state, indent=2) if args.json else preview(state))
        return 0
    action = (
        "balanced"
        if args.balanced
        else "power-saver"
        if args.eco
        else "performance"
        if args.game
        else "auto"
        if args.auto
        else None
    )
    if action is None:
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            argument_parser.error("Open an interactive terminal, or use --status.")
        locale.setlocale(locale.LC_ALL, "")
        action = curses.wrapper(dashboard, args.demo)
    return backend.apply(action) if action is not None else 0


def main():
    try:
        argument_parser = parser()
        return execute(argument_parser.parse_args(), argument_parser)
    except KeyboardInterrupt:
        return 130
    except (OSError, curses.error) as error:
        print(f"battery: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
