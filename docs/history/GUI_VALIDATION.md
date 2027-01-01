# GUI repair validation — 2026-11-02

Changes fix interaction and state handling in the existing GNOME/libadwaita UI:

- The panel indicator stays visible while off or unavailable; it uses an offline
  symbolic icon then, and the hotspot icon with green color when running. The
  Quick Settings tile uses GNOME's native checked accent.
- Clicking the top-right panel opens GNOME Quick Settings. The tile switches
  power; its arrow opens controls. The device-count menu item opens preferences,
  where the connected-device dashboard lives. Opening settings only reads data.
- Power is disabled until the first status response and during transitions.
  Pending refreshes cannot overwrite a power operation, and a refresh requested
  during another refresh runs afterwards. Backend state remains authoritative.
- Dashboard mutations lock the device controls as well as network/power controls.
  A spinner and operation-specific success toasts provide feedback. Device-monitor
  failures are separated from power-controller failures. Busy, missing-controller
  and denied-authorization errors have specific messages without raw arguments.
- Device fields validate backend limit ranges. Removed records disappear, and an
  empty dashboard explains that there are no devices or saved policies.
- Both icons are supplied by Fedora's Adwaita theme; no custom icon installation
  or icon-cache update is required. The graphical test checks theme resolution.

## Reproduce

Run from the repository root:

```bash
python3 -B -m unittest discover -s tests -v
python3 -B -m unittest discover -s tests -v
node tests/ui-state.mjs
dbus-run-session -- python3 -B tests/private_bus.py
dbus-run-session -- env FMH_PRIVATE_BUS_TEST=1 bash tests/run-shell-smoke.sh > /tmp/fmh-ui-test.log 2>&1
rg -n 'passed|JS ERROR|Script failed' /tmp/fmh-ui-test.log
git diff --check
```

The 22 engine tests and 28 backend/packaging tests passed. UI state and private-bus
checks passed. The nested GNOME Shell 50.6 tests exercise the real GObject click
handlers, checked state, icon visibility/color, menu opening, dashboard navigation
callback and disable/re-enable lifecycle. The GTK test operates power, SSID/password
save, device expansion, block/unblock, both bandwidth entries, quota entry/action,
Apply policy, Reset usage and Disconnect, then checks the fake backend's resulting
state. It also verifies password clearing and actual theme icon availability.
The test backend now records device mutations rather than using no-op methods.

These checks use a private bus and fake engine/device backend. They demonstrate
UI-to-D-Bus event handling, not real Wi-Fi behavior. Nested Shell startup can emit
warnings about unavailable login1, accessibility, portals and other desktop services;
inspect the full log and distinguish these from extension/test JavaScript errors.

## Outstanding acceptance work

Manual pointer/keyboard operation of every control has **not** been performed.
Neither have real Polkit agent dialogs, live radio activation/deactivation, physical
client enforcement, installed-session Shell restart, or system reboot. The host
installation and its running hotspot were not changed. Extension packaging/install
is tested in a temporary directory, and enablement is tested in the nested Shell.
The dashboard navigation callback is tested with a spy; GTK is launched separately
on the nested display. Real settings-process launch from the installed menu remains
a manual check. Do not interpret automated event emission as manual acceptance.

Use the maintenance-window checklist in [USER_GUIDE.md](USER_GUIDE.md), including
all controls, denied/cancelled authorization, CLI-driven changes, controller restart,
logout/login and reboot. After installing, inspect:

```bash
gnome-shell --version
gnome-extensions info mobile-hotspot@fedora-mobile-hotspot.local
journalctl -b _COMM=gnome-shell --no-pager
journalctl -b -u fedora-mobile-hotspot-control.service --no-pager
pkaction --verbose --action-id org.fedoraproject.mobile-hotspot.power
```

The power policy grants active local users noninteractive access; settings and
policies retain administrator authentication. Site Polkit overrides can change
that behavior. A successful power request is not proof of a running AP: the UI
shows On only after systemd is active and the backend phase is running.
