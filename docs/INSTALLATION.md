# Installation and removal

Target: Fedora Workstation with GNOME Shell 50 (tested host: Fedora 44, Shell 50.6).
Run commands from the project directory. No installer downloads code or enables the
hotspot automatically. No commands here push Git history.

## Dependencies

```bash
sudo dnf install python3 python3-dbus python3-gobject gtk4 libadwaita polkit gnome-shell gnome-extensions-app iw iproute NetworkManager hostapd dnsmasq nftables
```

For development checks, also install `nodejs` and `dbus-daemon`.

## Existing working engine

If `/usr/local/sbin/fedora-mobile-hotspot` is already installed, leave it running
and add the desktop components directly:

```bash
sudo bash install-desktop.sh
bash install-extension.sh
```

The desktop installer installs only the root controller, D-Bus activation and
policy files, Polkit actions, and its separate systemd unit. It reloads systemd
and restarts an already-running **controller** for upgrades. It does not invoke
the hotspot engine, alter its configuration or change its firewall rules.
Activation starts the controller on first use; no `systemctl enable` is required.
The per-user extension installer backs up an existing copy under
`~/.local/share/gnome-shell/mobile-hotspot-backups/` (or your XDG data directory).

Log out and back in to register the extension, then run:

```bash
gnome-extensions enable mobile-hotspot@fedora-mobile-hotspot.local
```

For an extension update, disable it before running the user installer and then
log out and back in. GNOME 50 Wayland cannot reload Shell using Alt+F2 `r`.

## Fresh engine installation or English CLI upgrade

The original engine installer refuses to upgrade a running hotspot. Schedule a
maintenance window; stopping interrupts connected devices. For a fresh installation,
or after deliberately stopping the engine during maintenance:

```bash
sudo bash install.sh
sudo fedora-mobile-hotspot configure
sudo bash install-desktop.sh
bash install-extension.sh
```

Log out/back in, enable the extension as above, and start sharing from Quick Settings.
`install.sh` preserves existing config, saves `.previous` installed scripts/unit,
installs the `hotspot0` unmanaged udev rule and prepares firewalld. It remains separate
because firewall preparation can affect networking. Custom `ap_iface` values require
a matching unmanaged udev rule. Configure interactively rather than passing a key
in CLI arguments, which would expose it through process listings or shell history.

## Verification without changing the live hotspot

```bash
python3 -B -m unittest -v test_hotspot.py
python3 -B -m unittest discover -s tests -v
dbus-run-session -- python3 -B tests/private_bus.py
bash -n install.sh install-desktop.sh install-extension.sh tests/run-shell-smoke.sh
systemd-analyze verify data/fedora-mobile-hotspot-control.service
```

The Python suite includes staged installation into a temporary `DESTDIR`; it does
not install into the host. Private-bus tests fake both Polkit and the controller,
exercise real method dispatch and restart, and never connect to the system bus.
The engine regression tests mock network and service commands.

Optional isolated GNOME UI test (requires GNOME 50 test tooling and a working render
node; it uses its own Shell session and redirects the system bus to a private bus):

```bash
dbus-run-session -- env FMH_PRIVATE_BUS_TEST=1 bash tests/run-shell-smoke.sh
```

It tests Quick Settings creation, disable/enable lifecycle, and actual GTK/libadwaita
preferences construction and cleanup with the controller unavailable, without accessing
the real hotspot. It does not validate live Wi-Fi or
real administrator authentication. See USER_GUIDE.md for manual acceptance checks.

After installation, these read-only commands help diagnose packaging:

```bash
gnome-extensions info mobile-hotspot@fedora-mobile-hotspot.local
systemctl status fedora-mobile-hotspot-control.service
journalctl -u fedora-mobile-hotspot-control.service -b --no-pager
```

## Uninstall the desktop integration

As the desktop user:

```bash
gnome-extensions disable mobile-hotspot@fedora-mobile-hotspot.local
rm -r -- "${XDG_DATA_HOME:-$HOME/.local/share}/gnome-shell/extensions/mobile-hotspot@fedora-mobile-hotspot.local"
```

Then remove only the desktop controller:

```bash
sudo systemctl stop fedora-mobile-hotspot-control.service
sudo rm -- /usr/share/dbus-1/system-services/org.fedoraproject.MobileHotspot1.service
sudo rm -- /etc/dbus-1/system.d/org.fedoraproject.MobileHotspot1.conf
sudo rm -- /usr/share/polkit-1/actions/org.fedoraproject.mobile-hotspot.policy
sudo rm -- /etc/systemd/system/fedora-mobile-hotspot-control.service
sudo rm -r -- /usr/local/lib/fedora-mobile-hotspot
sudo systemctl daemon-reload
```

The hotspot engine, configuration, firewall objects, user extension backups and
running hotspot remain available. Do not restart the system D-Bus daemon.

To remove the engine as well, schedule downtime, run
`sudo fedora-mobile-hotspot stop` first, then `sudo systemctl disable fedora-mobile-hotspot.service`.
Remove the two installed `fedora-mobile-hotspot` scripts, its systemd service and
`/etc/udev/rules.d/80-fedora-mobile-hotspot.rules`, then reload systemd and udev rules.
Archive `/etc/fedora-mobile-hotspot.conf` privately or explicitly delete it. Review
firewalld policy `fmh-out` and zone `fmh` before removing them; only remove project-owned
objects after confirming no other configuration uses them. Preserve `.previous`
files until you no longer need rollback. No automatic removal touches shared firewall
state or credentials.
