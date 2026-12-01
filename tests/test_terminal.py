import argparse
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from quotabar.cli import demo, login, login_in_terminal, parse_only, terminal_command
from quotabar.providers import ProviderError


class TerminalLaunch(unittest.TestCase):
    def test_debian_keeps_the_users_terminal_alternative(self):
        with patch("quotabar.cli.shutil.which", return_value="/usr/bin/x-terminal-emulator"):
            self.assertEqual(terminal_command(["python3", "path with spaces"]),
                             ["/usr/bin/x-terminal-emulator", "-e", "python3", "path with spaces"])

    def test_fedora_uses_ptyxis_with_literal_arguments(self):
        with patch("quotabar.cli.shutil.which", side_effect=lambda name:
                   "/usr/bin/ptyxis" if name == "ptyxis" else None):
            self.assertEqual(terminal_command(["python3", "/a b/helper.py", "_login", "claude"]),
                ["/usr/bin/ptyxis", "--standalone", "--", "python3", "/a b/helper.py", "_login", "claude"])

    def test_console_and_gnome_terminal_fallbacks(self):
        for terminal in ("kgx", "gnome-terminal"):
            with patch("quotabar.cli.shutil.which", side_effect=lambda name:
                       f"/usr/bin/{terminal}" if name == terminal else None):
                self.assertEqual(terminal_command(["python3"]), [f"/usr/bin/{terminal}", "--", "python3"])

    def test_missing_terminal_is_actionable(self):
        with patch("quotabar.cli.shutil.which", return_value=None):
            with self.assertRaises(ProviderError) as error:
                terminal_command(["python3"])
            self.assertEqual(error.exception.kind, "missing_terminal")

    def test_login_only_launches_official_cli_helper_without_a_shell(self):
        with patch("quotabar.cli.executable", return_value="/usr/bin/claude") as find_bin, \
                patch("quotabar.cli.terminal_command", return_value=["ptyxis", "--", "helper"]) as terminal, \
                patch("quotabar.cli.subprocess.Popen") as spawn:
            login("claude", "/a b/helper.py")
            find_bin.assert_called_once_with("claude")
            terminal.assert_called_once_with(["/usr/bin/python3", "/a b/helper.py", "_login", "claude"])
            self.assertEqual(spawn.call_args.args[0], ["ptyxis", "--", "helper"])
            self.assertNotIn("shell", spawn.call_args.kwargs)

    def test_antigravity_login_uses_agy_cli_not_ide_and_clears_cache(self):
        with patch("quotabar.cli.executable", return_value="/home/u/.local/bin/agy") as find_bin, \
                patch("quotabar.cli.terminal_command", return_value=["ptyxis", "--", "helper"]), \
                patch("quotabar.cli.subprocess.Popen") as spawn:
            login("antigravity", "/a b/helper.py")
            find_bin.assert_called_once_with("agy")
            self.assertNotIn("shell", spawn.call_args.kwargs)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "usage.json").write_text('{"antigravity": {"status": "error"}, "claude": {"status": "ok"}}')
            completed = type("Result", (), {"returncode": 0})()
            with patch("quotabar.cli.executable", return_value="/home/u/.local/bin/agy") as find_bin, \
                    patch("quotabar.cli.subprocess.run", return_value=completed) as run, \
                    patch("quotabar.cli.cache_directory", return_value=path), \
                    patch("quotabar.cli.sys.stdin.isatty", return_value=False):
                self.assertEqual(login_in_terminal("antigravity"), 0)
            find_bin.assert_called_once_with("agy")
            self.assertEqual(run.call_args.args[0], ["/home/u/.local/bin/agy", "acp", "--login"])
            self.assertNotIn("antigravity", (path / "usage.json").read_text())
            self.assertIn("claude", (path / "usage.json").read_text())

    def test_parse_only_preserves_both_compatibility_and_supports_csv_and_demo(self):
        self.assertEqual(parse_only("both"), ["codex", "claude"])
        self.assertIsNone(parse_only("all"))
        self.assertEqual(parse_only("antigravity"), ["antigravity"])
        self.assertEqual(parse_only("claude,antigravity,claude"), ["claude", "antigravity"])
        for invalid in ("", "unknown", "claude,"):
            with self.assertRaises(argparse.ArgumentTypeError):
                parse_only(invalid)
        self.assertEqual(set(demo()["providers"]), {"claude", "codex", "antigravity"})
        self.assertEqual(set(demo(["codex", "claude"])["providers"]), {"claude", "codex"})
        self.assertEqual(set(demo(["antigravity"])["providers"]), {"antigravity"})
