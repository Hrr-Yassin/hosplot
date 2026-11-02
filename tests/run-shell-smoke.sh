#!/usr/bin/env bash
# Only run inside an isolated bus. Never use the host system bus for this test.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
[[ ${FMH_PRIVATE_BUS_TEST:-} == 1 ]] || { echo 'Use: dbus-run-session -- env FMH_PRIVATE_BUS_TEST=1 bash tests/run-shell-smoke.sh' >&2; exit 1; }
export DBUS_SYSTEM_BUS_ADDRESS="$DBUS_SESSION_BUS_ADDRESS"
package_dir=$(mktemp -d)
python3 -B tests/private_bus.py server &
server_pid=$!
trap 'kill "$server_pid" 2>/dev/null || true; rm -rf -- "$package_dir"' EXIT
gnome-extensions pack extension --extra-source=client.js --extra-source=state.js --extra-source=devices.js --out-dir="$package_dir"
timeout --kill-after=5s 45s gnome-shell-test-tool --headless --disable-animations \
    --extension "$package_dir/mobile-hotspot@fedora-mobile-hotspot.local.shell-extension.zip" \
    "$PWD/tests/shell-smoke.js"
