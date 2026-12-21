"""AI assistant behind "Ask AI About This" and the AI Assistant tab: settings, the exact request, sending.

Three choices, picked by the user in the AI settings (default: off):

* ``off``    - nothing is ever sent anywhere. "Interpret Result" still works with offline checks
               (services/ai/interpret.py).
* ``claude`` - Claude through the Anthropic Messages API with the user's own API key.
* ``local``  - a model on an OpenAI-compatible server the user names (Ollama, LM Studio, a university server):
               for institutions where data must stay in-house. An address that is not on this computer is
               flagged, because then the data leaves the computer.

Nothing is sent without the user's click: ``build_request`` makes the request, ``preview_text`` shows exactly what
will go out (the key masked), and only ``send`` sends it. The key is kept in the user's own settings folder
(``ai_settings.json``, readable only by the user where the system allows it) and never written to logs, error
reports or the preview. No tkinter here: tested without a display, with the network replaced by a fake.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

PROVIDERS = ("off", "claude", "local")
CLAUDE_URL = "https://api.anthropic.com/v1/messages"
CLAUDE_MODELS = ("claude-sonnet-5-5", "claude-haiku-5-5")      # the user may type any other model id
CLAUDE_FALLBACK_BETA = "server-side-fallback-2026-07-01"
FALLBACK_MODELS = ("claude-sonnet-5-5", "claude-opus-5", "claude-fable-5-1", "claude-fable-5-2",   # model ids (prefixes) that
                   "claude-mythos-5-1", "claude-mythos-5-2")                               # take server-side fallbacks
DEFAULTS = {"provider": "off", "claude_model": CLAUDE_MODELS[0], "claude_key": "",
            "local_url": "http://localhost:11434/v1", "local_model": "qwen2.5:14b", "local_key": ""}
SYSTEM_PROMPT = ("You are an assistant for computational materials science with machine-learning interatomic potentials "
                 "(MACE, SevenNet, ORB, MatterSim, CHGNet; ASE; geometry optimisation, EOS, MD, RDF, phonons, active "
                 "learning with DFT). Be concise and accurate. Say when a conclusion needs a DFT check or more data.")
TIMEOUT_S = 90


class AIError(Exception):
    """A request that could not be sent or answered; the message never contains the key."""


# ------------------------------------------------------------------------------------------------- settings
def settings_file() -> Path:
    from services.i18n import i18n
    return i18n.settings_path().parent / "ai_settings.json"


def load_settings() -> dict:
    data = dict(DEFAULTS)
    try:
        stored = json.loads(settings_file().read_text(encoding="utf-8"))
        if isinstance(stored, dict):
            data.update({k: v for k, v in stored.items() if k in DEFAULTS and isinstance(v, str)})
    except (OSError, ValueError):
        pass
    if data["provider"] not in PROVIDERS:
        data["provider"] = "off"
    return data


def save_settings(values: dict) -> dict:
    data = load_settings()
    data.update({k: str(v).strip() for k, v in values.items() if k in DEFAULTS})
    if data["provider"] not in PROVIDERS:
        data["provider"] = "off"
    p = settings_file()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    try:
        os.chmod(p, 0o600)            # only the user (no effect on Windows, where the profile folder is private)
    except OSError:
        pass
    return data


# --------------------------------------------------------------------------------------------- privacy
def redact(text: str, *secrets: str) -> str:
    out = str(text or "")
    for s in secrets:
        if s:
            out = out.replace(s, "***")
    out = re.sub(r"sk-ant-[A-Za-z0-9_\-]{6,}", "sk-ant-***", out)
    out = re.sub(r"(Bearer\s+)\S+", r"\1***", out, flags=re.IGNORECASE)
    return out


def sanitize_context(text: str) -> str:
    """Local folders become <local>/<last name>, so the user name and folder layout do not leave the computer."""
    txt = str(text or "")
    txt = re.sub(r"[A-Za-z]:\\(?:[^\\\r\n]+\\)*([^\\\r\n]+)", r"<local>/\1", txt)
    txt = re.sub(r"/(?:home|Users|mnt|media|tmp|var)/[^/\s]+(?:/[^/\s]+)*/([^/\s]+)", r"<local>/\1", txt)
    return redact(txt)


def is_local_url(url: str) -> bool:
    host = (urllib.parse.urlparse(str(url or "")).hostname or "").lower()
    return host in ("localhost", "127.0.0.1", "::1") or host.startswith("127.")


def ready(settings: dict) -> tuple[bool, str]:
    """(can send, reason key when not): the provider is on and has what it needs."""
    p = settings.get("provider", "off")
    if p == "off":
        return False, "ai_off"
    if p == "claude" and not settings.get("claude_key"):
        return False, "ai_need_key"
    if p == "local" and not (settings.get("local_url") and settings.get("local_model")):
        return False, "ai_need_url"
    return True, ""


# --------------------------------------------------------------------------------------------- requests
def build_request(settings: dict, question: str, context: str = "", history=None, fallbacks: bool = True,
                  system: str | None = None, max_tokens: int = 8000) -> dict:
    """The whole request as it will be sent: {"provider", "url", "headers", "payload", "secret"}.
    ``context`` is sanitised here; ``history`` holds earlier (role, text) pairs of this chat. ``system`` replaces the
    assistant's own instructions (the voice command interpreter gives its own)."""
    ok, why = ready(settings)
    if not ok:
        raise AIError(why)
    system = (system if system is not None else SYSTEM_PROMPT) + (
        ("\n\nContext from MLIP Workbench:\n" + sanitize_context(context)) if context else "")
    msgs = [{"role": "user" if r == "user" else "assistant", "content": str(t_)} for r, t_ in (history or []) if str(t_).strip()]
    msgs.append({"role": "user", "content": str(question).strip()})
    if settings["provider"] == "claude":
        key = settings["claude_key"]
        headers = {"content-type": "application/json", "anthropic-version": "2023-06-01", "x-api-key": key}
        payload = {"model": settings.get("claude_model") or CLAUDE_MODELS[0], "max_tokens": int(max_tokens), "system": system,
                   "messages": msgs}
        if fallbacks and str(payload["model"]).startswith(FALLBACK_MODELS):
            # a declined request is answered by the fallback model in the same call (Anthropic's routing)
            headers["anthropic-beta"] = CLAUDE_FALLBACK_BETA
            payload["fallbacks"] = "default"
        return {"provider": "claude", "url": CLAUDE_URL, "headers": headers, "payload": payload, "secret": key}
    base = settings["local_url"].rstrip("/")
    url = base if base.endswith("/chat/completions") else base + "/chat/completions"
    key = settings.get("local_key", "")
    headers = {"content-type": "application/json"}
    if key:
        headers["authorization"] = f"Bearer {key}"
    payload = {"model": settings["local_model"], "messages": [{"role": "system", "content": system}] + msgs, "stream": False}
    return {"provider": "local", "url": url, "headers": headers, "payload": payload, "secret": key}


def preview_text(req: dict) -> str:
    """Exactly what ``send`` sends: address, headers (key masked) and the JSON body."""
    heads = {k: ("***" if k.lower() in ("x-api-key", "authorization") else v) for k, v in req["headers"].items()}
    lines = [f"POST {req['url']}"] + [f"{k}: {v}" for k, v in heads.items()] + ["", json.dumps(req["payload"], indent=2, ensure_ascii=False)]
    return redact("\n".join(lines), req.get("secret", ""))


def _post(req: dict, opener=None) -> dict:
    data = json.dumps(req["payload"]).encode("utf-8")
    r = urllib.request.Request(req["url"], data=data, headers=req["headers"], method="POST")
    with (opener or urllib.request.urlopen)(r, timeout=TIMEOUT_S) as resp:
        return json.loads(resp.read().decode("utf-8"))


def send(req: dict, opener=None) -> str:
    """Send the request the user confirmed; returns the answer text. Errors come back as AIError without the key."""
    secret = req.get("secret", "")
    try:
        try:
            data = _post(req, opener)
        except urllib.error.HTTPError as exc:
            body = ""
            try:
                body = exc.read().decode("utf-8", "replace")
            except Exception:
                pass
            # an account or server without the fallback option: the same request once more without it
            if exc.code == 400 and req["provider"] == "claude" and "fallback" in body.lower() and "fallbacks" in req["payload"]:
                plain = dict(req, headers={k: v for k, v in req["headers"].items() if k != "anthropic-beta"},
                             payload={k: v for k, v in req["payload"].items() if k != "fallbacks"})
                data = _post(plain, opener)
            else:
                raise AIError(f"HTTP {exc.code}: {body[:400]}") from None
    except AIError as exc:
        raise AIError(redact(str(exc), secret)) from None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise AIError(redact(f"{type(exc).__name__}: {exc}", secret)) from None
    return parse_reply(req["provider"], data)


def parse_reply(provider: str, data: dict) -> str:
    if provider == "claude":
        if data.get("stop_reason") == "refusal":
            cat = (data.get("stop_details") or {}).get("category") or ""
            return f"[The model declined this request{(' (' + cat + ')') if cat else ''}.]"
        text = "".join(b.get("text", "") for b in data.get("content") or [] if isinstance(b, dict) and b.get("type") == "text")
        if data.get("stop_reason") == "max_tokens":
            text += "\n[Answer cut at the length limit.]"
        return text.strip() or "[Empty answer.]"
    try:
        return str(data["choices"][0]["message"]["content"]).strip() or "[Empty answer.]"
    except (KeyError, IndexError, TypeError):
        raise AIError("The server's answer was not in the OpenAI-compatible form (choices[0].message.content).") from None
