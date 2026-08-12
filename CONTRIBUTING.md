# Contributing

Thanks for improving Codex Usage Meter. Keep changes narrow, testable, and privacy-preserving.

## Before coding

1. Open or reference an issue describing the user outcome.
2. State whether the change affects provider facts, local estimates, installation, UI, or permissions.
3. For data-access changes, list the exact API methods, database tables, and selected fields before implementation.

## Local checks

```bash
node --input-type=module --check < plugin.js
python -m unittest discover -s tests -v
python scripts/privacy_audit.py
python -m compileall -q install.py uninstall.py backend tests scripts
```

A UI animation change also requires timestamp-separated visual evidence in a real Hermes Desktop popup. Static checks alone do not prove visual behavior.

## Privacy rules

Never commit or attach:

- real usage screenshots or account totals
- prompts, responses, titles, IDs, or workspace paths
- databases, logs, auth files, or configuration containing secrets
- generated video frames or private reference media
- installed-plugin copies or install manifests

Use synthetic fixtures. Issue reports must redact personal paths and account data.

## Code rules

- Preserve the distinction between Codex provider facts and local estimates.
- Never create a missing rate-limit window.
- Use read-only SQLite connections and aggregate-only queries.
- Keep backend errors free of local paths.
- Keep the desktop file as uncompiled ESM with supported SDK imports only.
- Preserve reduced-motion support and hover/click behavior.
- Keep installation reversible and idempotent.

## Pull requests

Include:

- purpose and scope
- tests added or changed
- privacy/security impact
- installation/update impact
- real verification output
- visual evidence when UI behavior changes

Maintainers may request a smaller change if a pull request combines unrelated features.
