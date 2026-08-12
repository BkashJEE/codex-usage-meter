# Product Specification

## Goal

Give a Hermes Desktop user an accurate, glanceable view of Codex account allowance with one reversible installation and no maintainer telemetry.

## Initial public outcome

After downloading a trusted release and running one installer, the user restarts Hermes Desktop once and sees a `Codex N%` status item. Hovering or clicking opens a concise card. The plugin continues refreshing automatically in later sessions.

## Acceptance evidence

A release is ready only when all of the following are true:

- JavaScript syntax, Python tests, Python compilation, and privacy audit pass.
- A clean temporary Hermes home completes install, reinstall, and reversible uninstall tests.
- Installed files match release-source hashes.
- Hermes confirms the backend plugin is enabled.
- Official windows match an actual Codex app-server response; unavailable windows are absent.
- Local estimates never expose raw source metadata or history content.
- The real Hermes popup opens and closes correctly.
- Timestamp-separated real Hermes captures show the runner on all four edges and rounded corners.
- The release archive contains no private or generated artifacts.

## Data contract

### Provider facts

Source: local Codex app-server.

Allowed output:

- plan type when supplied
- rate-limit reached type when supplied
- window duration
- used and remaining percentage
- reset timestamp
- account aggregate token totals when supplied

### Local estimates

Source: aggregate, read-only local Codex and Hermes counters.

Allowed output:

- fixed source category label
- aggregate thread/session count
- aggregate token count
- share of locally recorded aggregate tokens

The UI must label these values as local estimates. They are not exact subscription quota cost.

### Forbidden data

Prompts, responses, titles, paths, IDs, credentials, authentication material, raw source metadata, attachments, and user-identifying history are outside the product contract.

## Installation lifecycle

- Preflight verifies Hermes CLI and Codex CLI 0.130.0 or newer.
- Installer targets the active Hermes home or an explicit `HERMES_HOME`.
- Existing files are backed up before replacement.
- Backend enablement is verified through exact Hermes inventory readback.
- Failure restores prior installed files.
- Re-running the installer updates safely.
- Uninstall disables first, backs up, then removes both plugin halves.

## Compatibility strategy

The public baseline uses documented Hermes extension points only:

- Desktop disk plugin under `desktop-plugins/<id>/plugin.js`
- authenticated backend under `plugins/<id>/dashboard/plugin_api.py`
- `@hermes/plugin-sdk`
- Codex CLI app-server account RPCs

Schema changes must fail closed: preserve official limits when local attribution breaks, and omit fields that cannot be verified.

## Future features

New capabilities may be added incrementally after the public baseline. Each feature needs an issue, explicit data-access review, tests, migration notes, and backward-compatible output where practical. Networking or new permissions require a new consent and security review.

## Non-goals

- Replacing Codex or ChatGPT
- Estimating limits Codex did not return
- Exact per-application billing allocation
- Remote analytics
- Account management or credential handling
- Publishing local proof media or real account samples
