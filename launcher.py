"""Starts the website and its worker, restarts either one if it stops, and opens the browser."""
import logging
import os
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

from services import paths

HERE = Path(__file__).resolve().parent
PORT = os.getenv("STREAMLIT_SERVER_PORT", "8501")
ADDRESS = f"http://localhost:{PORT}"
WORKER_ALREADY_RUNNING = 3


def is_up():
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/_stcore/health", timeout=3) as answer:
            return answer.status == 200
    except OSError:
        return False


def start(script, logs):
    output = open(logs / f"{Path(script).stem}.out.log", "ab")
    return subprocess.Popen([sys.executable.replace("pythonw.exe", "python.exe"), script], cwd=HERE, stdout=output,
                            stderr=output, stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)


def main():
    show = "--no-browser" not in sys.argv
    if is_up():
        if show:
            webbrowser.open(ADDRESS)
        return
    logs = paths.JOBS_DIR.parent / "logs"
    logs.mkdir(exist_ok=True)
    logging.basicConfig(filename=logs / "launcher.log", level=logging.INFO, format="%(asctime)s %(message)s")
    running, not_before, waits = {}, {"app.py": 0, "worker.py": 0}, {"app.py": 5, "worker.py": 5}
    try:
        while True:
            for script in ("app.py", "worker.py"):
                process = running.get(script)
                if process and process.poll() is None:
                    continue
                if process:
                    logging.info("%s stopped with code %s", script, process.returncode)
                    # A script that keeps failing is started less and less often.
                    waits[script] = 60 if process.returncode == WORKER_ALREADY_RUNNING else min(waits[script] * 2, 300)
                    not_before[script] = time.time() + waits[script]
                    running[script] = None
                if time.time() >= not_before[script]:
                    logging.info("Starting %s", script)
                    running[script] = start(script, logs)
            if show and is_up():
                webbrowser.open(ADDRESS)
                show = False
            time.sleep(2)
    finally:
        for process in running.values():
            if process and process.poll() is None:
                process.terminate()


if __name__ == "__main__":
    main()
