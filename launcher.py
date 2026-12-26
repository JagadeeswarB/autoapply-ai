"""Starts the website and its worker, restarts either one if it stops, and opens the browser."""
import logging
import os
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

from services import db, paths, setup

HERE = Path(__file__).resolve().parent
PORT = os.getenv("AUTOAPPLY_PORT", "8501")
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
                            stderr=output, stdin=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def pid_file():
    return paths.JOBS_DIR.parent / "launcher.pid"


def stop():
    """Ask the running launcher to stop the website and worker. It checks for this file every two seconds."""
    if not pid_file().exists():
        return "The website was not started by the launcher, or it is already stopped."
    (paths.JOBS_DIR.parent / "stop").touch()
    for _ in range(20):
        time.sleep(1)
        if not pid_file().exists():
            return "The website is stopped."
    return "The website did not answer. Restart the computer to stop it."


def main():
    if "--stop" in sys.argv:
        print(stop())
        return
    show = "--no-browser" not in sys.argv
    if is_up():
        if show:
            webbrowser.open(ADDRESS)
        return
    logs = paths.JOBS_DIR.parent / "logs"
    logs.mkdir(exist_ok=True)
    logging.basicConfig(filename=logs / "launcher.log", level=logging.INFO, format="%(asctime)s %(message)s")
    request = paths.JOBS_DIR.parent / "stop"
    request.unlink(missing_ok=True)
    pid_file().write_text(str(os.getpid()))
    # Create or upgrade the database here, before the website and the worker both open it.
    setup.adopt_earlier_version()
    db.close()
    running, not_before, waits = {}, {"app.py": 0, "worker.py": 0}, {"app.py": 5, "worker.py": 5}
    try:
        while not request.exists():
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
        request.unlink(missing_ok=True)
        pid_file().unlink(missing_ok=True)
        for process in running.values():
            if process and process.poll() is None:
                process.terminate()


if __name__ == "__main__":
    main()
