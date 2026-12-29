"""Speech to text on this computer, for the mock interview. The user sets it up with a button, because it is a large download.

The packages go to data/voice and not into the Python environment, so deleting that folder removes everything.
"""
import json
import os
import shutil
import subprocess
import sys

from services import db, paths

PACKAGE = "faster-whisper==1.2.1"
# Whisper models by OpenAI (MIT), converted by Systran. A fixed version, so that the files cannot change later.
MODELS = {"small.en": ("Better with accents and noise", "480 MB", "d1d751a5f8271d482d14ca55d9e2deeebbae577f"),
          "base.en": ("Smaller and faster", "145 MB", "3d3d5dee26484f91867d81cb899cfcf72b96be6c")}
FILES = ["config.json", "model.bin", "tokenizer.json", "vocabulary.txt"]
LONGEST = 5 * 60  # seconds
FOLDER = paths.ROOT / "data" / "voice"
QUIET = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}


def _model_folder(name):
    return FOLDER / name


def model():
    """The model that is ready to use, or ""."""
    chosen = db.get_setting("voice_model")
    ready = [name for name in MODELS if (_model_folder(name) / "done").is_file()] if (FOLDER / "packages" / "done").is_file() else []
    return chosen if chosen in ready else ready[0] if ready else ""


def set_up(name, progress=lambda text: None):
    """Download the speech packages and one model."""
    if name not in MODELS:
        raise ValueError("Choose one of the listed speech models.")
    packages, folder = FOLDER / "packages", _model_folder(name)
    if not (packages / "done").is_file():
        progress("Downloading the speech packages")
        shutil.rmtree(packages, ignore_errors=True)
        packages.mkdir(parents=True)
        _run([sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--only-binary", ":all:", "--target", str(packages), PACKAGE])
        (packages / "done").touch()
    if not (folder / "done").is_file():
        progress(f"Downloading the speech model ({MODELS[name][1]})")
        # The files are public, so no Hugging Face token of the user is sent.
        code = ("import sys; sys.path.insert(0, sys.argv[1]); from huggingface_hub import snapshot_download; "
                "snapshot_download(sys.argv[2], revision=sys.argv[3], local_dir=sys.argv[4], allow_patterns=sys.argv[5:], token=False)")
        _run([sys.executable, "-c", code, str(packages), f"Systran/faster-whisper-{name}", MODELS[name][2], str(folder), *FILES])
        if not all((folder / file).is_file() for file in FILES):
            raise RuntimeError("The speech model did not arrive completely. Try again.")
        shutil.rmtree(folder / ".cache", ignore_errors=True)
        (folder / "done").touch()
    db.set_setting("voice_model", name)
    return "Speaking your answers is ready"


def _run(command):
    env = {key: value for key, value in os.environ.items() if key not in ("HF_TOKEN", "HUGGING_FACE_HUB_TOKEN")} | {"HF_HUB_DISABLE_TELEMETRY": "1"}
    done = subprocess.run(command, capture_output=True, text=True, timeout=3600, env=env, **QUIET)
    if done.returncode:
        raise RuntimeError("The download did not finish. Check the internet connection and the free disk space, then try again.")


def remove():
    shutil.rmtree(FOLDER, ignore_errors=True)


def hear(sound, words=()):
    """Turn a recording into text. Returns (text, seconds). words are names that may come up, such as skills."""
    name = model()
    if not name:
        raise ValueError("Set up speaking first, or type your answer.")
    # The hint keeps "um" in the text, because the feedback counts such words, and helps with the names of tools.
    hint = ("Um, uh, so I used " + ", ".join(list(words)[:45]) + ".").encode("utf-8")
    try:
        done = subprocess.run([sys.executable, str(paths.CODE / "services" / "hear.py"), str(FOLDER / "packages"), str(_model_folder(name))],
                              input=f"{len(hint)}\n".encode() + hint + sound, capture_output=True, timeout=300, **QUIET)
        found = json.loads(done.stdout)
    except (subprocess.TimeoutExpired, ValueError):
        raise RuntimeError("This recording could not be turned into text. Record it again, or type your answer.") from None
    if not found["text"].strip():
        raise ValueError("No speech was heard. Check your microphone and record it again.")
    if found["seconds"] > LONGEST + 5:
        raise ValueError("This recording is longer than 5 minutes. Interview answers are usually under two.")
    return found["text"].strip(), found["seconds"]
