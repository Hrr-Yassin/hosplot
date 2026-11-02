# Validation record

Validation performed on Fedora 44 Workstation with GNOME Shell/Mutter 50.6.

| Check | Result |
| --- | --- |
| Existing engine regression suite | 22 passed; networking/system commands mocked |
| New controller and installation suite | 15 passed |
| Engine structure comparison | Python AST unchanged after ignoring translated string values |
| Private D-Bus integration | Passed status, unique caller authorization, denial, authorized enable/configure, sanitized failure, service restart |
| Headless GNOME Shell 50.6 | Passed actual extension load, Quick Settings/menu creation, repeated disable/enable |
| GTK 4/libadwaita preferences | Passed actual preferences module import, widget construction and close cleanup on isolated Wayland display |
| Installation | Controller installed into temporary DESTDIR; per-user extension installed twice into temporary XDG data, backup verified |
| JavaScript syntax / metadata | Passed for all three extension modules; metadata declares Shell 50 only |
| Shell syntax | Passed for all installers and isolated UI test runner |
| systemd unit verification | Passed for the separate controller unit |
| XML policy parsing | Passed; administrator authentication required for active local-session changes |
| Whitespace validation | `git diff --check` passed |

The isolated GNOME run redirects its system bus to a private session bus and uses
an ephemeral extension installation. Expected missing system-daemon warnings occur
inside that test environment. Test logs are local under ignored `dist/`; they are
not shipped as application logs. The test archive explicitly includes `client.js`.
The preferences subprocess uses GNOME's private typelib/library paths, as required
by the Fedora GNOME preferences runtime.

No host installation, configuration update, system-bus hotspot operation, engine
stop/start, firewall update, or NetworkManager mutation was performed during this
work. Tests create only temporary installations, private bus services and an
isolated Shell session.

Still required before declaring hardware acceptance: real Polkit interaction and
cancellation, connection from a phone, DHCP/DNS/Internet checks, station count changes,
restricted-channel fallback, upstream recovery, deliberate engine restart and reboot.
Use the maintenance-window checklist in USER_GUIDE.md. The GNOME smoke test checks
widget creation and lifecycle, not visual pixel layout or end-to-end wireless sharing.
