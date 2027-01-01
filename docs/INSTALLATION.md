# Installation, updates and removal

The [README](../README.md#installation) describes the first installation. Packages are covered in
[Packaging](PACKAGING.md).

## What is installed

`install.sh` copies the files below and starts only the controller service. It does not start the hotspot,
and the hotspot does not start at boot unless you run `sudo systemctl enable hosplot`.

| From source | RPM | Purpose |
| --- | --- | --- |
| `/usr/local/bin/hosplot` | `/usr/bin/hosplot` | Command line and hotspot engine |
| `/usr/local/lib/hosplot/` | `/usr/lib/hosplot/` | Controller service |
| `/etc/systemd/system/` | `/usr/lib/systemd/system/` | `hosplot.service`, `hosplot-control.service` |
| `/etc/dbus-1/system.d/` | `/usr/share/dbus-1/system.d/` | Permission to own the D-Bus name |
| `/etc/udev/rules.d/` | `/usr/lib/udev/rules.d/` | Keeps NetworkManager away from `hotspot0` |
| `/etc/firewalld/` | `/usr/lib/firewalld/` | `hosplot` zone and `hosplot-out` policy |
| `/usr/share/{dbus-1,polkit-1}/` | same | D-Bus activation and Polkit actions |

Created while running: `/etc/hosplot.conf` (settings and password), `/var/lib/hosplot/` (device rules and
usage) and `/run/hosplot/` (temporary state).

## Updating

```bash
sudo hosplot stop
git pull
sudo bash install.sh
bash install-extension.sh
```

Log out and back in to load the new extension. The previous copy of the extension is kept in
`~/.local/share/gnome-shell/hosplot-backups/`.

## Upgrading from fedora-mobile-hotspot

Stop the former hotspot, install Hosplot, and then run:

```bash
sudo bash scripts/remove-legacy.sh
gnome-extensions uninstall mobile-hotspot@fedora-mobile-hotspot.local
```

On its first start, Hosplot copies `/etc/fedora-mobile-hotspot.conf` and the saved device rules. The script
keeps the originals, so delete them yourself once everything works.

## Removal

```bash
sudo hosplot stop
sudo systemctl disable --now hosplot-control
sudo make uninstall
sudo systemctl daemon-reload
sudo firewall-cmd --reload                         # if you use firewalld
gnome-extensions uninstall hosplot@hrr-yassin.github.io
sudo rm -r /etc/hosplot.conf /var/lib/hosplot      # also deletes settings and device rules
```
