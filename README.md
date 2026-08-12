# Codex Usage Meter for Hermes Desktop

A small Hermes Desktop status-bar plugin that shows the Codex allowance your account actually reports—without opening Codex or ChatGPT.

Version **0.2.1** is the privacy-first public baseline. Later releases can add features without changing the core rule: provider facts stay separate from local estimates.

## What you see

- Remaining allowance and reset time for each window returned by Codex.
- Five-hour and weekly windows only when Codex supplies them.
- Account token totals returned by Codex.
- An explicitly labelled local estimate of which Codex surfaces used recorded tokens.
- A compact hover/click card in the Hermes Desktop status bar.

## Two-minute setup

### Before installing

1. Install the current [Hermes Agent](https://hermes-agent.nousresearch.com/docs/getting-started/installation) Desktop app and CLI.
2. Install Codex CLI 0.130.0 or newer:

   ```bash
   npm install -g @openai/codex
   codex login
   ```

3. Confirm both commands work:

   ```bash
   hermes --version
   codex --version
   ```

Hermes and Codex keep separate authentication sessions. The meter uses Codex CLI's existing local login and never asks for a token or API key.

### Install once

Download the latest release, extract it, and use the installer for your platform:

- **Windows:** double-click `install.cmd`, or run `python install.py`.
- **macOS/Linux:** run `./install.sh`, or `python3 install.py`.

The installer verifies the release manifest, checks dependencies, stages both plugin halves, replaces them transactionally, enables the backend, verifies Hermes' plugin inventory, and preserves any previous version in a timestamped backup. It refuses linked plugin directories and accidental downgrades.

Restart Hermes Desktop once. The **Codex N%** item then appears in the lower status bar. Hover or click it to open the card; move away to close it.

> Named Hermes profile? Set `HERMES_HOME` to that profile's Hermes home before running the installer. The default installer targets the active/default Hermes home.

## Updates

Download the newer release and run the same installer again. A matching installation is a verified no-op; an update or repair creates a backup before replacement. Accidental downgrades are blocked unless `--allow-downgrade` is deliberately supplied.

## Uninstall

From the extracted release directory:

```bash
python uninstall.py
```

The uninstaller disables the backend, makes a safety backup, and removes both plugin components. Add `--purge` only if you do not want the uninstall backup.

## What the plugin accesses

The plugin has two local components because Hermes Desktop separates renderer UI from backend code:

- `plugin.js` renders the status-bar item through `@hermes/plugin-sdk`.
- `backend/dashboard/plugin_api.py` runs inside Hermes' authenticated local backend namespace.

The backend starts the locally installed `codex app-server` and calls:

- `account/rateLimits/read` for authoritative allowance windows.
- `account/usage/read` for account token totals when available.

For the optional-looking but automatically displayed **Local estimate**, it runs read-only aggregate queries over local Codex and Hermes databases. Those queries select only source category, row count, provider, and token-count fields.

See [PRIVACY.md](PRIVACY.md) for the exact boundary.

## What it never reads or publishes

- Prompt or response text
- Conversation or thread titles
- Workspace paths
- Session or thread identifiers
- Authentication files, OAuth tokens, API keys, or credentials
- Attachments, screenshots, videos, or local logs

The plugin makes no analytics or telemetry request of its own. Data stays between the local Codex process, the authenticated local Hermes backend, and the Hermes Desktop renderer.

The installer launches the resolved Hermes and Codex executables with a reduced environment allowlist so unrelated environment secrets are not forwarded. During normal runtime, the official Codex process uses its existing local authentication context; the meter never reads or stores those credentials.

## Permissions and trust

Hermes Desktop plugins execute with the app's renderer authority, and backend plugins execute inside the local Hermes gateway. Install only code you have reviewed or obtained from a trusted release. This repository includes a privacy scanner and CI checks, but a checksum proves file integrity—not sandboxing.

## Troubleshooting

### Meter does not appear

- Confirm `hermes plugins list --plain --no-bundled` shows `codex-usage-meter` as enabled.
- Open Hermes Desktop Settings → Plugins and confirm the desktop plugin is enabled.
- Use the command palette action **Reload desktop plugins**.
- Restart Hermes Desktop once if the backend was installed while it was open.

### `Codex usage unavailable`

- Run `codex --version` and verify it is 0.130.0 or newer.
- Run `codex login` again if the Codex session expired.
- Confirm `codex app-server --help` starts successfully.
- Retry after a minute; the meter automatically refreshes.

### Only one limit window appears

That is expected when Codex returns only one window. The meter never invents a five-hour or weekly limit.

### Local source rows are missing

Official limits can still work when local attribution is unavailable. Local schemas can differ across Codex/Hermes versions; the plugin fails closed and omits those rows rather than reading broader fields.

### Reporting a problem safely

Run the tests and privacy audit:

```bash
python -m unittest discover -s tests -v
python scripts/privacy_audit.py
```

When opening an issue, include versions and the exact generic error. Do **not** upload databases, auth files, prompts, session exports, screenshots containing real usage, or full home-directory paths.

## Development

No frontend build is required. `plugin.js` is plain ESM and may import only `@hermes/plugin-sdk`, `react`, and `react/jsx-runtime`.

```bash
node --input-type=module --check < plugin.js
python -m unittest discover -s tests -v
python scripts/privacy_audit.py
python scripts/release_manifest.py --check
python scripts/build_release.py
```

Read [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), and [PRODUCT_SPEC.md](PRODUCT_SPEC.md) before changing the data boundary.

## Status

This is an early public release. The current scope is intentionally narrow: reliable account-wide usage, explicit local estimates, one-time installation, reversible updates, and no telemetry.

## License

MIT — see [LICENSE](LICENSE).

Hermes Agent is developed by Nous Research. OpenAI and Codex are trademarks of their respective owner. This community plugin is not an official Nous Research or OpenAI product.
