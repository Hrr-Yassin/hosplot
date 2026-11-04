# Graphical crash investigation — 2026-11-03

Environment verified locally: Fedora 44, GNOME Shell/Mutter 50.6, Wayland.
This report describes this repair pass; older validation documents describe earlier work.

## Evidence and classification

Read the current boot journal, controller unit journal, coredump list and the
metadata for Shell PID 218556 before changing code.

- JavaScript: no hotspot-specific JavaScript failure appeared in the current boot
  search. A disposed Gjs_gnome-clipboard menu object belongs to another extension;
  it is not evidence of a hotspot defect.
- Preferences: code inspection found unguarded spinner/password accesses in
  asynchronous finally blocks after window closure, and device controls read
  after an awaited operation. These are now guarded by lifecycle/cancellation
  checks. Both Quick Settings preferences actions use an awaited, caught launch
  wrapper with a journal diagnostic and user notification.
- D-Bus timeouts: none were demonstrated in the controller journal, which only
  contained startup messages. The two-worker shared executor could nevertheless
  queue reads behind two long mutations. Reads now have an independent pool and
  admission counter; mutations use one worker. Polkit still authorizes every
  unique sender before any operation. Status subprocess timeouts are three
  seconds each, below the client's ten-second read timeout in normal conditions.
- Native crashes: historical Shell SIGABRT dumps exist. PID 218556 was a nested
  headless smoke test, not the installed desktop Shell. Its metadata alone does
  not establish the cause. This pass reproduced a separate native startup abort:
  Mutter reported `Failed to start X Wayland: Failed to open Xauthority file:
  Read-only file system`, following an AT-SPI socket failure. The restricted
  runtime directory caused this before extension tests ran. The same isolated
  test succeeded outside the filesystem sandbox. No native hotspot crash has
  been established or claimed fixed.

## Behavior changes

Shell status polling runs every five seconds; preferences retain a two-second
refresh with no overlapping requests and no spinner flashing on every poll.
Read failures now produce diagnostics; backend diagnostics include exception
class and traceback frames without exception values or subprocess output.
The tile's checked state means active/running, including during activation.

ACL commands are sent on changes and reconciled every thirty seconds to cover
hostapd restarts on an unchanged interface. Denied associated stations are still
deauthenticated on every monitoring pass. Policy preparation before hostapd
startup remains intact. Accounting writes are atomic, skipped if unchanged and
batched at thirty seconds during monitoring; explicit policy/reset operations
persist immediately and the off-state pass flushes pending accounting. An abrupt
controller/system failure can lose the latest unflushed accounting observations.
External file replacements are detected under the existing cross-process lock.

Invalid JSON or invalid saved records leave devices.json intact. The controller
starts and serves an explicit device health error. Monitoring/preparation and
mutations refuse invalid history and monitoring requests hotspot shutdown rather
than discarding saved restrictions. Restore a trusted backup to recover; there
is no automatic policy reset. Existing file permissions and Polkit policy were
not relaxed. The CLI engine and its command interface were not changed by this pass.

## Validation

- Python unittest discovery: 66 tests passed, including existing CLI/engine,
  authorization-policy and packaging regressions, new read/mutation concurrency,
  corrupt-history preservation/fail-closed behavior, and ACL/write batching.
- Node UI state/dashboard suite passed.
- Private D-Bus integration passed: authorization denial, authorized operations,
  sanitized failures, and controller process restart on the same isolated bus.
- Nested headless GNOME Shell 50.6 Wayland test passed: real Quick Settings
  activation, actual preferences-process launch from the device menu, an injected
  preferences-launch rejection, power transitions and extension teardown/re-enable.
- GTK preferences controls passed against the private fake backend, including
  closing during an outstanding initial status request and a delayed mutation.
  The injected launch rejection deliberately logs `Expected launch rejection`;
  it is handled and the test continues. Desktop-service/a11y warnings and Wayland
  disconnection messages during nested compositor shutdown are separate.
- `git diff --check` passed. Logs for this run are in /tmp/fmh-tests.log,
  /tmp/fmh-bus-test.log and /tmp/fmh-ui-test.log (temporary, not repository files).

These are automated tests with a fake controller/network backend. Still requiring
verification: installed-session pointer/keyboard use, real Polkit dialogs and
cancellation, physical clients and Wi-Fi operations, real hostapd/controller
restarts under traffic, logout/login, reboot, and any reported production native
crash with its matching journal and backtrace. No installation, live hotspot
restart, or deployment was performed. Existing unrelated workspace edits remain.
