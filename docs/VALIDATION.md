# Validation record

Environment: Fedora Linux 44, GNOME Shell/Mutter 50.6, Python 3.14, nftables and
iproute-tc. Tests are isolated from the host's working hotspot. No system packages,
configuration, installed extension, firewall or running hotspot were changed.
The nested GNOME compositor used its own display and private D-Bus service.

| Check | Result |
| --- | --- |
| Existing engine regression suite | 22 tests passed |
| Backend, device, engine-hook and installer suite | 28 tests passed |
| Strict device policy validation | Injection, malformed values, unknown fields, range/type rejection passed |
| Device tracking | Association flags, stale/expired leases, reconnects, observed duration, first-sample availability and monotonic rates passed |
| Persistence | Atomic mode-0600 policy/total checkpoint and restart recovery passed |
| Authorization | Private D-Bus sender checks, correct noninteractive read/power versus interactive manage flags, denial before execution for all mutating methods, authorized calls and sanitized errors passed |
| Polkit defaults | Active local read/power yes; active manage auth_admin_keep; inactive/remote no, verified from installed-source XML |
| Real kernel packets | In a fresh unprivileged user/network namespace, bidirectional counters, MAC block/unblock, shared quota exhaustion, quota persistence/rebuild and limit removal passed |
| Real tc policing | 64 kbit/s ingress and egress policers dropped excess burst packets; tc action drop counters verified |
| Engine startup ordering | Saved policies prepared before hostapd; helper failure never starts AP; client isolation and deny file passed |
| Engine preservation | All AST outside start_ap remains equivalent to e6dda45 (ignoring translated strings) |
| UI state mapping | Active/running, starting, stopping, failed, inactive, degraded/error, icons and unavailable/zero formatting passed |
| Real GNOME 50 nested compositor | Checked state and indicator visibility for power/service transitions, disable/enable lifecycle passed |
| GTK/libadwaita preferences | Populated D-Bus device dashboard and controls constructed, asynchronous refresh and cleanup passed |
| Packaging and syntax | Temporary staged controller install, user extension backup/install, all JS modules, installer bash syntax and systemd unit validation passed |

The real kernel packet test caught an nftables constraint: a quota object's initial
used value cannot exceed its limit. Rebuilds now clamp the kernel seed at the quota
threshold, retain full measured totals, and remain exhausted after restart.
The populated GTK test also uses asynchronous top-level waiting so GJS can process
promise callbacks; merely constructing a window is insufficient to test its data.

The nested compositor emits expected missing desktop-service/accessibility warnings
on the private bus. Application smoke assertions pass; these warnings do not prove
hardware or real-session authorization behavior. Development tools initially needed
permission to create nested compositor sockets outside the restricted workspace.

Not performed: live radio/client transfers, actual Polkit agent dialogs/session
switching, SELinux integration after host installation, physical-driver client
isolation, real reboot, real service crash/recovery against the installed AP, or
throughput benchmarking over Wi-Fi. See the maintenance-window checklist in
[USER_GUIDE.md](USER_GUIDE.md). Namespace packet tests validate Linux primitives,
not the target radio/driver. No authentication or wireless acceptance result is
inferred from the fake-bus tests.

Reproduce all checks using [INSTALLATION.md](INSTALLATION.md). Tests do not require
installing this project on the host. Kernel tests need unprivileged user namespaces;
GNOME smoke tests need the GNOME 50 test tool and an available renderer.
