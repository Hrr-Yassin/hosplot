# Changelog

## 2.0.1 — 2027-01-01

- Show the QR code as soon as the Quick Settings menu opens, without asking for a password. Administrators
  can require one again; see the [user guide](docs/USER_GUIDE.md#protecting-the-qr-code).
- Record failed and refused requests in the journal of `hosplot-control`.
- Keep working after Polkit restarts, for example during a system update. Every request failed with
  "Authorization service unavailable" until the controller was restarted.

## 2.0.0 — 2027-01-01

The project is now called **Hosplot** and licensed under GPL-3.0-or-later. Commands, services, files, the
D-Bus name and the extension UUID changed. Former settings and device rules are imported automatically;
see [Installation](docs/INSTALLATION.md#upgrading-from-fedora-mobile-hotspot).

### Security

- Generate a random Wi-Fi password for every installation, and replace the former public default.
- Keep guests out of private networks and of services on the host, also when firewalld is not used.
  Set `allow_lan = yes` for the former behavior.
- Require authentication to show the password and QR code, which any local program could read before.
- Create files containing the password with private permissions from the start.
- Replace `configure --passphrase` with `--passphrase-stdin` and `--generate-passphrase`, because command
  lines are visible to all local users.
- Validate all settings that are written to hostapd and dnsmasq configuration files.

### Fixed

- Keep sharing when the laptop roams to a channel where a hotspot is forbidden. The service used to
  exit after five attempts; it now returns to 2.4 GHz, or waits and resumes.
- Use the automatically chosen subnet in the NAT rules when firewalld is not used.
- Allow 5 GHz channels 144–165 where regulations permit a hotspot.
- Do not stop the hotspot because of a single slow answer from systemd.
- Stop all activity of the extension when GNOME Shell shuts down.
- Report a failed start immediately instead of waiting for a timeout.

### Added

- RPM packages, COPR support, and a zip for extensions.gnome.org.
- `hosplot credentials`, and explanations in the extension when the service is missing, the adapter is
  unsupported, or the channel is forbidden.
- Quotas in MB instead of bytes, and decimal units for traffic.
- Warnings about ufw and Docker rules that may block guests.

## Before 2.0 — controller and engine corrections

- Separate enabled service state from running indication; allow stopping attention
  phases, display safe backend failures, and refresh saved policy controls without
  overwriting unsaved edits. Distinguish hotspot-off from monitoring errors.
- Sanitize device-operation failures and publish cached device snapshots so reads
  do not wait for monitor commands or policy locks. Keep Polkit checks unchanged.
- Wire startup to same-SSID, strongest-allowed 2.4 GHz scanning and route-aware
  subnet selection; restore temporary profiles on cleanup and stop. Remove fixed
  BSSID/channel assumptions and adapter-specific diagnostics.
- Consolidate engine tests under tests/, cover real startup paths with mocked
  commands, skip unavailable historical baselines, and remove reference/bytecode
  artifacts. Retain Shell 50 compatibility metadata pending validation of 49.

## Previous — device dashboard and persistent policies

- Create `feature/device-dashboard-policies` from clean `e10dcbc` after reviewing
  the complete project and five existing commits; preserve existing work.
- Split Polkit read/power/manage actions. Active local sessions switch power
  without prompts; configuration and device management use `auth_admin_keep`.
  Remote/inactive sessions remain denied, with unique-sender checks on every call.
- Synchronize checked state, changing/offline icons, active indicator color and
  transition sensitivity with systemd and actual AP phase.
- Add an expandable device dashboard with association status, DHCP names/IPv4,
  MAC address, measured rates/totals, observed duration and randomized-MAC hints.
- Add graphical disconnect, persistent block/unblock, upload/download policers,
  combined kernel-enforced quotas, reset usage and quota actions.
- Add private atomic policy/accounting storage, serialized pre-association
  restoration, hostapd ACL reconciliation, client isolation and fail-closed handling
  when restrictive policies cannot be enforced. Enable the independent controller
  at boot; keep AP autostart opt-in.
- Add authorization/device/engine regression tests, real isolated nftables/tc
  packet tests, pure UI-state tests and populated GNOME 50 dashboard smoke tests.
- Document networking implementation, trust model, exact update commands,
  measurement/identity limits, maintenance acceptance checks and removal.
- Correct remaining untranslated diagnostics and close the parent hostapd log FD.

## Previous — GNOME Shell 50 desktop integration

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
