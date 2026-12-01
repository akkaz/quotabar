<p align="center"><img src="packaging/quotabar.svg" width="72" alt="QuotaBar"></p>
<h1 align="center">QuotaBar</h1>
<p align="center">Your Claude, Codex, and Antigravity quotas, right in the GNOME top bar.</p>
<p align="center">
  <a href="https://github.com/akkaz/quotabar/releases/latest"><img src="https://img.shields.io/github/v/release/akkaz/quotabar" alt="Latest release"></a>
  <a href="https://github.com/akkaz/quotabar/actions/workflows/ci.yml"><img src="https://github.com/akkaz/quotabar/actions/workflows/ci.yml/badge.svg" alt="Build and tests"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/GNOME-48%E2%80%9351-4a86cf" alt="GNOME 48–51">
</p>
<p align="center">English · <a href="README.it.md">Italiano</a></p>

Keep an eye on your subscription limits while you work. QuotaBar adds small,
color-coded meters and reset countdowns beside the clock or system indicators.
Click them for a larger view, or open native settings to connect accounts and
choose what appears.

**For GNOME Shell 48–51.** Native `.deb` packages for Debian/Ubuntu and native
`.rpm` packages for Fedora Workstation. KDE Plasma is not supported. The
application interface is currently in Italian. See the
[validation record](docs/VALIDATION.md) for tested environments and limits.

## Install in one line

```bash
curl -fsSL https://raw.githubusercontent.com/akkaz/quotabar/main/install.sh | bash
```

The [installer](install.sh) detects Ubuntu/Debian or Fedora and downloads the
native `.deb` or `.rpm`. It verifies SHA-256, package name, version and
architecture, then installs through `apt` or `dnf`. A graphical
password prompt uses `sudo -A`, with your `SUDO_ASKPASS` helper or Zenity.
You need `curl`, Python 3, GNOME 48–51, the native package manager and query tool,
and a graphical password helper. Fedora Atomic/Silverblue layering is not handled
by this DNF installer; regular Fedora Workstation is the target.
The provider CLIs are installed separately.

Then:

1. Open **QuotaBar** from Applications, or run `quotabar settings`.
2. Enable **“Mostra nel pannello e ai prossimi accessi”** and connect your accounts.
3. If the indicator does not appear, log out and back in when convenient.

Once enabled, QuotaBar starts with your GNOME session. The installer never logs
you out or changes the global extension switch. Already signed into the official
CLIs? QuotaBar can reuse those sessions.

<details>
<summary>Manual install, a specific version, or download without installing</summary>

Download the native package from [Releases](https://github.com/akkaz/quotabar/releases/latest)
and open it with your graphical package installer, or install it from Downloads:

```bash
sudo -A apt install ./quotabar_0.5.0-1_all.deb
# Fedora Workstation:
sudo -A dnf install ./quotabar-0.5.0-1.noarch.rpm
```

Manual `sudo -A` commands assume you have configured `SUDO_ASKPASS`.

Pin a release:

```bash
curl -fsSL https://raw.githubusercontent.com/akkaz/quotabar/main/install.sh | bash -s -- --version 0.5.0
```

Download and verify without installing anything:

```bash
curl -fsSL https://raw.githubusercontent.com/akkaz/quotabar/main/install.sh | bash -s -- --download-only ./quotabar-download
```

To download the Fedora RPM from another distribution, add `--format rpm`.
The RPM is built directly from upstream sources with `rpmbuild`; the release
also includes a source RPM. Rerun the installer to update: no third-party DNF
repository is configured automatically.

Releases also contain a self-contained extension ZIP and a source archive.
For a ZIP installation, run `gnome-extensions install` on the downloaded ZIP,
log out and back in, then enable `quotabar@akkaz.dev`.

Use either a native package or the ZIP. A user-installed ZIP takes priority over
system packages and would hide `.deb`/`.rpm` updates. Remove the user copy with
`gnome-extensions uninstall quotabar@akkaz.dev` before switching to a native package;
then log out and back in after installation.

</details>

## What you see

- **Claude:** choose **5 hours**, **weekly only**, or **both** in the panel.
- **Codex:** one meter, using the weekly limit when the account provides one.
- **Antigravity:** optional (disabled by default in Appearance), choosing **weekly only** (default), **5 hours**, or **both** in the panel, with Gemini and Claude/GPT pools in the detailed menu and an optional orange second indicator in the panel for Claude/GPT partner models.
- **Provider logos**, percentages, and a countdown to the next reset.
- **A detailed menu** with larger meters, matching tints, model-specific limits
  when available, and the age of the last successful reading.
- **Native settings:** position, visible providers, logos or names, bars,
  countdowns, used or remaining percentages, refresh intervals, and custom quota colors.
- **Demo mode:** try the interface without accounts or provider requests.

<p align="center"><img src="docs/images/quotabar-menu.png" width="320" alt="QuotaBar GNOME menu with separate Claude 5-hour and weekly meters, Codex limits, colored percentages and reset countdowns"></p>
<p align="center"><em>Actual GNOME 48 capture with synthetic data, explicitly marked DEMO. “7g” means seven days.</em></p>

Colors always describe **remaining quota**, even if you choose to display the
used percentage. In **Appearance / Aspetto**, choose a color for each state or
restore automatic theme-aware colors. The table shows the defaults:

| Remaining quota | Color |
| --- | --- |
| More than 50% | Green |
| More than 20%, up to 50% | Amber |
| 20% or less | Red |

Only real quota windows are shown. QuotaBar does not invent a second limit for
accounts that expose only one. The popup always labels its numbers as **used**.

## Connect your accounts

Install the official [Codex CLI](https://developers.openai.com/codex/cli/),
[Claude Code](https://code.claude.com/docs/en/setup), and/or
[Antigravity CLI (`agy` ≥ 1.1.11)](https://antigravity.google/product/antigravity-cli).
In QuotaBar settings, click **“Collega”** beside the provider. This opens the
official CLI in a terminal and its browser login flow. Complete any verification
there, then refresh the quotas. Clicking **“Collega”** on Antigravity also enables
it in the panel.

QuotaBar uses **subscription accounts**, rather than metered API keys. There is
no QuotaBar account, proxy service, or separate credential store. Antigravity
tracks only the Antigravity quota pool (`agy` / Antigravity App / IDE), which is
separate from Gemini Chat (`gemini.google.com`) and Gemini CLI (`@google/gemini-cli`).

### How fresh are the numbers?

| Provider | Default polling interval | Data source |
| --- | --- | --- |
| Codex | 60 seconds | Official local app-server account protocol |
| Claude | 180 seconds | Read-only, undocumented OAuth usage endpoint |
| Antigravity | 180 seconds | Official `agy -p /usage --output-format json` (read-only, zero inference) |

Countdowns update locally every 10 seconds. Usage is polled, not pushed. Manual
refresh respects minimum request intervals and provider backoff after errors.
Polling can continue while the provider CLIs are closed, as long as their
credentials remain usable.

Readings are account-wide: usage on another computer or VM is included by the
provider. Failed or stale readings never display old percentages as current.
When Claude Code renews its login, QuotaBar detects the credential-file change
and retries an authentication failure without waiting for the old backoff.
Provider HTTP 429 backoff still applies. Claude and Antigravity intervals can be
set down to 60 seconds in preferences; polling is not instantaneous server push.

**Claude integration:** its usage endpoint is not a documented public API and
may change or stop accepting this client. QuotaBar reads the Claude Code session
without rewriting or refreshing its credentials. If that session expires, open
Claude Code or sign in again.

**Antigravity integration:** QuotaBar checks saved authentication via a read-only
`agy acp --disable-telemetry` (`initialize` + `session/list`) pre-check so background
reads never open a browser login, then runs `agy --log-file /dev/null -p /usage --output-format json`
with `AGY_CLI_DISABLE_AUTO_UPDATE=true` and session-only `disableSlashCommands: false`.
No conversations or model calls are made, and CLI settings/status lines remain untouched.
`agy -p` respects the account telemetry setting configured in `agy /config`; QuotaBar
adds no telemetry of its own. The providers' own authentication and usage terms
still apply; QuotaBar is an independent project.

## Privacy and behavior

- No telemetry, analytics, or QuotaBar backend.
- No prompts, conversations, or model calls are needed to read the quotas.
- Credentials stay in the official CLIs' existing stores. QuotaBar does not include
  them in logs, usage JSON, the cache, or release artifacts.
- A local cache stores quota readings and timestamps with private file permissions.
- Failed reads retain the last successful reading privately for recovery;
  stale percentages are hidden from the panel and menu until a fresh read succeeds.
- Claude HTTP requests do not forward credentials through redirects.
- No changes to CLI hooks, status lines, or provider configuration.

Codex reads use `initialize`, `account/read`, and `account/rateLimits/read`
through a short-lived `codex app-server` process. Claude uses
`https://api.anthropic.com/api/oauth/usage`. Antigravity uses a read-only
`agy acp` auth pre-check (`session/list`) followed by `agy -p /usage --output-format json`.
See [VALIDATION.md](docs/VALIDATION.md) for implementation and verification details.

## Updates and troubleshooting

**Update:** run the same one-line installer again. On GNOME/Wayland, updated
JavaScript is loaded after your next logout/login. Disabling and re-enabling the
extension does not clear GNOME's module cache. **“Aggiorna quote”** refreshes
account data, not extension code; you can keep working and log out later.

**The indicator is missing:** check that GNOME extensions are enabled in the
Extensions app, enable QuotaBar in its settings, and log out/in if it was just
installed. QuotaBar does not enable every extension globally.

**The installer says GNOME 48 is required:** check `gnome-shell --version`.
Ubuntu's version alone does not establish compatibility. Supporting another
Shell version needs testing and code changes, not just a metadata edit.

**A `!` appears, or numbers stop changing:** open the menu for the error and
last-success time. Check connectivity, renew the provider login if needed, and
allow rate-limit backoff to expire. An unavailable limit is shown as `—`, not 0%.

**“Lettura quote in pausa (HTTP 429)”** means quota reads were temporarily
rate-limited. The popup shows the remaining retry wait; manual refresh respects
it. Open preferences follow the panel's cache every 10 seconds and clear
recovered errors without additional provider requests.

**No graphical password helper:** install Zenity through your package manager,
configure `SUDO_ASKPASS`, or open the native package with a graphical installer.
QuotaBar never bypasses the password prompt.

**Remove QuotaBar** through your graphical package manager, or:

```bash
gnome-extensions disable quotabar@akkaz.dev
sudo -A apt remove quotabar
# Fedora Workstation:
sudo -A dnf remove quotabar
```

Log out/in to unload code already cached by GNOME. Provider CLIs and their
credentials remain in place. Local QuotaBar settings/cache are retained.

## Build and contribute

GJS + GNOME Shell/St for the indicator, GTK 4/Libadwaita for settings, and a bounded
Python standard-library helper. No Electron, npm dependencies, or Python packages
to install.

```bash
git clone https://github.com/akkaz/quotabar.git
cd quotabar
/usr/bin/python3 scripts/check.py
/usr/bin/python3 scripts/build.py
```

Build requirements: Python 3.10+, GJS, GTK 4.10+, Libadwaita 1.4+,
`glib-compile-schemas`, and `dpkg-deb` (or `rpm-build` for RPM). A GNOME 48–51 session is needed to run the
indicator, but not to build its packages. Builds require no root privileges.

The default build produces a `.deb`, self-contained extension ZIP, source
`.tar.gz`, and `SHA256SUMS` in `dist/`. On Fedora, run
`python3 scripts/build.py --format rpm` for a binary RPM and source RPM instead
of the `.deb`. CI builds native packages and tests DNF installation and removal.
See [CONTRIBUTING.md](CONTRIBUTING.md) and the [changelog](CHANGELOG.md).

## License and acknowledgements

[MIT](LICENSE) for QuotaBar code. Provider marks are separately attributed in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md); their trademark rights belong to
the respective owners. This project is not affiliated with OpenAI, Anthropic, or Google.

QuotaBar is an original implementation. [AI Limits](https://github.com/ilysenko/ai-limits-gnome)
was consulted as a technical reference for response schemas and polling behavior;
no source files were copied into QuotaBar.
