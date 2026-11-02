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

The daemon follows upstream channel changes and retries when a compatible network returns. A change of upstream channel may reconnect hotspot clients. At startup it chooses another private subnet if the configured subnet overlaps LAN/VPN routes. Runtime subnet changes and moving the upstream to another physical adapter require stop/start. IPv4 sharing is supported; IPv6 sharing is not configured. Captive portals must be completed on the laptop first; network policies or VPN kill switches can still block forwarding.

## Verification

```bash
python3 -B -m unittest -v test_hotspot.py
sudo fedora-mobile-hotspot doctor
sudo fedora-mobile-hotspot selftest
sudo journalctl -u fedora-mobile-hotspot -n 60 --no-pager
```

Unit tests simulate NetworkManager, regulatory restrictions, activation failure, rollback, routing conflicts, and startup readiness. `selftest` checks host services; connect a phone and test DHCP, DNS, Internet, and stop/restart separately. A successful ping is not guaranteed on networks that block ICMP.

## GNOME Shell 50 desktop controls

A native GNOME 50 extension adds **Mobile Hotspot** to the Quick Settings grid
alongside Wi-Fi and Bluetooth. It provides ON/OFF, service/AP status, associated-device
count, error notifications, and a native settings window for SSID and a masked new
password. Changes require administrator authorization through Polkit. Stored keys
are never returned to the desktop. The existing hotspot engine remains responsible
for all networking; its code structure is unchanged by the English translation.

For an already-installed working engine:

```bash
sudo dnf install python3-dbus python3-gobject gtk4 libadwaita polkit gnome-extensions-app
sudo bash install-desktop.sh
bash install-extension.sh
```

Log out and back in, then:

```bash
gnome-extensions enable mobile-hotspot@fedora-mobile-hotspot.local
```

The desktop installer does not restart or reconfigure the hotspot. The original
`install.sh` is still used for a fresh engine installation or a scheduled upgrade
of the translated CLI, and refuses to replace a running engine.

- [Architecture and security boundaries](docs/ARCHITECTURE.md)
- [Dependencies, installation, testing, rollback and removal](docs/INSTALLATION.md)
- [Usage, hardware limits, troubleshooting and manual acceptance tests](docs/USER_GUIDE.md)
- [Change history](CHANGELOG.md)

Development checks (no live service changes):

```bash
python3 -B -m unittest -v test_hotspot.py
python3 -B -m unittest discover -s tests -v
dbus-run-session -- python3 -B tests/private_bus.py
```

Only GNOME Shell 50 is declared supported. Placement follows GNOME's Quick Settings
ordering. Settings edits require sharing to be off; they apply on the next start.
Real wireless behavior, actual Polkit dialogs and reboot behavior require the manual
maintenance-window tests in the user guide.
