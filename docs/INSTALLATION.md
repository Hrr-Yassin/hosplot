# Installation, updates and removal

Target: Fedora 44/45 Workstation with GNOME Shell 50/51. Run commands in the project
checkout. Upgrading the engine requires planned downtime and disconnects clients.
The development process does not install into the host or change the working AP.

## Install or update the complete feature

```bash
sudo dnf install python3 python3-qrcode python3-dbus python3-gobject gtk4 libadwaita polkit gnome-shell gnome-extensions-app iw iproute iproute-tc NetworkManager hostapd dnsmasq nftables
sudo fedora-mobile-hotspot stop     # existing installations only
sudo bash install.sh
sudo bash install-desktop.sh
bash install-extension.sh
```

For a fresh installation omit the stop command, then set a private WPA key using
`sudo fedora-mobile-hotspot configure` before starting sharing. The supplied default
key is public source code. Configure interactively so a key does not enter argv or
shell history. Existing configuration and passwords are preserved by updates.

Log out and back in on Wayland, then:

```bash
gnome-extensions enable mobile-hotspot@fedora-mobile-hotspot.local
```

Use Quick Settings to start the hotspot. The desktop installer enables and restarts
only `fedora-mobile-hotspot-control.service`; it does not enable hotspot autostart.
The controller monitors policies even when settings are closed or the extension is
disabled. The engine installer refuses to replace a running AP, saves `.previous`
copies, updates both CLI locations, installs the unmanaged `hotspot0` udev rule,
and prepares the existing firewalld policy. Custom AP interface names need a matching
unmanaged rule. Do not restart the system D-Bus daemon.

For this update install **both** engine and desktop components: the new engine's
pre-association helper hook is necessary to restore policies before clients connect.
Installing only the desktop bridge on an older engine can monitor/enforce after
startup, but cannot guarantee pre-association enforcement or client isolation.
Subsequent changes confined to the extension use only `install-extension.sh`;
disable the extension first, install, then log out/back in. The installer backs up
the previous user copy under `~/.local/share/gnome-shell/mobile-hotspot-backups/`.

## Verification

```bash
python3 -B -m unittest discover -s tests -v
python3 -B -m unittest discover -s tests -v
node tests/ui-state.mjs
dbus-run-session -- python3 -B tests/private_bus.py
python3 -B tests/kernel_devices.py
bash -n install.sh install-desktop.sh install-extension.sh tests/run-shell-smoke.sh
systemd-analyze verify data/fedora-mobile-hotspot-control.service
```

Development dependencies: `sudo dnf install nodejs dbus-daemon util-linux`.
The packet test creates its own unprivileged user/network namespace and veth pair;
it does not touch host interfaces/firewalls or require sudo. If user namespaces or
required kernel modules are disabled, use a disposable VM with them enabled.
Private D-Bus tests use a fake Polkit service and engine, not the host system bus.
Staged installer tests use temporary DESTDIRs. They do not install files on the host.

For GNOME 50/51 test tooling and a working render node:

```bash
dbus-run-session -- env FMH_PRIVATE_BUS_TEST=1 bash tests/run-shell-smoke.sh
```

This launches a nested compositor on its private test display and bus with a fake
controller. It verifies actual checked/icon state for power and service transitions,
extension lifecycle, and populated GTK device controls. It cannot validate real
Wi-Fi drivers or real Polkit dialogs. See [manual acceptance](USER_GUIDE.md).

Read-only post-install diagnostics:

```bash
gnome-extensions info mobile-hotspot@fedora-mobile-hotspot.local
systemctl status fedora-mobile-hotspot-control.service fedora-mobile-hotspot.service
journalctl -u fedora-mobile-hotspot-control.service -b --no-pager
pkaction --verbose --action-id org.fedoraproject.mobile-hotspot.power
sudo nft list table netdev fmh_devices
sudo tc -s filter show dev hotspot0 ingress
sudo tc -s filter show dev hotspot0 egress
```

## Rollback and removal

Stop sharing before removing enforcement components. Preserve a private backup of
`/var/lib/fedora-mobile-hotspot/` and `/etc/fedora-mobile-hotspot.conf` if needed.
Restore both `.previous` CLI copies and the previous engine unit together if rolling
back the engine. Restore the matching desktop backend/extension from a previous
Git revision and per-user backup. Restart the controller and log out/back in.
Older versions do not understand or enforce device policies.

Remove the desktop integration during maintenance:

```bash
gnome-extensions disable mobile-hotspot@fedora-mobile-hotspot.local
sudo fedora-mobile-hotspot stop
sudo systemctl disable --now fedora-mobile-hotspot-control.service
sudo rm -- /usr/share/dbus-1/system-services/org.fedoraproject.MobileHotspot1.service
sudo rm -- /etc/dbus-1/system.d/org.fedoraproject.MobileHotspot1.conf
sudo rm -- /usr/share/polkit-1/actions/org.fedoraproject.mobile-hotspot.policy
sudo rm -- /etc/systemd/system/fedora-mobile-hotspot-control.service
sudo rm -r -- /usr/local/lib/fedora-mobile-hotspot
sudo systemctl daemon-reload
rm -r -- "${XDG_DATA_HOME:-$HOME/.local/share}/gnome-shell/extensions/mobile-hotspot@fedora-mobile-hotspot.local"
```

The AP stop removes its dedicated interface and attached tc filters. The device
nftables table can remain without an active interface hook; remove this project-only
table using `sudo nft delete table netdev fmh_devices` if it exists. State data,
credentials, engine, user backups and NAT/firewalld installation are preserved.
Remove state explicitly only after privately archiving any needed policies/totals.
For full engine removal, also disable its service and remove its installed CLI copies,
unit, and udev rule; reload systemd and udev. Review only project-owned firewalld
zone `fmh` and policy `fmh-out` before deleting them. Never flush shared firewall state.
