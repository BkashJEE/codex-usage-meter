# Privacy

## Promise

Codex Usage Meter is local-only. It does not send analytics, usage snapshots, prompts, histories, or identifiers to the maintainer or any third-party endpoint.

## Authoritative provider data

The backend starts the user's local Codex CLI app-server and requests:

- `account/rateLimits/read`
- `account/usage/read`

The public response sent to the desktop UI contains normalized limit percentages, reset timestamps, plan type when supplied, aggregate account tokens when supplied, and a fetch timestamp.

## Local estimate

To attribute locally recorded usage, the plugin opens local databases in SQLite read-only mode.

From Codex it selects only:

- `source`
- aggregate row count
- aggregate `tokens_used`
- rows where `model_provider = 'openai'`

From Hermes it selects only:

- aggregate session count
- aggregate input/output/cache token counters
- rows where `billing_provider = 'openai-codex'`

Source metadata is converted to fixed public labels. Raw source JSON is never returned to the UI.

## Explicit exclusions

The implementation does not select, parse, return, log, or transmit:

- prompts or responses
- titles
- message content
- project or workspace paths
- session IDs or thread IDs
- user identity fields
- authentication files
- OAuth tokens, API keys, cookies, or passwords
- attachments or media

The Codex home path is used only inside the backend to locate the read-only aggregate database and is not returned in the API response.

## Network behavior

The plugin does not implement outbound analytics or telemetry. Renderer requests stay in the plugin's authenticated Hermes backend namespace. Codex CLI may communicate with OpenAI under the user's existing Codex login as part of its normal account APIs.

## Error handling

Unexpected backend errors are replaced with generic user-safe messages. Local paths and process details are not returned to the renderer.

## Repository release guard

`scripts/privacy_audit.py` rejects private databases, logs, generated media, attachments, user-home paths, common credential formats, temporary QA fixtures, and unknown binary files. CI runs this audit on each push and pull request.

This scanner is a release guard, not a complete guarantee. Every release still requires human review of the Git diff and packaged archive.
