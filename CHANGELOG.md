# Changelog

All notable changes follow semantic versioning.

## 0.2.1 - 2026-08-11

### Added

- Authoritative Codex rate-limit windows and account aggregate token totals.
- Privacy-safe local source attribution from aggregate-only read-only queries.
- Hermes Desktop status-bar popup with hover/click behavior.
- Reduced-motion-safe, softly glowing rounded-perimeter runner.
- Idempotent installer with dependency checks, verified enablement, backups, and rollback.
- Reversible uninstaller.
- Public privacy, security, contribution, onboarding, and product documentation.
- Automated release-tree privacy scanner and CI workflow.

### Security

- Backend routes require Hermes' authenticated plugin namespace.
- Unexpected errors are converted to generic messages without local paths.
- Local attribution failures no longer block official provider limits.
