"""Edit a channel's description and keywords through the YouTube API, using the channel's own proxy (never this computer's IP).

Its sign-in is separate from the uploader's: <root>/<Channel>/.token_edit.json, with the "manage your YouTube account" scope.
The uploader's .token.json is never touched.

    python3 -m stormdesk.channel_edit link   Weather              -> prints a sign-in link (open it in the channel's proxy browser)
    python3 -m stormdesk.channel_edit finish Weather "<address>"  -> the address the tab shows after Allow
    python3 -m stormdesk.channel_edit show   Weather
    python3 -m stormdesk.channel_edit apply  Weather texts.json   -> {"description": "...", "keywords": "..."}
"""
import hashlib
import json
import secrets
import sys
import time
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import upload_videos as U  # noqa: E402

ROOT = Path.home() / "Downloads/upload"
SCOPE = "https://www.googleapis.com/auth/youtube"
REDIRECT = "http://127.0.0.1:8"           # nothing listens: the tab shows an error page whose address holds the code
PENDING = Path.home() / "Downloads/Storm Desk/_autopilot/.edit_login.json"


def _ch(name):
    ch = U.channel_dir(ROOT, name)
    cfg = U.channel_cfg(ch, strict=True)
    return ch, cfg, U.load_client(ROOT, cfg), U.channel_proxy(cfg)


def link(name):
    ch, cfg, client, proxy = _ch(name)
    verifier = U.b64url(secrets.token_bytes(48))
    state = secrets.token_urlsafe(16)
    U.write_json(PENDING, {"channel": name, "state": state, "verifier": verifier}, private=True)
    print(U.AUTH_URI + "?" + urlencode({
        "client_id": client["client_id"], "redirect_uri": REDIRECT, "response_type": "code", "scope": SCOPE,
        "access_type": "offline", "prompt": "consent select_account", "state": state, "code_challenge_method": "S256",
        "code_challenge": U.b64url(hashlib.sha256(verifier.encode()).digest())}))
    print("proxy for this channel:", "yes" if proxy else "NO (direct)")


def finish(name, returned):
    p = U.read_json(PENDING, {}) or {}
    if p.get("channel") != name:
        raise SystemExit("no pending sign-in for this channel: run link first")
    ch, cfg, client, proxy = _ch(name)
    code = U.parse_redirect(returned, p["state"])
    tok = U._token_post(client, {"grant_type": "authorization_code", "code": code, "redirect_uri": REDIRECT,
                                 "code_verifier": p["verifier"]}, proxy=proxy)
    if not tok.get("refresh_token"):
        raise SystemExit("Google gave no lasting sign-in")
    U.write_json(ch / ".token_edit.json", {"refresh_token": tok["refresh_token"], "access_token": tok.get("access_token", ""),
                                           "expires_at": time.time() + float(tok.get("expires_in", 0) or 0)}, private=True)
    PENDING.unlink(missing_ok=True)
    print("signed in:", _get(name)["snippet"]["title"])


def _call(name, method, url, body=None):
    ch, cfg, client, proxy = _ch(name)
    tok = U.read_json(ch / ".token_edit.json") or {}
    if not tok.get("refresh_token"):
        raise SystemExit("not signed in for editing: run link / finish")
    if float(tok.get("expires_at", 0)) - 120 < time.time():
        d = U._token_post(client, {"grant_type": "refresh_token", "refresh_token": tok["refresh_token"]}, proxy=proxy)
        tok.update(access_token=d["access_token"], expires_at=time.time() + float(d.get("expires_in", 3600)))
        U.write_json(ch / ".token_edit.json", tok, private=True)
    h = {"Authorization": "Bearer " + tok["access_token"]}
    if body is not None:
        h["Content-Type"] = "application/json"
    status, _, data = U._request(method, url, h, body, 60, **U._px(proxy))
    if status != 200:
        raise U.api_error(status, data, "editing the channel")
    return json.loads(data.decode())


def _get(name):
    return _call(name, "GET", f"{U.API}/channels?part=snippet,brandingSettings&mine=true")["items"][0]


def show(name):
    c = _get(name)
    b = c.get("brandingSettings", {}).get("channel", {})
    print("title:", c["snippet"]["title"], "\nkeywords:", b.get("keywords", ""), "\ndescription:\n" + b.get("description", ""))


def apply(name, texts):
    t = json.loads(Path(texts).read_text())
    c = _get(name)
    b = dict(c.get("brandingSettings", {}).get("channel", {}))
    b.pop("title", None)                     # the name is not changed here
    b["description"], b["keywords"] = t["description"], t["keywords"]
    body = json.dumps({"id": c["id"], "brandingSettings": {"channel": b}}).encode()
    _call(name, "PUT", f"{U.API}/channels?part=brandingSettings", body)
    show(name)


if __name__ == "__main__":
    cmd, name, *rest = sys.argv[1:]
    {"link": link, "finish": finish, "show": show, "apply": apply}[cmd](name, *rest)
