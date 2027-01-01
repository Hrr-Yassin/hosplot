#!/usr/bin/env bash
# Install the GNOME Shell extension for the current user.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
[[ $EUID -ne 0 ]] || { echo 'Run this installer as your desktop user, without sudo.' >&2; exit 1; }
uuid=hosplot@hrr-yassin.github.io
shell_data="${XDG_DATA_HOME:-$HOME/.local/share}/gnome-shell"
target="$shell_data/extensions/$uuid"
if [[ -e "$target" ]]; then
    backup="$shell_data/hosplot-backups/$(date +%s%N)"
    install -d -m 0700 "$(dirname -- "$backup")"
    mv -- "$target" "$backup"
    printf 'Previous extension saved to %s\n' "$backup"
fi
make --no-print-directory install-extension DESTDIR= EXTENSIONDIR="$target"
printf '%s\n' 'Extension installed. Log out and back in, then run:' "  gnome-extensions enable $uuid"
