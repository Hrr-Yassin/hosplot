# User guide

Open GNOME's top-right Quick Settings panel. **Mobile Hotspot** appears in the
same grid as Wi-Fi and Bluetooth. Click the tile to turn sharing on or off;
active local sessions can switch power directly without an administrator prompt.
The checked tile uses the GNOME accent, shows a hotspot icon and lights the panel
indicator green only when systemd is active and the AP reports running. The
panel indicator remains visible with an offline icon while sharing is off. Starting
and stopping disable the control. Open its arrow menu for the actual phase.

The menu shows the phase and connected-device count. Click the device count to
open the connected-device dashboard, or choose Hotspot Settings. Counts represent associated
Wi-Fi stations, not remembered DHCP leases. Unknown means the AP is not running
or its control socket could not be queried. Updates arrive about every two seconds.

Choose **Hotspot Settings** to open the native settings window. Turn sharing off
before editing the network name and password. Network names support 1–32 UTF-8
bytes; passwords require 8–63 printable ASCII characters. Edited values cannot
begin or end with whitespace. Leave the password blank to keep the existing key.
Save, authorize the change, then turn sharing on. Saved passwords are never shown
or read back. An edit does not restart the hotspot automatically.

Disabling the extension, closing settings, or logging out leaves the hotspot's
system service running. Use the tile or `sudo fedora-mobile-hotspot stop` to stop it.
After controller recovery, reopen settings or wait for the next poll. A request
already authorized can complete even if its window is closed.

## Connected devices and policies

The settings window lists associated stations and saved device history. Expand a
device to see its MAC address, optional DHCP name/IPv4, measured upload/download
rates and totals, and observed connection duration. Unavailable measurements are
shown explicitly. Disconnected devices remain listed so their policies can be edited.
Names are device-supplied, and a locally administered MAC may be randomized.

Use **Disconnect** for an immediate hostapd deauthentication (reconnection is
allowed). Toggle **Block this MAC address** and choose **Apply policy** for a
persistent block; clear it and apply to unblock. Set upload/download limits in
kbit/s and the combined quota in bytes. Zero disables that limit. Quotas count
existing usage until **Reset usage**, and do not reset on a calendar schedule.
The quota action either blocks reassociation or disconnects the station while
continuing to deny unicast traffic. Raise/remove the quota or reset usage to
restore access; an explicit Block remains until you clear it.

Device edits require administrator authorization, briefly cached by Polkit.
Policies and usage survive service restarts; the monitor keeps running with the
settings closed. Use a stable private MAC for this SSID: randomization or spoofing
can evade policies, and device names do not establish identity. Bandwidth limits
use packet policing rather than queued shaping. Totals include interface overhead
and local traffic, exclude per-receiver broadcast accounting, and can have discovery
or crash-checkpoint gaps. See [the detailed implementation and limits](DEVICE_MANAGEMENT.md).

## Upstream Wi-Fi and hardware limits

The engine shares the current NetworkManager Wi-Fi connection through a hostapd
AP, dnsmasq DHCP/DNS and IPv4 NAT. No upstream SSID is hardcoded. It retains the
original single-radio design and regulatory restrictions.

When the current channel forbids AP transmission, startup can temporarily clone
the active NetworkManager profile and pin it to an allowed 2.4 GHz access point
with the same SSID. Saved profiles are not edited. Authentication must succeed
with available credentials; enterprise agent-held secrets can require interaction.
Fallback briefly interrupts upstream Wi-Fi and limits sharing to 2.4 GHz. Set
`auto_fallback = no` in `/etc/fedora-mobile-hotspot.conf` to disable it.

Stopping restores the original profile only if the temporary profile is still
active. A network manually chosen by the user remains selected. Failed restoration
retains recovery data in `/run/fedora-mobile-hotspot/state.json`; retry
`sudo fedora-mobile-hotspot cleanup`. Temporary profiles disappear on NetworkManager
restart. Runtime state remains after service stops for diagnosis.

A single-channel adapter cannot share a prohibited 5 GHz channel; a 5 GHz-only
upstream may require another adapter. Upstream channel changes can reconnect
clients. Startup chooses a different private subnet if the configured subnet
conflicts with LAN/VPN routes. Runtime subnet changes or moving upstream to another
physical adapter require a deliberate stop/start. IPv6 sharing is not configured.
Complete captive portals on the laptop first; network policy and VPN kill switches
can still block sharing. Hardware behavior cannot be identical to Windows on every
router and driver.

## Troubleshooting

| Symptom | Action |
| --- | --- |
| Tile missing | Check `gnome-shell --version`, log out/back in, enable the extension; only Shell 50 is declared supported. |
| Controller unavailable | Re-run the desktop installer; inspect `journalctl -u fedora-mobile-hotspot-control.service -b`. |
| Authorization denied/cancelled | Use the active local session. Power needs no prompt; settings/device edits require an administrator. Site Polkit rules can override defaults. |
| Cannot save | Turn sharing off; check name/password lengths, surrounding whitespace and config symlinks. |
| Failed/degraded/waiting upstream | Connect to upstream Wi-Fi and run the diagnostics below. A service being active does not prove the AP is ready. |
| Device monitor error | Check nftables/iproute-tc/hostapd and the controller journal. A restrictive policy enforcement failure stops the AP. |
| Device count unknown | Wait for running phase; check hostapd's control socket and engine journal. |
| Phone connects without Internet | Check captive portal, VPN rules, DNS, firewall and upstream connectivity. |

```bash
fedora-mobile-hotspot status
sudo fedora-mobile-hotspot doctor
sudo fedora-mobile-hotspot selftest
sudo journalctl -u fedora-mobile-hotspot -n 60 --no-pager
journalctl --user -b --no-pager
```

`doctor` makes read-only diagnostic queries and network probes. Do not use
`doctor --live` during normal operation: it creates a test Wi-Fi interface.
`selftest` checks an already-running hotspot; ICMP can fail on networks that block it.
Inspect logs locally and redact identifying information before sharing them.

## Manual acceptance testing in a maintenance window

1. Confirm existing CLI configuration and current sharing work before installing.
2. Schedule downtime, stop the AP, and install both engine and desktop updates.
   Start from Quick Settings; confirm On, accent color, icon and station state.
3. Toggle off/on repeatedly without authentication dialogs. Cancel a device-policy
   authorization request; confirm no policy change. Check inactive/remote session
   denial and site Polkit overrides using a separate test account.
4. Deliberately stop sharing; save a new SSID/key, start it, and connect a phone.
   Check DHCP, DNS, Internet access and station count, then disconnect the phone.
5. Confirm invalid inputs are rejected and empty password preserves the key.
6. Disable/re-enable the extension and reopen settings; the service stays running.
7. Restart only `fedora-mobile-hotspot-control.service`; verify UI recovery within
   a polling interval. Then, during planned downtime, test engine stop/start and
   original upstream profile restoration.
8. Test unavailable upstream Wi-Fi and a restricted channel on suitable hardware;
   confirm an informative phase/notification and recovery when Wi-Fi returns.
9. Log out/back in and reboot when convenient; verify extension registration and
   expected systemd boot behavior. Installation does not enable engine autostart.

10. Transfer data to/from a phone and compare displayed rates and counter increases.
    Disconnect it; check offline history, then reconnect and verify duration resets.
11. Block/unblock the phone. Confirm association denial and recovery. Set separate
    upload/download limits; measure with iperf3 across the AP, including UDP loss.
12. Set a small quota, exercise both quota actions, reset usage, and verify recovery.
    Restart only the controller, then the AP: policies/totals must remain. Test
    controller crash with a quota near exhaustion: kernel rules must still drop traffic.
13. On a test device, change its private MAC and observe a distinct record. Verify
    missing DHCP names/static-IP information are labelled unavailable. Confirm AP
    client isolation with two phones and the actual Wi-Fi driver.

These hardware and real-Polkit checks require interaction and planned connectivity
changes. Automated tests do not substitute for them.

The power switch remains on while the service is active but waiting for upstream,
degraded, or in error; select it to stop the service. The subtitle says “Needs
attention”; the panel icon is green only while active/running. Device policy fields
preserve unsaved edits across polls and refresh after successful Apply or Reset.
