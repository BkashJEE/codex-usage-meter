# Security Policy

## Supported version

Only the latest tagged release receives security fixes during the initial public phase.

## Report a vulnerability

Use GitHub's private security-advisory flow for the repository when available. If it is unavailable, contact the maintainer through a private channel listed on the maintainer's GitHub profile.

Do not open a public issue containing exploit details, credentials, private databases, auth files, prompts, session exports, or personal paths.

A useful report includes:

- affected release version
- Hermes and Codex versions
- operating system
- minimal reproduction using synthetic data
- expected and observed security boundary
- impact assessment

## Trust boundary

Hermes Desktop plugins run with renderer authority. The Python backend runs inside the local Hermes gateway and can start the local Codex CLI. There is error isolation but no security sandbox around trusted local plugin code.

The plugin's intended authority is narrow:

- call local Codex account usage RPCs
- read specific aggregate fields from local databases in read-only mode
- return normalized aggregates through its authenticated local namespace

Changes that add networking, broader database queries, filesystem writes outside installation, credential access, or new subprocesses require explicit security and privacy review.

## Dependency policy

The project has no third-party runtime dependency beyond Hermes' existing FastAPI environment, Python's standard library, Hermes Desktop Plugin SDK, and the installed Codex CLI. Do not add dependencies without documenting purpose, license, update policy, and data access.
