#!/usr/bin/env bash
# Install Hosplot from source under /usr/local. Prefer the RPM package on Fedora.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
[[ $EUID -eq 0 ]] || { echo 'Run: sudo bash install.sh' >&2; exit 1; }
if rpm -q hosplot >/dev/null 2>&1; then
    echo 'The hosplot RPM is installed. Update it with dnf, or remove it first.' >&2
    exit 1
fi
for tool in make iw ip tc nmcli nft hostapd hostapd_cli dnsmasq; do
    command -v "$tool" >/dev/null || {
        echo "Missing: $tool. Install the dependencies first:" >&2
        echo '  sudo dnf install make iw iproute iproute-tc NetworkManager nftables hostapd dnsmasq polkit python3-dbus python3-gobject python3-qrcode' >&2
        exit 1
    }
done
python3 -c 'import dbus, qrcode; from gi.repository import GLib' || {
    echo 'Missing Python modules: sudo dnf install python3-dbus python3-gobject python3-qrcode' >&2
    exit 1
}
if systemctl is-active --quiet hosplot.service; then
    echo 'Turn off the hotspot before updating: sudo hosplot stop' >&2
    exit 1
fi
make --no-print-directory install PREFIX=/usr/local
udevadm control --reload-rules
systemctl daemon-reload
if systemctl is-active --quiet firewalld; then firewall-cmd --reload >/dev/null; fi
systemctl enable hosplot-control.service
systemctl restart hosplot-control.service
printf '%s\n' '' 'Hosplot is installed.' \
    '  Check this computer:   sudo hosplot doctor' \
    '  Show the Wi-Fi key:    sudo hosplot credentials' \
    '  GNOME extension:       bash install-extension.sh   (as your own user, without sudo)'
if [[ -e /etc/systemd/system/fedora-mobile-hotspot.service ]]; then
    printf '%s\n' '  Former version found:  sudo bash scripts/remove-legacy.sh'
fi
