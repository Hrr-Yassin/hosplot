# Fedora mobile hotspot

Share the current NetworkManager Wi-Fi connection through a hostapd AP, with DHCP/DNS and NAT. No upstream network names are hardcoded.

## Install and start

```bash
sudo bash install.sh
sudo fedora-mobile-hotspot start
sudo fedora-mobile-hotspot selftest
```

Installation updates both installed script locations and the systemd service, saves `.previous` copies, installs the default `hotspot0` unmanaged rule, and prepares firewalld. Existing hotspot credentials/configuration are preserved. If you customize `ap_iface`, adjust the udev rule to match it. Dependencies: `sudo dnf install iw iproute NetworkManager hostapd dnsmasq nftables`.

```bash
sudo fedora-mobile-hotspot configure
fedora-mobile-hotspot status
sudo fedora-mobile-hotspot stop
```

## Channel fallback

When the current channel forbids AP transmission, `start` scans for an allowed 2.4 GHz access point with the same SSID. It clones the **active profile UUID** temporarily, retaining authentication settings (including enterprise settings), pins the temporary profile to the selected BSSID, and reconnects. Saved profiles are not edited. Authentication must still succeed with the credentials available to NetworkManager; some agent-held secrets may require user interaction. If no compatible access point exists, startup fails with an explanation.

Stopping restores the original profile if the temporary profile is still active. A network selected manually by the user is left active. A failed restoration retains recovery information in `/run/fedora-mobile-hotspot/state.json`; retry `sudo fedora-mobile-hotspot cleanup`. Temporary profiles vanish when NetworkManager restarts. The runtime state is retained across service stops for diagnostics.

Automatic fallback briefly interrupts upstream Wi-Fi and limits it to 2.4 GHz while sharing. Set `auto_fallback = no` in `/etc/fedora-mobile-hotspot.conf` to disable it. Regulatory restrictions are respected. With this adapter's one-channel STA+AP limit, a 5 GHz-only network whose channel forbids AP transmission requires a second adapter. This cannot guarantee Windows-equivalent behavior on every router/driver.

The daemon follows upstream channel changes and retries when a compatible network returns. A change of upstream channel may reconnect hotspot clients. At startup it checks the configured subnet, then 10.42.1.0/24 through
10.42.254.0/24, then 192.168.0.0/24 through 192.168.255.0/24. It uses the first
candidate overlapping no non-default IPv4 route in the main table (including AP
routes), or fails clearly if none is free. Runtime subnet changes and moving the upstream to another physical adapter require stop/start. IPv4 sharing is supported; IPv6 sharing is not configured. Captive portals must be completed on the laptop first; network policies or VPN kill switches can still block forwarding.

## Verification

```bash
python3 -B -m unittest discover -s tests -v
sudo fedora-mobile-hotspot doctor
sudo fedora-mobile-hotspot selftest
sudo journalctl -u fedora-mobile-hotspot -n 60 --no-pager
```

Unit tests simulate NetworkManager, regulatory restrictions, activation failure, rollback, routing conflicts, and startup readiness. `selftest` checks host services; connect a phone and test DHCP, DNS, Internet, and stop/restart separately. A successful ping is not guaranteed on networks that block ICMP.

## GNOME Shell 50 and 51 desktop controls and device management

Check your version with `gnome-shell --version`. Shell 50 and 51 are declared
supported; Shell 49 has not been verified.

Clicking the left side of the hotspot tile in Quick Settings starts or stops
sharing for active local sessions without repeated administrator prompts. Clicking
the right arrow opens its submenu, which also includes Start/Stop Hotspot controls.
The submenu shows a compact, scannable QR code
below “Share your Wi-Fi connection”, without administrator authorization. Starting the hotspot keeps
Settings closed. The checked tile uses GNOME's accent, switches its icon,
and stays checked while the service is enabled, including degraded/error and
waiting-upstream phases. The indicator turns green only for active/running;
attention phases display “Needs attention” and can still be switched off. Settings show connected stations and saved
device policies: DHCP names, MAC/IPv4, live rates, cumulative upload/download,
observed duration, disconnect, block/unblock, bandwidth limits and combined quotas.
Saved devices display “Hotspot off” while off; monitoring failures display
“Status unavailable”. Unsaved policy edits survive polling; successful Apply policy
and Reset usage refresh the saved values. Unavailable measurements are explicit. Device changes and network properties require
briefly cached administrator authorization through a narrow Polkit/D-Bus API.

The backend uses hostapd associations/ACLs, dnsmasq leases, nftables MAC counters
and kernel quotas, and tc ingress/egress policers. Policies survive service restarts
and are restored before hostapd accepts clients. Startup selects the strongest allowed same-SSID 2.4 GHz BSSID when fallback is
needed, chooses a subnet without route overlap, and restores temporary upstream
profiles during cleanup.

Install/update during a maintenance window (omit stop on a fresh installation):

```bash
sudo dnf install python3-dbus python3-gobject gtk4 libadwaita polkit gnome-extensions-app iw iproute iproute-tc NetworkManager hostapd dnsmasq nftables
sudo fedora-mobile-hotspot stop
sudo bash install.sh
sudo bash install-desktop.sh
bash install-extension.sh
```

Log out/back in, then enable:

```bash
gnome-extensions enable mobile-hotspot@fedora-mobile-hotspot.local
```

Fresh installations should set a private key with `sudo fedora-mobile-hotspot configure`.
Install both updated engine and backend for pre-association policy enforcement.
The controller starts at boot; the AP starts only when requested unless separately
enabled by an administrator. The extension installer backs up the previous copy.

- [Architecture and authorization](docs/ARCHITECTURE.md)
- [Device controls, Linux implementation and limitations](docs/DEVICE_MANAGEMENT.md)
- [Installation, update, testing and removal](docs/INSTALLATION.md)
- [User guide and manual acceptance](docs/USER_GUIDE.md)
- [Validation results](docs/VALIDATION.md)
- [Change history](CHANGELOG.md)

Development checks (isolated from the live hotspot):

```bash
python3 -B -m unittest discover -s tests -v
node tests/ui-state.mjs
dbus-run-session -- python3 -B tests/private_bus.py
python3 -B tests/kernel_devices.py
dbus-run-session -- env FMH_PRIVATE_BUS_TEST=1 bash tests/run-shell-smoke.sh
```

Limits: MAC randomization/spoofing can evade identity-based policies; no automatic
identity merging is attempted. Bandwidth limits drop excess packets rather than
queueing them. Totals measure traffic at AP hooks, with protocol overhead, discovery
and checkpoint gaps; they are not ISP billing totals. Duration is observed by the
monitor. IPv6 Internet sharing and calendar quota resets are unsupported. Actual
radio behavior, real Polkit session handling and reboot recovery still need the
manual hardware checks documented in the user guide.
