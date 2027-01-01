# Architecture and authorization

The Python engine manages NetworkManager profile cloning, regulatory checks,
STA/AP channels, hostapd, dnsmasq, IPv4 NAT, systemd cleanup and upstream recovery.
Service startup runs preflight, scans for the strongest allowed same-SSID 2.4 GHz
BSSID when needed, and selects a private /24 with no main-table route overlap.
The same move to 2.4 GHz happens while sharing when the upstream roams to a channel
where an AP is forbidden; without an alternative the engine waits with a growing delay.
The chosen subnet is published in runtime state. Cleanup restores the original
profile only while the temporary one is still active, preserving manual changes.
The device-policy helper runs before hostapd accepts clients.

## Guest isolation

The `inet hosplot` nftables table is always loaded, with or without firewalld, before
hostapd starts; failure refuses to share. Its chains run before those of other firewalls,
and a drop is final whatever they accept later. Guests may use DHCP, DNS and ping on the
gateway address, and nothing else on the host. Forwarded traffic must come from the
hotspot subnet and, unless `allow_lan = yes`, must not go to private, shared (100.64/10),
link-local, loopback or multicast addresses. IPv6 from and to guests is dropped. New
connections towards guests are dropped. Networks with *public* addresses behind the
laptop are not recognized as local. Accepting is not final in nftables, so restrictive
third-party rules (Docker, ufw) still apply.

```text
GNOME Shell Quick Settings             GTK/libadwaita preferences
             +---------- asynchronous system D-Bus ---------+
                                    |
                   io.github.hrr_yassin.Hosplot
                   /io/github/hrr_yassin/Hosplot
                                    |
                      Polkit unique-sender check
                                    |
                 root controller + independent device monitor
                    |                  |                 |
               fixed engine CLI    hostapd/leases     nftables + tc
                    |                  |                 |
                  systemd       atomic private policy/usage checkpoint
                    |
             existing hotspot engine
                    |
          pre-association policy preparation -> hostapd
```

## D-Bus API

| Method | Input | Output | Polkit action |
| --- | --- | --- | --- |
| GetStatus | none | JSON service, phase, SSID, association count, sanitized error | read |
| GetDevices | none | JSON device records, availability and sanitized monitor error | read |
| GetConnectionQR | none | JSON SSID, password and QR matrix | share |
| SetEnabled | boolean | none | power |
| Configure | SSID, optional new password | none | manage |
| SetDevicePolicy | unicast MAC, strict policy JSON | none | manage |
| DisconnectDevice | unicast MAC | none | manage |
| ResetDeviceUsage | unicast MAC | none | manage |

Action IDs start with `io.github.hrr-yassin.hosplot.`. `read` and `power` allow
active local sessions without an authentication dialog. `share` reveals the Wi-Fi
password. It is allowed for active local sessions too, for convenience, which means that
any program in such a session can read it; a Polkit rule can require authentication. `manage` requires
`auth_admin_keep`; Polkit briefly caches authorization rather than repeatedly
prompting for each device operation. All actions deny inactive/remote callers by
default. Local administrators may override these defaults using normal Polkit rules.
Power grants only start/stop of the fixed hotspot engine; it does not grant arbitrary
systemd unit control or root execution. Every API invocation is independently
checked against the unique system-bus sender; clients cannot supply their identity.

Any application running as an authorized active local user can invoke the permitted
methods. GNOME extensions do not have a distinct trustworthy D-Bus identity. No
sudoers entries, arbitrary path/command arguments, setuid executables, `pkexec`,
or unrestricted passwordless root access are used. Only root may own the service
bus name. Policy reads do not invoke an interactive authentication agent; only
manage and share operations set Polkit's allow-interaction flag.

The GLib event loop handles D-Bus and Polkit callbacks. A bounded queue of eight
requests and a two-worker executor handle desktop requests. A separate monitoring
thread continues enforcing policies when no desktop client is open. Device operations
and the startup helper share a file lock; saved data is reloaded under it to avoid
stale writers. The monitor publishes a detached snapshot after each tick under a
separate short cache lock. GetDevices copies this cache without taking the monitor
lock or the policy file lock. Device mutations refresh the cache. Configuration/power changes retain the existing controller mutex.
The root systemd unit uses restrictive umask, private temporary storage, protected
homes, no-new-privileges, and a private state directory. It is enabled at boot,
restart-on-failure, and independently D-Bus activatable.

## Data and UI boundaries

The Shell module imports no GTK. Native `QuickMenuToggle.checked` provides the
GNOME accent background, and the panel indicator is visible and green while running. Both desktop views use tested pure state
mapping. The power controls reflect enabled service states (active/activating/reloading/refreshing).
Only active/running makes the indicator green; active attention phases remain
checked and can be switched off. Startup
and shutdown disable the power control; failures and controller unavailability
clear the active indication. Asynchronous polls also observe CLI-driven
changes. Causes cross D-Bus only as identifiers mapped to fixed texts in `control.py`. Error messages never expose raw subprocess output or credentials.

Preferences provide network properties and an expandable device dashboard. Device
labels disable markup. Rates use monotonic counter deltas; missing measurements
are JSON null and are displayed as Unavailable. Associated devices come from
hostapd records with the ASSOC flag; leases do not establish connection status.
Saved policies stay visible for disconnected devices. Closing preferences or
disabling the extension cancels pending calls and timers, but does not stop the AP
or undo an already-authorized operation.

Status replies never contain the password; only `GetConnectionQR` does. Empty input preserves the existing secret.
Configuration editing requires inactive/failed systemd state and uses engine
validation, symlink refusal, 0600 temporary files, fsync and atomic replacement.
It preserves unrelated settings and comments. Root and privileged bus monitors can
observe submitted passwords; memory-managed strings cannot be reliably zeroized.
The desktop does not claim secrecy from the administrator. Configure/power operations
through the bridge cannot serialize independent root CLI edits; avoid concurrent
administrative configuration changes.

See [device management](DEVICE_MANAGEMENT.md) for the nftables/tc implementation,
quota semantics, accounting boundaries, crash recovery and MAC identity limits.

## References

- [GNOME Quick Settings API](https://gjs.guide/extensions/topics/quick-settings.html)
- [GNOME Shell 50 Quick Settings source](https://github.com/GNOME/gnome-shell/blob/gnome-50/js/ui/quickSettings.js)
- [Polkit action defaults](https://www.freedesktop.org/software/polkit/docs/latest/polkit.8)
- [Polkit Authority API](https://www.freedesktop.org/software/polkit/docs/latest/eggdbus-interface-org.freedesktop.PolicyKit1.Authority.html)
