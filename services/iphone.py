"""Give the website a private address for the user's own iPhone, through Tailscale Serve.

Only devices signed in to the same Tailscale account can open it. Nothing is put on the public internet.
"""
import json
import shutil
import subprocess
from pathlib import Path

from services import auth, db

PLACES = [Path(r"C:\Program Files\Tailscale\tailscale.exe")]


def main():
    program = shutil.which("tailscale") or next((str(path) for path in PLACES if path.exists()), None)
    if not program:
        return "Tailscale is not installed yet. Install it from https://tailscale.com/download and sign in, then run this again."
    if not auth.has_password():
        return "Open the website on this computer first and choose your password, then run this again."
    status = subprocess.run([program, "status", "--json"], capture_output=True, text=True, encoding="utf-8", timeout=30)
    try:
        name = json.loads(status.stdout)["Self"]["DNSName"].rstrip(".")
    except (ValueError, KeyError, TypeError):
        name = ""
    if not name.endswith(".ts.net"):
        return "Tailscale is not signed in. Open Tailscale, sign in, then run this again."
    # Output stays visible, because Tailscale may print a link where HTTPS must be allowed once.
    if subprocess.run([program, "serve", "--bg", "8501"], timeout=300).returncode:
        return "Tailscale could not share the website. Follow the message above, then run this again."
    db.set_setting("private_address", f"https://{name}")
    return f"Ready. Restart the website, then open https://{name} in Safari on your iPhone."


if __name__ == "__main__":
    print(main())
