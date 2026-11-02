#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
[[ $EUID -ne 0 ]] || { echo 'Run this installer as your desktop user, without sudo.' >&2; exit 1; }
uuid=mobile-hotspot@fedora-mobile-hotspot.local
target="${XDG_DATA_HOME:-$HOME/.local/share}/gnome-shell/extensions/$uuid"
if [[ -e "$target" ]]; then
    backup="${XDG_DATA_HOME:-$HOME/.local/share}/gnome-shell/mobile-hotspot-backups/$(date +%s%N)"
    install -d -m 0700 "$(dirname -- "$backup")"
    cp -a -- "$target" "$backup"
    printf 'Previous extension saved to %s\n' "$backup"
fi
install -d -m 0755 "$target"
for name in metadata.json extension.js prefs.js client.js state.js devices.js; do
    install -m 0644 "extension/$name" "$target/$name"
done
printf '%s\n' 'Extension installed. Log out and back in, then run:' "gnome-extensions enable $uuid"
