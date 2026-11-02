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
