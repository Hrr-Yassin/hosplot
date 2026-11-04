#!/usr/bin/env bash
# Install only the desktop bridge; never change or restart the hotspot engine.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
staging=${DESTDIR:-}
if [[ -z "$staging" ]]; then
    [[ $EUID -eq 0 ]] || { echo 'Run: sudo bash install-desktop.sh' >&2; exit 1; }
    [[ -x /usr/local/sbin/fedora-mobile-hotspot ]] || { echo 'Install the existing engine first using install.sh.' >&2; exit 1; }
    python3 -c 'import dbus, qrcode; from gi.repository import GLib'
    for tool in nft tc hostapd_cli; do
        command -v "$tool" >/dev/null || { echo 'Install nftables, iproute-tc and hostapd first.' >&2; exit 1; }
    done
fi
install -d -m 0755 "$staging/usr/local/lib/fedora-mobile-hotspot" \
    "$staging/usr/share/dbus-1/system-services" "$staging/etc/dbus-1/system.d" \
    "$staging/usr/share/polkit-1/actions" "$staging/etc/systemd/system"
for name in control.py service.py devices.py prepare.py; do
    install -m 0644 "backend/$name" "$staging/usr/local/lib/fedora-mobile-hotspot/$name"
done
install -m 0644 data/org.fedoraproject.MobileHotspot1.service "$staging/usr/share/dbus-1/system-services/"
install -m 0644 data/org.fedoraproject.MobileHotspot1.conf "$staging/etc/dbus-1/system.d/"
install -m 0644 data/org.fedoraproject.mobile-hotspot.policy "$staging/usr/share/polkit-1/actions/"
install -m 0644 data/fedora-mobile-hotspot-control.service "$staging/etc/systemd/system/"
if [[ -z "$staging" ]]; then
    systemctl daemon-reload
    # D-Bus notices new policy files automatically. Do not restart the system bus.
    systemctl enable fedora-mobile-hotspot-control.service
    systemctl restart fedora-mobile-hotspot-control.service
fi
printf '%s\n' 'Desktop controller installed. The hotspot engine was not restarted.' \
    'As your desktop user, run: bash install-extension.sh'
