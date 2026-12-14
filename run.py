from __future__ import annotations

import functools
import http.server
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _venv_python() -> str:
    win_py = ROOT / ".venv" / "Scripts" / "python.exe"
    nix_py = ROOT / ".venv" / "bin" / "python"
    if win_py.exists():
        return str(win_py)
    if nix_py.exists():
        return str(nix_py)
    return sys.executable


def _start_dashboard(port: int = 8000) -> None:
    handler = functools.partial(
        http.server.SimpleHTTPRequestHandler,
        directory=str(ROOT / "dashboard"),
    )
    server = http.server.ThreadingHTTPServer(("0.0.0.0", port), handler)
    server.serve_forever()


def main() -> None:
    py = _venv_python()
    npm_cmd = "npm.cmd" if os.name == "nt" else "npm"

    procs: list[subprocess.Popen] = []

    print("Starting Unified Hub on http://localhost:8000 ...")
    dash_thread = threading.Thread(target=_start_dashboard, args=(8000,), daemon=True)
    dash_thread.start()

    print("Starting Task 1 (Knowledge Brain) on http://localhost:8001 ...")
    procs.append(
        subprocess.Popen(
            [py, "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"],
            cwd=str(ROOT / "task-1-knowledge-brain"),
        )
    )

    print("Starting Task 2 (Inbox Agent - TypeScript) on http://localhost:8002 ...")
    procs.append(
        subprocess.Popen(
            [npm_cmd, "run", "start"],
            cwd=str(ROOT / "task-2-inbox-agent"),
        )
    )

    print("Starting Task 3 (Meeting to SOW) on http://localhost:8003 ...")
    procs.append(
        subprocess.Popen(
            [py, "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8003"],
            cwd=str(ROOT / "task-3-meeting-to-sow"),
        )
    )

    print("\nAll services running! Open http://localhost:8000 in your browser. Press Ctrl+C to stop.\n")

    def shutdown(_sig=None, _frame=None):
        print("\nShutting down services...")
        for p in procs:
            try:
                p.terminate()
            except Exception:
                pass
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, shutdown)

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        shutdown()


if __name__ == "__main__":
    main()
