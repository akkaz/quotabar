"""Read usage only. No inference, conversation, or remote write methods."""

import json
import os
import re
import selectors
import shutil
import signal
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import __version__
from .model import normalize_antigravity, normalize_claude, normalize_codex


class ProviderError(Exception):
    def __init__(self, message, kind="network", retry_after=0):
        super().__init__(message)
        self.kind = kind
        self.retry_after = retry_after


def executable(name):
    found = shutil.which(name)
    if found:
        return found
    for directory in (".local/bin", ".npm-global/bin", ".cargo/bin"):
        candidate = Path.home() / directory / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    raise ProviderError(f"Installa {name} per collegare il tuo account.", "missing_cli")


def _terminate_group(process):
    if not process:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=2)
    except ProcessLookupError:
        pass
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()
    for stream in (process.stdin, process.stdout, process.stderr):
        if stream:
            stream.close()


class _JsonLinesRPC:
    """Bounded stdio JSON-lines RPC client with isolated process-group cleanup."""

    label = "Provider"
    jsonrpc = None

    def __init__(self):
        self.process = None
        self.pending = b""
        self.counter = 0

    def send(self, message):
        try:
            self.process.stdin.write((json.dumps(message) + "\n").encode())
            self.process.stdin.flush()
        except (OSError, BrokenPipeError) as error:
            raise ProviderError(f"{self.label} si è chiuso. Aggiorna la CLI e riprova.", "cli") from error

    def _error(self, error):
        raise ProviderError(f"{self.label} non riesce a leggere le quote. Verifica il login.", "auth")

    def request(self, method, params=None, timeout=18):
        self.counter += 1
        request_id = self.counter
        message = {"id": request_id, "method": method, "params": params or {}}
        if self.jsonrpc:
            message["jsonrpc"] = self.jsonrpc
        self.send(message)
        deadline = min(self.deadline, time.monotonic() + timeout)
        with selectors.DefaultSelector() as selector:
            selector.register(self.process.stdout, selectors.EVENT_READ)
            while time.monotonic() < deadline:
                while b"\n" in self.pending:
                    line, self.pending = self.pending.split(b"\n", 1)
                    try:
                        response = json.loads(line)
                    except (ValueError, UnicodeError):
                        continue
                    if response.get("id") != request_id:
                        continue
                    if "error" in response:
                        # Never forward arbitrary provider errors: they can carry
                        # request details, headers, or account identifiers.
                        self._error(response.get("error"))
                    return response.get("result") or {}
                if not selector.select(max(0, deadline - time.monotonic())):
                    break
                chunk = os.read(self.process.stdout.fileno(), 65536)
                if not chunk:
                    raise ProviderError(f"{self.label} si è chiuso durante la lettura.", "cli")
                self.pending += chunk
                if len(self.pending) > 2_000_000:
                    raise ProviderError(f"Risposta {self.label} non valida.", "format")
        raise ProviderError(f"{self.label} non risponde. Riprova tra poco.", "timeout")

    def close(self):
        if not self.process:
            return
        # Only our isolated process group, never other CLI sessions.
        _terminate_group(self.process)
        self.process = None

    def __exit__(self, *_):
        self.close()


class CodexRPC(_JsonLinesRPC):
    """Bounded JSON-lines RPC client for the official local app-server."""

    label = "Codex"

    def __enter__(self):
        self.deadline = time.monotonic() + 22
        self.process = subprocess.Popen(
            [executable("codex"), "app-server", "--listen", "stdio://"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        try:
            self.request("initialize", {"clientInfo": {
                "name": "quotabar", "title": "QuotaBar", "version": __version__}})
            self.send({"method": "initialized"})
        except Exception:
            self.close()
            raise
        return self


def fetch_codex():
    with CodexRPC() as rpc:
        account = rpc.request("account/read", {"refreshToken": False}).get("account")
        if not account:
            raise ProviderError("Collega il tuo account ChatGPT.", "auth")
        if account.get("type") != "chatgpt":
            raise ProviderError("Le quote di abbonamento richiedono il login con ChatGPT.", "unsupported")
        result = normalize_codex(rpc.request("account/rateLimits/read"))
        if not result.get("plan"):
            result["plan"] = account.get("planType")
    if not result["windows"]:
        raise ProviderError("Questo account non espone finestre di utilizzo Codex.", "unsupported")
    return result


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Do not forward an Authorization header to a redirected origin."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_claude():
    directory = Path(os.environ.get("CLAUDE_CONFIG_DIR", str(Path.home() / ".claude")))
    try:
        content = (directory / ".credentials.json").read_text()
        if len(content) > 1_000_000:
            raise ValueError("oversize")
        auth = json.loads(content).get("claudeAiOauth") or {}
    except FileNotFoundError as error:
        raise ProviderError("Collega Claude Code per leggere le quote.", "auth") from error
    except (OSError, ValueError, AttributeError) as error:
        raise ProviderError("Le credenziali Claude non sono leggibili. Ripeti il login.", "auth") from error
    token = auth.get("accessToken")
    if not isinstance(token, str) or not token:
        raise ProviderError("Collega un abbonamento Claude, anziché una chiave API.", "auth")
    expiry = auth.get("expiresAt")
    if isinstance(expiry, (int, float)) and expiry / 1000 <= time.time():
        raise ProviderError("Sessione Claude scaduta. Apri Claude Code o ripeti il login.", "auth")
    request = urllib.request.Request("https://api.anthropic.com/api/oauth/usage", headers={
        "Authorization": "Bearer " + token, "Accept": "application/json",
        "anthropic-beta": "oauth-2025-04-20", "User-Agent": f"QuotaBar/{__version__}",
    })
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=12) as response:
            payload = response.read(1_000_001)
        if len(payload) > 1_000_000:
            raise ValueError("oversize")
        result = normalize_claude(json.loads(payload), auth.get("subscriptionType"))
    except urllib.error.HTTPError as error:
        if error.code in (401, 403):
            raise ProviderError("Claude richiede un nuovo login.", "auth") from error
        if error.code == 429:
            try:
                retry = min(3600, max(180, int(error.headers.get("Retry-After", "180"))))
            except (TypeError, ValueError):
                retry = 180
            raise ProviderError("Lettura quote Claude in pausa (HTTP 429).", "rate_limit", retry) from error
        raise ProviderError(f"Claude non disponibile (HTTP {error.code}).", "network") from error
    except (ValueError, AttributeError, TypeError) as error:
        raise ProviderError("Il formato delle quote Claude è cambiato.", "format") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise ProviderError("Claude non raggiungibile. Controlla la connessione.", "network") from error
    if not result["windows"]:
        raise ProviderError("Questo account non espone quote di abbonamento Claude.", "unsupported")
    return result


MIN_AGY_VERSION = (1, 1, 11)


def _antigravity_env(strip_display=False):
    env = dict(os.environ)
    env["AGY_CLI_DISABLE_AUTO_UPDATE"] = "true"
    if strip_display:
        env.pop("DISPLAY", None)
        env.pop("WAYLAND_DISPLAY", None)
        env["BROWSER"] = "/bin/false"
    return env


def _antigravity_settings():
    path = Path.home() / ".gemini" / "antigravity-cli" / "settings.json"
    try:
        content = path.read_text(encoding="utf-8-sig")
        if len(content) > 1_000_000:
            return {}
        data = json.loads(content)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _run_bounded(argv, timeout, env, max_bytes=1_000_000):
    try:
        process = subprocess.Popen(
            argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            start_new_session=True, env=env, cwd=tempfile.gettempdir(),
        )
    except OSError as error:
        raise ProviderError("Antigravity non riesce ad avviarsi. Verifica la CLI.", "cli") from error
    stdout, stderr = bytearray(), bytearray()
    deadline = time.monotonic() + timeout
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ, "out")
            selector.register(process.stderr, selectors.EVENT_READ, "err")
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise ProviderError("Antigravity non risponde. Riprova tra poco.", "timeout")
                events = selector.select(remaining)
                if not events:
                    raise ProviderError("Antigravity non risponde. Riprova tra poco.", "timeout")
                for key, _ in events:
                    chunk = os.read(key.fileobj.fileno(), 65536)
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    if key.data == "out":
                        stdout.extend(chunk)
                        if len(stdout) > max_bytes:
                            raise ProviderError("Risposta Antigravity non valida.", "format")
                    elif len(stderr) < 65536:
                        stderr.extend(chunk[:65536 - len(stderr)])
        try:
            process.wait(timeout=max(0.5, deadline - time.monotonic()))
        except subprocess.TimeoutExpired as error:
            raise ProviderError("Antigravity non risponde. Riprova tra poco.", "timeout") from error
        return process.returncode, stdout.decode("utf-8", "replace"), stderr.decode("utf-8", "replace")
    finally:
        if process.poll() is None:
            _terminate_group(process)
        else:
            for stream in (process.stdin, process.stdout, process.stderr):
                if stream:
                    stream.close()


def _parse_version(text):
    match = re.search(r"(\d+)\.(\d+)\.(\d+)", text or "")
    return tuple(int(part) for part in match.groups()) if match else None


def _check_agy_version(binary, version_text=None):
    version = _parse_version(version_text)
    if version is None:
        code, stdout, stderr = _run_bounded(
            [binary, "--version"], 5, _antigravity_env(strip_display=True), max_bytes=4096)
        version = _parse_version(stdout or stderr) if code == 0 else None
    if version is None or version < MIN_AGY_VERSION:
        raise ProviderError("Aggiorna Antigravity CLI (agy >= 1.1.11) per leggere le quote.", "cli")


class AntigravityACP(_JsonLinesRPC):
    """Bounded read-only ACP client used solely to verify CLI version and saved auth."""

    label = "Antigravity"
    jsonrpc = "2.0"

    def __init__(self, binary=None):
        super().__init__()
        self.binary = binary
        self.server_version = None

    def _error(self, error):
        code = error.get("code") if isinstance(error, dict) else None
        if code == -32000:
            raise ProviderError("Collega Antigravity per leggere le quote.", "auth")
        raise ProviderError("Antigravity non riesce a verificare l’account. Verifica il login.", "auth")

    def __enter__(self):
        self.deadline = time.monotonic() + 10
        binary = self.binary or executable("agy")
        self.process = subprocess.Popen(
            [binary, "acp", "--disable-telemetry", "--log-file", "/dev/null", "--cli_log_file", "/dev/null"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            start_new_session=True, env=_antigravity_env(strip_display=True), cwd=tempfile.gettempdir(),
        )
        try:
            init = self.request("initialize", {
                "protocolVersion": 1, "clientCapabilities": {},
                "clientInfo": {"name": "quotabar", "version": __version__},
            }, timeout=6)
            info = init.get("agentInfo") if isinstance(init, dict) else None
            self.server_version = info.get("version") if isinstance(info, dict) else None
        except Exception:
            self.close()
            raise
        return self


def _classify_antigravity_error(detail):
    text = detail.lower()
    if "429" in text or "rate limit" in text or "too many requests" in text:
        return ProviderError("Lettura quote Antigravity in pausa (HTTP 429).", "rate_limit", 180)
    if any(word in text for word in ("auth", "login", "keyring", "credential", "unauthenticated")):
        return ProviderError("Antigravity richiede un nuovo login.", "auth")
    if any(word in text for word in ("api key", "gemini_api_key", "modelprovider")):
        return ProviderError("Collega un account Google in Antigravity, anziché una chiave API.", "unsupported")
    if any(word in text for word in ("timeout", "deadline", "connect", "network", "dns", "unavailable")):
        return ProviderError("Antigravity non raggiungibile. Controlla la connessione.", "network")
    return ProviderError("Antigravity non disponibile. Aggiorna la CLI e riprova.", "cli")


def fetch_antigravity():
    if _antigravity_settings().get("modelProvider") == "gemini":
        raise ProviderError("Collega un account Google in Antigravity, anziché una chiave API.", "unsupported")
    binary = executable("agy")
    # Pre-check CLI version and saved auth over read-only ACP so print mode
    # never runs on an unsupported CLI or launches an interactive browser login.
    with AntigravityACP(binary) as acp:
        _check_agy_version(binary, acp.server_version)
        acp.request("session/list")
    code, stdout, stderr = _run_bounded(
        [binary, "--log-file", "/dev/null",
         "--settings", '{"disableSlashCommands":false}',
         "-p", "/usage", "--output-format", "json", "--print-timeout", "12s"],
        timeout=15, env=_antigravity_env(strip_display=True),
    )
    if code == 2:
        raise ProviderError("Collega un account Google in Antigravity, anziché una chiave API.", "unsupported")
    payload = None
    if stdout.strip():
        try:
            payload = json.loads(stdout)
        except ValueError as error:
            if code == 0:
                raise ProviderError("Il formato delle quote Antigravity è cambiato.", "format") from error
    if code != 0 or not isinstance(payload, dict) or payload.get("status") != "SUCCESS":
        detail = ((payload.get("error") if isinstance(payload, dict) else "") or "") + "\n" + stderr
        raise _classify_antigravity_error(detail)
    command = payload.get("command")
    if not isinstance(command, dict) or command.get("name") != "usage" or payload.get("num_turns") not in (0, None):
        raise ProviderError("Il formato delle quote Antigravity è cambiato.", "format")
    result = normalize_antigravity(command.get("data"))
    if not result["windows"]:
        raise ProviderError("Questo account non espone quote di abbonamento Antigravity.", "unsupported")
    return result
