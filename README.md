# Hosplot

**Share the Wi-Fi network you are connected to as a hotspot, with a single Wi-Fi adapter.**

Hosplot turns a Linux laptop into a small, isolated access point while it stays connected to Wi-Fi.
It consists of a system service with a command line and a GNOME Shell extension that controls it
from Quick Settings.

<p>
  <img src="docs/images/quick-settings.png" alt="Hosplot in GNOME Quick Settings, with a QR code for connecting a phone" height="340">
</p>

## Features

- **One adapter is enough**: receives and shares Wi-Fi on the same radio, and follows channel changes.
- **Keeps sharing when you roam**: if your laptop moves to a channel where a hotspot is not allowed,
  Hosplot returns it to 2.4 GHz, or waits and resumes by itself.
- **Isolated guests**: devices reach the Internet, but not your home network, your computer or each other.
- **Easy to join**: scan a QR code from Quick Settings.
- **Device control**: see who is connected and how much they use; set speed limits and quotas, or block them.
- **Secure by default**: every installation gets its own random Wi-Fi password.

## Requirements

| | |
| --- | --- |
| Wi-Fi adapter | Must support client and access point mode **at the same time** (see below) |
| System | systemd, NetworkManager, hostapd, dnsmasq, nftables; firewalld is supported but optional |
| Desktop | GNOME Shell 50 or 51 for the extension. The command line works without GNOME |
| Tested on | Fedora 45 Workstation with an Intel adapter (`iwlwifi`) |

Other distributions and adapters may work but have not been tested. Check yours with `iw phy`: one line
under *valid interface combinations* must contain both `managed` and `AP` and allow a total of at least 2.
`sudo hosplot doctor` checks this and everything else for you.

## Installation

### From source

```bash
sudo dnf install make iw iproute iproute-tc NetworkManager nftables hostapd dnsmasq polkit \
    python3-dbus python3-gobject python3-qrcode
git clone https://github.com/Hrr-Yassin/fedora-hosplot.git
cd fedora-hosplot
sudo bash install.sh
bash install-extension.sh
```

Log out and back in, then enable the extension:

```bash
gnome-extensions enable hosplot@hrr-yassin.github.io
```

### As an RPM package

The repository contains everything needed to build Fedora packages, locally or on COPR.
See [Packaging](docs/PACKAGING.md).

### Upgrading from fedora-mobile-hotspot

Hosplot is the new name of this project. Install it as above, then remove the former version with
`sudo bash scripts/remove-legacy.sh`. Your network name, password and device rules are imported
automatically. The former public default password is replaced by a random one.

## Usage

Click **Hotspot** in Quick Settings to start or stop sharing, and open its arrow menu for the QR code and
settings. The same from a terminal:

| Command | Purpose |
| --- | --- |
| `sudo hosplot start` / `stop` | Start or stop sharing |
| `hosplot status` | Show the current state |
| `sudo hosplot credentials` | Show the network name and password |
| `sudo hosplot configure` | Change the name, password and other settings |
| `sudo hosplot doctor` | Check the adapter, the drivers and the configuration |
| `sudo hosplot selftest` | Check a running hotspot |

Settings are stored in `/etc/hosplot.conf`. All of them are described in the [user guide](docs/USER_GUIDE.md).

## Security

- The Wi-Fi password is random, stored in a file only root can read, and never passed on a command line.
- nftables rules keep guests away from private networks and from services on your computer. If the rules
  cannot be applied, the hotspot does not start. Use `sudo hosplot configure --allow-lan yes` to let
  guests reach your local network.
- The extension has no privileges. It talks over D-Bus to a small root service, where Polkit authorizes
  every request: switching sharing on or off and showing the QR code need an active local session, and
  changing settings needs an administrator. The QR code contains the Wi-Fi password, so programs running
  in your session can read it; you can [require authentication](docs/USER_GUIDE.md#protecting-the-qr-code).

Blocking and limits identify devices by MAC address, which a determined user can change. To report a
vulnerability, see [SECURITY.md](SECURITY.md).

## Limitations

- Only Wi-Fi can be shared, not a wired connection, and only IPv4.
- With most adapters the hotspot must use the same channel as your own connection. Where regulations
  forbid a hotspot on your 5 GHz channel, both use 2.4 GHz while sharing.
- The hotspot uses Wi-Fi 4 (802.11n) with 20 MHz channels, which limits its speed.

## Documentation

[User guide](docs/USER_GUIDE.md) ·
[Installation and removal](docs/INSTALLATION.md) ·
[Troubleshooting](docs/TROUBLESHOOTING.md) ·
[Device management](docs/DEVICE_MANAGEMENT.md) ·
[Architecture](docs/ARCHITECTURE.md) ·
[Packaging](docs/PACKAGING.md) ·
[Changelog](CHANGELOG.md)

## Development

```bash
make check                            # unit tests, no privileges needed
python3 -B tests/kernel_firewall.py   # real packets through the guest isolation rules
python3 -B tests/kernel_devices.py    # real packets through limits, quotas and blocking
dbus-run-session -- python3 -B tests/private_bus.py
dbus-run-session -- env HOSPLOT_PRIVATE_BUS_TEST=1 bash tests/run-shell-smoke.sh
```

The tests use private network namespaces and buses, and never touch a running hotspot.

## License

Hosplot is free software, licensed under the [GNU GPL version 3 or later](LICENSE).
