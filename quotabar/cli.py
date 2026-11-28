"""Command-line entry point, also used by the GNOME extension."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import __version__
from .cache import snapshot, cache_directory, atomic_write, read_cache
from .providers import ProviderError, executable


PROVIDERS = ("codex", "claude", "antigravity")
LOGIN = {
    "codex": ("codex", ["login"]),
    "claude": ("claude", ["auth", "login", "--claudeai"]),
    "antigravity": ("agy", ["acp", "--login"]),
}


def parse_only(value):
    if value == "both":
        return ["codex", "claude"]
    if value == "all":
        return None
    selected = []
    for raw in value.split(","):
        name = raw.strip()
        if name not in PROVIDERS:
            raise argparse.ArgumentTypeError(f"Provider non valido: {value}")
        if name not in selected:
            selected.append(name)
    if not selected:
        raise argparse.ArgumentTypeError("Specifica almeno un provider.")
    return selected


def demo(only=None):
    now = time.time()
    def provider(windows, extra=()):
        def row(key, label, used, remaining, duration):
            return {"id": key, "label": label, "used": used,
                    "resets_at": now + remaining, "duration_minutes": duration}
        return {"status": "ok", "observed_at": now, "plan": "Demo",
                "windows": [row(*item) for item in windows],
                "extra": [row(*item) for item in extra]}
    providers = {
        "claude": provider([("five_hour", "5h", 44, 13320, 300),
                             ("seven_day", "7g", 24, 417600, 10080)],
                            [("model:0", "Fable · 7g", 17, 417600, 10080)]),
        "codex": provider([("primary", "7g", 28, 410400, 10080)]),
        "antigravity": provider([("five_hour", "5h", 26, 11400, 300),
                                  ("seven_day", "7g", 19, 432000, 10080)],
                                 [("3p:five_hour", "Claude/GPT · 5h", 14, 11400, 300),
                                  ("3p:seven_day", "Claude/GPT · 7g", 9, 432000, 10080)]),
    }
    if only is not None:
        providers = {name: data for name, data in providers.items() if name in only}
    return {"version": 1, "demo": True, "generated_at": now, "providers": providers}


def terminal_command(argv):
    # Debian's alternatives launcher is absent on Fedora Workstation.
    for name, flags in (("x-terminal-emulator", ["-e"]),
                        ("ptyxis", ["--standalone", "--"]),
                        ("kgx", ["--"]), ("gnome-terminal", ["--"])):
        terminal = shutil.which(name)
        if terminal:
            return [terminal, *flags, *argv]
    raise ProviderError("Installa Ptyxis, Console o GNOME Terminal per collegare l’account.", "missing_terminal")


def login(provider, helper):
    # Launch the unmodified official CLI: browser login, refresh, storage, and
    # any required verification are owned by the provider.
    binary, _ = LOGIN[provider]
    executable(binary)
    subprocess.Popen(terminal_command(["/usr/bin/python3", helper, "_login", provider]),
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)


def login_in_terminal(provider):
    binary, login_args = LOGIN[provider]
    command = [executable(binary), *login_args]
    print(f"QuotaBar · collega {provider.title()}\n")
    result = subprocess.run(command, check=False)
    if result.returncode == 0:
        # A successful explicit sign-in should not wait for an old error's backoff.
        import fcntl
        directory = cache_directory()
        with open(directory / "usage.lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = read_cache(directory / "usage.json")
            state.pop(provider, None)
            atomic_write(directory / "usage.json", state)
        print("\nAccount collegato. La barra si aggiornerà automaticamente.")
    else:
        print("\nLogin non completato. Puoi riprovare da QuotaBar.")
    if sys.stdin.isatty():
        try:
            input("Premi Invio per chiudere.")
        except EOFError:
            pass
    return result.returncode


def main():
    parser = argparse.ArgumentParser(prog="quotabar", description="Quote Claude, Codex e Antigravity nella barra di GNOME")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command")
    usage = commands.add_parser("snapshot", help="Emetti solo quote e stato in JSON, mai credenziali")
    usage.add_argument("--refresh", action="store_true")
    usage.add_argument("--cached", action="store_true", help="Leggi soltanto la cache, senza richieste ai provider")
    usage.add_argument("--demo", action="store_true")
    usage.add_argument("--only", type=parse_only, default=argparse.SUPPRESS)
    usage.add_argument("--codex-interval", type=int, default=60)
    usage.add_argument("--claude-interval", type=int, default=180)
    usage.add_argument("--antigravity-interval", type=int, default=180)
    for name in ("login", "_login"):
        sub = commands.add_parser(name, help="Collega un account con la CLI ufficiale")
        sub.add_argument("provider", choices=PROVIDERS)
    commands.add_parser("settings", help="Apri la configurazione grafica")
    args = parser.parse_args()
    extension = Path(os.environ["QUOTABAR_EXTENSION"])
    helper = str(extension / "helper.py")
    try:
        if args.command == "snapshot":
            if args.demo:
                value = demo(getattr(args, "only", None))
            else:
                only = getattr(args, "only", ["codex", "claude"])
                value = snapshot(args.refresh, args.codex_interval, args.claude_interval,
                                 only, cached_only=args.cached,
                                 antigravity_interval=args.antigravity_interval)
            print(json.dumps(value, ensure_ascii=False, allow_nan=False))
        elif args.command == "login":
            login(args.provider, helper)
        elif args.command == "_login":
            return login_in_terminal(args.provider)
        else:
            os.execv("/usr/bin/gjs", ["gjs", "-m", str(extension / "setup.js"), helper])
    except ProviderError as error:
        print(str(error), file=sys.stderr)
        return 1
    except (OSError, ValueError):
        print("QuotaBar non riesce ad avviarsi. Verifica l’installazione e riprova.", file=sys.stderr)
        return 1
    return 0
