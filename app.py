"""The AutoApply AI website. Start it with: python start.py

Nothing behind the login is served without a valid session, including files and the live connection.
"""
import html
import json
import os
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import streamlit as st
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.requests import HTTPConnection
from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from starlette.routing import Route

from services import auth, db, extension

LOCAL_NAMES = {"localhost", "127.0.0.1"}
OPEN_PATHS = {"/login", "/setup", "/logout", "/_stcore/health"}
EXTENSION_PATHS = {f"/extension/{action}" for action in extension.ACTIONS}

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>AutoApply AI</title><style>
:root{color-scheme:light dark;--bg:#f4f7f6;--card:#fff;--text:#12211e;--soft:#55686a;--line:#d3dfdc;--main:#0f766e}
@media(prefers-color-scheme:dark){:root{--bg:#0d1514;--card:#15201e;--text:#ecf5f3;--soft:#9db3ae;--line:#2a3b38}}
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg);
color:var(--text);font:16px/1.5 system-ui,"Segoe UI",sans-serif;padding:20px}
main{width:100%;max-width:380px;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:32px}
svg{display:block;width:44px;height:44px;margin-bottom:16px}h1{font-size:24px;margin:0 0 4px}p{color:var(--soft);margin:0 0 20px}label{display:block;font-weight:600;margin:14px 0 6px}
input{width:100%;padding:11px 12px;font:inherit;border:1px solid var(--line);border-radius:8px;background:transparent;
color:inherit}button{width:100%;margin-top:22px;padding:12px;font:inherit;font-weight:600;color:#fff;
background:var(--main);border:0;border-radius:8px;cursor:pointer}input:focus-visible,button:focus-visible{
outline:3px solid #5fd0bd;outline-offset:2px}.error{color:#c62828;font-weight:600}
@media(prefers-color-scheme:dark){.error{color:#ff9a90}}</style></head><body><main>[mark]<h1>AutoApply AI</h1>[body]</main></body></html>"""
LOGIN = """<p>Sign in to your job dashboard.</p>[message]<form method="post" action="/login">
<label for="password">Password</label><input id="password" name="password" type="password"
autocomplete="current-password" required autofocus><button>Sign in</button></form>"""
SETUP = """<p>Welcome. Choose the password for this website. It is stored only on this computer, as a scrambled code.</p>[message]
<form method="post" action="/setup"><label for="password">New password (10 characters or more)</label>
<input id="password" name="password" type="password" autocomplete="new-password" minlength="10" required autofocus>
<label for="again">Repeat the password</label>
<input id="again" name="again" type="password" autocomplete="new-password" minlength="10" required>
<button>Create password</button></form>"""


PAGE = PAGE.replace("[mark]", (Path(__file__).parent / "website" / "mark.svg").read_text(encoding="utf-8"))


def _page(body, error="", status=200):
    message = f'<p class="error" role="alert">{html.escape(error)}</p>' if error else ""
    return HTMLResponse(PAGE.replace("[body]", body.replace("[message]", message)), status_code=status, headers={"Cache-Control": "no-store"})


def _host(connection):
    return (urlsplit(f"//{connection.headers.get('host', '')}").hostname or "").lower()


def _private_name():
    address = (db.get_setting("private_address") or "").strip()
    return (urlsplit(address if "://" in address else f"//{address}").hostname or "").lower()


async def _form(request):
    fields = parse_qs((await request.body())[:10000].decode("utf-8", "replace"), keep_blank_values=True)
    return {name: values[0] for name, values in fields.items()}


def _from_this_site(request):
    origin = request.headers.get("origin")
    return not origin or (urlsplit(origin).hostname or "").lower() == _host(request)


def _signed_in(request):
    response = RedirectResponse("/", status_code=303)
    secure = request.headers.get("x-forwarded-proto") == "https" or request.url.scheme == "https"
    response.set_cookie(auth.COOKIE, auth.new_session(), max_age=auth.SESSION_DAYS * 86400, httponly=True,
                        samesite="lax", secure=secure)
    return response


async def login(request):
    if not auth.has_password():
        return RedirectResponse("/setup", status_code=303)
    if request.method == "GET":
        return _page(LOGIN)
    if not _from_this_site(request):
        return PlainTextResponse("Refused", status_code=403)
    try:
        if auth.check_password((await _form(request)).get("password", "")):
            return _signed_in(request)
    except PermissionError as error:
        return _page(LOGIN, str(error), 429)
    return _page(LOGIN, "That password is not right.", 401)


async def setup(request):
    if auth.has_password():
        return RedirectResponse("/login", status_code=303)
    if _host(request) not in LOCAL_NAMES:
        return PlainTextResponse("Set the password on the computer itself first.", status_code=403)
    if request.method == "GET":
        return _page(SETUP)
    if not _from_this_site(request):
        return PlainTextResponse("Refused", status_code=403)
    form = await _form(request)
    if form.get("password", "") != form.get("again", ""):
        return _page(SETUP, "The two passwords are different.", 400)
    try:
        auth.set_password(form["password"])
    except (KeyError, ValueError) as error:
        return _page(SETUP, str(error), 400)
    return _signed_in(request)


async def logout(request):
    auth.end_session(request.cookies.get(auth.COOKIE))
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie(auth.COOKIE)
    return response


async def extension_request(request):
    """The browser extension's requests. Ordinary web pages are refused, whatever they send."""
    if _host(request) not in LOCAL_NAMES or (request.headers.get("origin") or "chrome-extension://").split("://")[0] not in \
            ("chrome-extension", "moz-extension"):
        return JSONResponse({"error": "Refused"}, status_code=403)
    body = bytearray()
    async for part in request.stream():
        body += part
        if len(body) > 2_000_000:
            return JSONResponse({"error": "This page is too large."}, status_code=413)
    try:
        data = json.loads(body or b"{}")
    except ValueError:
        data = None
    if not isinstance(data, dict):
        return JSONResponse({"error": "Unknown request"}, status_code=400)
    status, answer = await run_in_threadpool(extension.answer, request.path_params["action"],
                                             request.headers.get("x-autoapply-code", ""), data)
    return JSONResponse(answer, status_code=status, headers={"Cache-Control": "no-store"})


class LoginWall:
    """Refuses every request without a valid session, and any address that is not this website's own."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        connection = HTTPConnection(scope)
        # A foreign name that points at this computer is a known trick for reaching local websites.
        if _host(connection) not in LOCAL_NAMES | ({_private_name()} - {""}):
            return await self._refuse(scope, receive, send, PlainTextResponse("Unknown address", status_code=421))
        # The extension's few addresses check its own connection code instead of the login.
        for_extension = scope["type"] == "http" and scope["method"] == "POST" and scope["path"] in EXTENSION_PATHS
        if scope["path"] not in OPEN_PATHS and not for_extension and not auth.valid_session(connection.cookies.get(auth.COOKIE)):
            page = scope["type"] == "http" and scope["method"] == "GET" and "text/html" in connection.headers.get("accept", "")
            answer = RedirectResponse("/login", status_code=303) if page else PlainTextResponse("Sign in first", status_code=401)
            return await self._refuse(scope, receive, send, answer)

        async def send_safely(message):
            if message["type"] == "http.response.start":
                message = {**message, "headers": [*message.get("headers", []), (b"x-frame-options", b"DENY"),
                                                  (b"referrer-policy", b"same-origin")]}
            await send(message)
        await self.app(scope, receive, send_safely)

    @staticmethod
    async def _refuse(scope, receive, send, response):
        if scope["type"] == "websocket":
            await receive()
            await send({"type": "websocket.close", "code": 1008})
        else:
            await response(scope, receive, send)


app = st.App("website/main.py", middleware=[Middleware(LoginWall)], routes=[
    Route("/login", login, methods=["GET", "POST"]), Route("/setup", setup, methods=["GET", "POST"]),
    Route("/logout", logout, methods=["GET"]), Route("/extension/{action}", extension_request, methods=["POST"])])

if __name__ == "__main__":
    name = _private_name()
    options = {"server.port": int(os.getenv("AUTOAPPLY_PORT", "8501"))}
    if name:
        options["server.corsAllowedOrigins"] = [f"https://{name}"]
    app.run(config=options)
