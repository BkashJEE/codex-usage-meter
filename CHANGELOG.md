# Changelog

All notable changes follow semantic versioning.

## 0.2.1 - 2026-08-11

### Added

- Authoritative Codex rate-limit windows and account aggregate token totals.
- Privacy-safe local source attribution from aggregate-only read-only queries.
- Hermes Desktop status-bar popup with hover/click behavior.
- Reduced-motion-safe, softly glowing rounded-perimeter runner.
- Transactional staged installer with dependency checks, release-integrity verification, exact enablement readback, backups, rollback, symlink protections, verified no-op updates, and downgrade protection.
- Reversible uninstaller.
- Public privacy, security, contribution, onboarding, and product documentation.
- Automated release-tree privacy scanner, deterministic checksums, and cross-platform CI workflow.

### Security

- Backend routes require Hermes' authenticated plugin namespace.
- Unexpected errors are converted to generic messages without local paths.
- Local attribution failures no longer block official provider limits.
- Installer and uninstaller subprocesses receive a reduced environment allowlist instead of unrelated environment secrets.
