# Validation record — controller and engine corrections

The complete command output is in [VERIFICATION.txt](VERIFICATION.txt).
All checks ran against source, temporary install destinations, a private D-Bus,
or an isolated user/network namespace. No live service was restarted or changed.

| Check | Result |
| --- | --- |
| Python discovery | 63 tests passed |
| Node UI tests | State mapping, safe remote errors, off/error labels, and policy edit/refresh passed |
| Private D-Bus | Authorization, denial before mutation, restart, and sanitization passed; arbitrary exception text, subprocess stdout/stderr, and test passwords were not exposed |
| Kernel packet tests | Passed; not skipped. Bidirectional counters, MAC blocking, shared quotas, restart persistence, and both policers exercised in a fresh user/network namespace |
| Extension syntax | Every extension/*.js passed node --check |
| Installer syntax | All three installers passed bash -n |

`python3 -B -m unittest -v discover -s tests` fails argument parsing on this
Python. The equivalent valid invocation is
`python3 -B -m unittest discover -s tests -v`; its complete output is recorded.
The historical commit was available, so its helper comparison ran. A separate
regression mocks an unavailable commit and verifies that it skips with a message.

Engine tests run cmd_run and real preflight/compatible_upstream with mocked
NetworkManager, iw, routes, and process boundaries. They exercise no-IR, radar,
disabled channels, strongest allowed same-SSID scanning (including escaped SSIDs),
auto_fallback=no, restoration on cleanup/stop/failure, route overlap and exhaustion.
Device tests block tick while the real GetDevices method still returns promptly.
Installation tests check Shell 50 metadata, private file modes and Polkit defaults.

Not verified in this change: real GNOME Shell/GTK interaction, Shell 49 API
compatibility, real hostapd or radio hardware, NetworkManager authentication and
roaming, real Polkit dialogs/session switching, SELinux host integration, reboot
recovery, or Wi-Fi throughput. Existing GUI smoke scripts and the earlier
[GUI validation record](GUI_VALIDATION.md) remain available, but were not rerun
and do not validate these changes. See [USER_GUIDE.md](USER_GUIDE.md) for manual
maintenance-window checks.

## GNOME Shell 51 compatibility — 2026-11-03

The extension now declares Shell 50 and 51 in metadata. Reviewed the
[GNOME 51 porting guide](https://gjs.guide/extensions/upgrading/gnome-shell-51.html);
none of the API changes require changes to this extension's runtime code.
Shell 50 support is retained but was not rerun for this compatibility update.

Validation on installed GNOME Shell/Mutter 51.1:

- `python3 -B -m unittest discover -s tests -v`: 67 tests passed, including
  extension metadata, JavaScript syntax and installation into a temporary directory.
- `node tests/ui-state.mjs`: all checks passed.
- `dbus-run-session -- env FMH_PRIVATE_BUS_TEST=1 bash tests/run-shell-smoke.sh`:
  passed in an isolated headless Shell with a private mock controller. Verified
  Quick Settings enable, menu, power, status, indicator, preferences launch,
  teardown/re-enable, GTK device controls and cancellation during window close.
  The test required execution outside the filesystem sandbox to access Shell's
  runtime files. Missing desktop services generated warnings in the isolated
  session; both Shell and GTK smoke tests completed successfully.

The live extension installation and physical hotspot were not changed by these
checks. Reinstall with `bash install-extension.sh`, then log out and back in.
