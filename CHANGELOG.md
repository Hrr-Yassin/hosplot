# Changelog

## Unreleased — GNOME Shell 50 desktop integration

- Record the supplied directory as a local baseline commit on `main`; no Git
  metadata was present. Preserve all supplied code, including pre-existing changes
  relative to the `.original` reference. Create `feature/gnome-50-hotspot`.
- Translate engine CLI output, diagnostics, errors, comments and historical-reference
  text into English without changing engine control flow or existing configuration.
- Add native GNOME 50 Quick Settings indicator/toggle, status/device menu and
  libadwaita settings window with SSID and masked new-password controls.
- Add a root system D-Bus controller with per-sender Polkit checks, asynchronous
  workers, fixed CLI commands, credential-free status, associated-station counts,
  and atomic private configuration edits while the hotspot is stopped.
- Add separate desktop/controller installers, per-user extension backups, and staged
  installation support. Keep engine/firewall installation separate.
- Add backend, staged-installation, private-D-Bus and isolated GNOME lifecycle tests.
- Document architecture, trust boundaries, installation, operation, limitations,
  troubleshooting, verification, removal and maintenance-window acceptance tests.
- Do not install into the host or restart the working hotspot during development.
  No remote push or history rewriting performed.
