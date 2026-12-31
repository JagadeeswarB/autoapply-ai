"""The one command that sets everything up and opens the website: python start.py

The first run makes a private Python environment in .venv, installs the packages and creates the database.
Later runs only start the website. To stop it: python start.py --stop
Add --demo to open a second website with made-up data, on another port.
"""
import hashlib
import os
import re
import subprocess
import sys
import time
import urllib.request
from importlib import metadata
from pathlib import Path

HERE = Path(__file__).resolve().parent
NEEDS = HERE / "requirements.txt"
WINDOWS = os.name == "nt"
DEMO = "--demo" in sys.argv
if DEMO:
    os.environ.update(AUTOAPPLY_HOME=str(HERE / "data" / "demo"), AUTOAPPLY_PORT="8502")
PORT = os.getenv("AUTOAPPLY_PORT", "8501")


def own_python(windowless=False):
    if WINDOWS:
        return HERE / ".venv" / "Scripts" / ("pythonw.exe" if windowless else "python.exe")
    return HERE / ".venv" / "bin" / "python"


def has_packages():
    """Whether the Python running this file already has every package, in a version that fits."""
    for line in NEEDS.read_text(encoding="utf-8").splitlines():
        match = re.match(r"([\w-]+)>=([\d.]+),<([\d.]+)", line)
        if not match:
            continue
        name, low, high = match.groups()
        try:
            have = [int(part) for part in re.findall(r"\d+", metadata.version(name))]
        except metadata.PackageNotFoundError:
            return False
        if not [int(p) for p in low.split(".")] <= have < [int(p) for p in high.split(".")]:
            return False
    return True


def prepare():
    """Return the Python to run the website with, after installing what is missing."""
    if has_packages():
        return Path(sys.executable)
    python = own_python()
    if not python.exists():
        print("Creating a private Python environment in .venv ...", flush=True)
        subprocess.run([sys.executable, "-m", "venv", str(HERE / ".venv")], check=True)
    mark = HERE / ".venv" / "installed.txt"
    wanted = hashlib.sha256(NEEDS.read_bytes()).hexdigest()
    if not mark.exists() or mark.read_text() != wanted:
        print("Installing the packages. This takes a few minutes the first time ...", flush=True)
        subprocess.run([str(python), "-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", str(NEEDS)],
                       check=True)
        mark.write_text(wanted)
    return python


def is_up():
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/_stcore/health", timeout=3) as answer:
            return answer.status == 200
    except OSError:
        return False


def main():
    if sys.version_info < (3, 10):
        sys.exit("AutoApply AI needs Python 3.10 or newer. Get it from https://www.python.org/downloads/")
    os.chdir(HERE)
    try:
        python = prepare()
    except subprocess.CalledProcessError:
        sys.exit("The setup did not finish. Check the internet connection and the message above, then run this again.")
    if "--stop" in sys.argv:
        sys.exit(subprocess.run([str(python), "launcher.py", "--stop"]).returncode)
    if "--install-only" in sys.argv:
        print("Everything is installed.")
        return
    if DEMO:
        subprocess.run([str(python), "-m", "services.demo"], check=True)
    quiet = [flag for flag in ("--no-browser",) if flag in sys.argv]
    # Started on its own, so the website keeps running after this window is closed.
    apart = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else \
        {"start_new_session": True}
    subprocess.Popen([str(python), "launcher.py", *quiet], cwd=HERE, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, **apart)
    print("Starting the website ...", flush=True)
    for _ in range(90):
        if is_up():
            print(f"AutoApply AI is running at http://localhost:{PORT}\nTo stop it: python start.py --stop{' --demo' if DEMO else ''}")
            return
        time.sleep(1)
    sys.exit(f"The website did not start. Look in data/{'demo/data/' if DEMO else ''}logs for the reason.")


if __name__ == "__main__":
    main()
