#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if [[ $EUID -ne 0 ]]; then
    echo 'Run: sudo bash install.sh' >&2
    exit 1
fi
python3 -B -m unittest discover -s tests -p 'test_hotspot.py' -q
for tool in iw ip nmcli hostapd hostapd_cli dnsmasq; do
    if ! command -v "$tool" >/dev/null; then
        echo 'Install dependencies: sudo dnf install iw iproute NetworkManager hostapd dnsmasq nftables' >&2
        exit 1
    fi
done
if systemctl is-active --quiet fedora-mobile-hotspot.service; then
    echo 'Stop the current hotspot before upgrading: sudo fedora-mobile-hotspot stop' >&2
    exit 1
fi
for target in /usr/local/sbin/fedora-mobile-hotspot /usr/local/bin/fedora-mobile-hotspot; do
    if [[ -e "$target" ]]; then cp -a -- "$target" "$target.previous"; fi
    install -o root -g root -m 0755 fedora-mobile-hotspot "$target"
done
install -d -m 0755 /etc/udev/rules.d
cat > /etc/udev/rules.d/80-fedora-mobile-hotspot.rules <<'EOF'
SUBSYSTEM=="net", KERNEL=="hotspot0", ENV{NM_UNMANAGED}="1"
EOF
if [[ -e /etc/systemd/system/fedora-mobile-hotspot.service ]]; then
    cp -a /etc/systemd/system/fedora-mobile-hotspot.service /etc/systemd/system/fedora-mobile-hotspot.service.previous
fi
cat > /etc/systemd/system/fedora-mobile-hotspot.service <<'EOF'
[Unit]
Description=Fedora Mobile Hotspot (Wi-Fi sharing)
After=NetworkManager.service
Wants=NetworkManager.service

[Service]
Type=simple
ExecStart=/usr/local/sbin/fedora-mobile-hotspot run
ExecStopPost=/usr/local/sbin/fedora-mobile-hotspot cleanup
RuntimeDirectory=fedora-mobile-hotspot
RuntimeDirectoryMode=0755
RuntimeDirectoryPreserve=yes
Restart=on-failure
RestartSec=5
RestartPreventExitStatus=2
TimeoutStopSec=75
KillMode=mixed

[Install]
WantedBy=multi-user.target
EOF
udevadm control --reload-rules
systemctl daemon-reload
/usr/local/sbin/fedora-mobile-hotspot install-firewall
printf '%s\n' 'Installed. Start: sudo fedora-mobile-hotspot start' 'A 2.4 GHz fallback briefly reconnects Wi-Fi; stop restores the original profile.'
