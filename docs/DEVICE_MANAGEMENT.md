# Device management and implementation limits

Open Quick Settings → Hotspot arrow → Hotspot Settings → Controls. The devices
section includes current stations and saved history. Expand a device for its MAC,
DHCP name and IPv4 address, measured upload/download rates, separate byte totals,
observed connection duration, and graphical policy controls. Offline history stays
visible so a blocked device can be unblocked before reconnecting.

## Controls

- **Disconnect** sends hostapd `deauthenticate`. A device can reconnect immediately;
  use Block for a lasting restriction.
- **Block this MAC address** and **Apply policy** install ingress/egress nftables
  drops, add hostapd's dynamic deny ACL, and deauthenticate an associated station.
  Clear the switch and apply to unblock it. This does not change other device limits.
- Upload and download limits use decimal **kbit/s** (1000 bits/s); zero removes a
  limit. Maximum is 10,000,000 kbit/s. These are `tc` token-bucket policers, with
  roughly 100 ms burst allowance (minimum 1600 bytes), not latency-aware queued
  shaping. Excess packets drop; TCP backs off, and UDP applications can lose data.
- Quotas are entered in **MB** (10^6 bytes), combine both directions, and last until
  manually reset. Maximum is 10^15 bytes. Zero means unlimited. Existing measured lifetime
  usage counts toward a newly set quota; reset first for a fresh allowance.
- At quota exhaustion, the kernel blocks further unicast traffic immediately.
  **Block** also adds the MAC to hostapd's deny ACL; **Disconnect** deauthenticates
  it on monitor passes and permits reassociation, but the exhausted quota still
  prevents data access. Increase/remove the quota or **Reset usage** to restore
  access. Resetting usage does not clear an explicit Block switch.
- **Apply policy** persists every field, including the Block switch. The saved
  policy summary shows what the backend currently holds; editor values stay in
  place during refresh so unsaved edits are not overwritten by telemetry.

Administrator authorization is required for these changes, cached briefly by
Polkit (`auth_admin_keep`). Read access and power switching require an active local
session. Showing the Wi-Fi password requires the user's own password. Remote and inactive sessions are denied by default. Permission applies
to applications acting as that session's user; the extension has no exclusive
identity. No sudoers rule, setuid helper, generic root command API or passwordless
administrator grant is installed.

## Tracking and accounting

The controller runs independently of the extension and polls approximately every
two seconds. hostapd `all_sta` is the association source, not the DHCP lease file.
Leases supply optional names and IPv4 addresses only when the station is present,
the lease is current, and the address belongs to the actual AP subnet. Hostnames
are unverified device-supplied labels, never interpreted as markup or commands.
Static-IP clients still have MAC policies and counters, but can have no known IPv4.

Each known MAC has named upload/download counters in the project's **netdev
hosplot_devices** nftables table. Ingress matches Ethernet source MAC and egress
matches destination MAC on the AP interface. A shared named quota object across
both hooks enforces the combined allowance in the kernel, even if the controller
crashes. MAC matching covers IPv4, IPv6 and other EtherTypes without depending on
DHCP addresses. IPv6 Internet sharing remains unsupported by the original engine.

The original hotspot's NAT/firewalld objects are separate. Only this table is
replaced, atomically. `tc clsact` filters use software `flower` matching with
source MAC on ingress and destination MAC on egress. Priorities **49000–49511**
are reserved on the dedicated AP interface; existing root queue disciplines and
other priorities are preserved. Do not attach competing policy filters there.
Client isolation (`ap_isolate=1`) prevents intra-BSS station forwarding that might
otherwise bypass host-interface accounting, subject to driver support.

Counters measure traffic at these kernel hooks, not application payload or ISP
billing. They include protocol overhead and local traffic. Broadcast/multicast
copies cannot be assigned reliably to individual receivers and are excluded from
per-device download totals. Ingress policing runs before the nft ingress hook;
egress policing runs after nft egress. Thus upload packets dropped by `tc` are
not counted, while download packets later dropped by `tc` are counted. Counters
before the quota rule include attempted packets dropped by an exhausted quota.
An explicit MAC block drops before accounting. This is measured interface traffic,
not a claim of successfully delivered application bytes.

Rates are counter differences divided by monotonic elapsed time, shown in **B/s**
with decimal kB/MB/GB units. A first sample, stopped AP, or failed query gives
**Unavailable**, not a fabricated zero. Duration is observed association time
since this monitor first saw the station; controller restarts and reconnects reset
it. Associations that disappear and return entirely between polls cannot be detected.
New, previously unknown MACs are accounted only after their first discovery pass.

## Persistence and recovery

Policies, totals, and optional device history are atomically checkpointed to
`/var/lib/hosplot/devices.json` (0600, directory 0700). A file lock
serializes the daemon and startup helper. Both directions initialize kernel
counters with saved cumulative totals. Existing live counters are read before
rebuilding, preserving usage across controller restarts. Saved quota consumption
is capped at its threshold when constructing kernel objects, while full totals
remain visible. Rebuilding from a snapshot can miss packets between the read and
transaction; power loss can lose traffic since the last checkpoint. This is not a
billing-grade, tamper-proof or exact durable accounting system.

The updated engine runs the installed `prepare.py` helper **before launching
hostapd**, including AP recovery. It restores counters, quotas, bandwidth filters,
and a deny-MAC file before stations can associate. Preparation failure prevents
AP startup. The controller is enabled at boot and restarted on failure. Existing
kernel rules continue enforcing saved policies while it restarts. Interface-index
changes, missing nft tables, service stops, and hostapd recovery are reconciled.
Monitor failures make device state unavailable; if any restrictive policy exists,
the controller stops the AP instead of claiming that enforcement still works.
Only slow answers from systemd are tolerated, for three passes, because the rules in
the kernel remain active meanwhile.
An external administrator can alter/delete rules, disable services, or edit state;
this system cannot defend against root.

There is a bounded history of 512 MACs, with no automatic policy deletion. At that
limit new addresses cannot be tracked. Archive state during maintenance rather
than deleting active policy records. There is no automatic quota calendar/reset,
per-user identity, DNS fingerprinting, or automatic merging of randomized MACs.
A locally administered MAC is labelled as potentially randomized, which is a hint,
not proof. MAC spoofing/randomization can evade policies: use a stable private MAC
for this SSID, a private WPA key, and stronger network authentication when identity
assurance is required. This dashboard cannot prove a person's or hardware's identity.

## References

Implementation uses the [nftables netdev hooks, counters and named quotas](https://netfilter.org/projects/nftables/manpage.html),
[`tc flower`](https://man7.org/linux/man-pages/man8/tc-flower.8.html),
[`tc police`](https://man7.org/linux/man-pages/man8/tc-police.8.html), and
[Polkit action defaults](https://www.freedesktop.org/software/polkit/docs/latest/polkit.8).
These references describe the underlying primitives; hardware acceptance tests are
still necessary for the actual Wi-Fi driver and hostapd installation.

Device reads use the last published monitor snapshot and never wait for monitor
commands or the policy file lock. Saved devices show “Hotspot off” when monitoring
is inactive without an error; monitoring errors show “Status unavailable”. Policy
controls refresh from saved data after successful actions and preserve unsaved edits.
