"""Main entry point for mdreader."""

import argparse
import os
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__

NO_DETACH_ENV = "MDREADER_NO_DETACH"


def _build_parser() -> argparse.ArgumentParser:
    """Build the command line argument parser."""
    parser = argparse.ArgumentParser(
        prog="mdreader",
        description="Lightweight Markdown viewer with LaTeX support"
    )
    parser.add_argument(
        "file",
        nargs="?",
        help="Markdown file to open"
    )
    parser.add_argument(
        "--no-detach",
        action="store_true",
        help="Run in the foreground instead of detaching from the terminal (debugging)"
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"mdreader {__version__}"
    )
    return parser


def _spawn_detached(child_argv: List[str]) -> int:
    """Start child_argv in a new session, fully detached from this terminal.

    The child ignores SIGHUP (terminal close) and SIGINT (Ctrl+C) because it
    no longer shares the terminal's process group or session. All of its
    standard streams are disconnected from the terminal.
    """
    env = os.environ.copy()
    env[NO_DETACH_ENV] = "1"

    popen_kwargs: dict = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
        # Start from the home directory: a directory named "mdreader" in the
        # launching cwd would otherwise shadow the installed package.
        "cwd": str(Path.home()),
        "env": env,
    }
    if os.name == "posix":
        popen_kwargs["start_new_session"] = True
    else:  # pragma: no cover - Windows fallback
        popen_kwargs["creationflags"] = (
            subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
        )

    try:
        subprocess.Popen(child_argv, **popen_kwargs)
    except OSError as exc:
        print(f"mdreader: failed to launch GUI: {exc}", file=sys.stderr)
        return 1
    return 0


def _run_gui(file_arg: Optional[str]) -> int:
    """Run the Qt application in the current process (blocking)."""
    import faulthandler
    import signal

    faulthandler.enable()

    if os.environ.get(NO_DETACH_ENV):
        # Spawned detached: terminal signals must never reach this process.
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        signal.signal(signal.SIGINT, signal.SIG_IGN)

    from PySide6.QtWidgets import QApplication

    from .viewer import MarkdownViewer

    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("mdreader")

    viewer = MarkdownViewer()

    if file_arg:
        path = Path(file_arg).expanduser().resolve()
        if not path.exists():
            print(f"mdreader: file not found: {file_arg}", file=sys.stderr)
            return 1
        viewer.load_file(path)

    viewer.show()
    viewer.raise_()
    viewer.activateWindow()
    return app.exec()


def main() -> int:
    """Main entry point.

    By default launches the GUI as a detached background process and returns
    immediately, so the terminal is free (and can be closed) afterwards.
    """
    parser = _build_parser()
    ns, extra_args = parser.parse_known_args()

    if ns.no_detach or os.environ.get(NO_DETACH_ENV):
        return _run_gui(ns.file)

    child_argv = [sys.executable, "-m", "mdreader", *extra_args]
    if ns.file:
        child_argv.append(str(Path(ns.file).expanduser().resolve()))

    return _spawn_detached(child_argv)


if __name__ == "__main__":
    sys.exit(main())