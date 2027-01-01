#!/usr/bin/env bash
# Remove the files installed by fedora-mobile-hotspot, the former name of this project.
# Settings and device history are kept, because Hosplot imports them on its first start.
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo 'Run: sudo bash scripts/remove-legacy.sh' >&2; exit 1; }
old=fedora-mobile-hotspot
bus=org.fedoraproject.MobileHotspot1
for unit in "$old.service" "$old-control.service"; do
    systemctl disable --now "$unit" 2>/dev/null || systemctl stop "$unit" 2>/dev/null || true
done
rm -fv -- /usr/local/{bin,sbin}/"$old"{,.previous} \
    /etc/systemd/system/"$old".service{,.previous} /etc/systemd/system/"$old-control.service" \
    /etc/udev/rules.d/80-"$old".rules \
    "/usr/share/dbus-1/system-services/$bus.service" "/etc/dbus-1/system.d/$bus.conf" \
    /usr/share/polkit-1/actions/org.fedoraproject.mobile-hotspot.policy \
    /usr/local/lib/"$old"/{control,service,devices,prepare}.py
rmdir --ignore-fail-on-non-empty /usr/local/lib/"$old" 2>/dev/null || true
systemctl daemon-reload
udevadm control --reload-rules || true
if systemctl is-active --quiet firewalld; then
    firewall-cmd --permanent --delete-policy=fmh-out >/dev/null 2>&1 || true
    firewall-cmd --permanent --delete-zone=fmh >/dev/null 2>&1 || true
    firewall-cmd --reload >/dev/null
fi
printf '%s\n' '' "Removed $old. Kept: /etc/$old.conf and /var/lib/$old (delete them once Hosplot works)." \
    'Remove the former extension as your own user, without sudo:' \
    '  gnome-extensions uninstall mobile-hotspot@fedora-mobile-hotspot.local'
