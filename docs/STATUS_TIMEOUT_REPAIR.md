# Installed controller status timeout repair (2026-11-03)

The live controller journal repeatedly reported TimeoutExpired from the status
hostapd_cli all_sta query and from device monitoring. Shell reported matching
status refresh failures. This establishes a controller failure, not a native
Shell crash or a theme defect.

The controller unit enables PrivateTmp. hostapd_cli client sockets must be visible
to hostapd in the engine service's namespace for replies. Both backend callers now
explicitly select the shared /run/fedora-mobile-hotspot/hostapd directory with -s,
in addition to selecting the server directory with -p. PrivateTmp stays enabled.
Status also tolerates a station-query timeout: service/phase remain available,
and the device count is unknown (-1), allowing power controls to remain usable.
Device enforcement failures retain their existing fail-closed handling.

Validation: 67 Python tests passed, including a station-query timeout regression;
Node UI tests passed; isolated GNOME 50 Quick Settings and GTK preferences tests
passed, including window closure during asynchronous requests. The initial
sandboxed GUI test failed before loading the extension because GNOME runtime
paths were read-only; the same test passed outside the filesystem sandbox.
Real hostapd socket behavior and installed-session recovery require verification
after installing the controller update.

Deployment completed using install-desktop.sh with administrator authentication.
The controller restarted without restarting the hotspot engine. The installed
GetStatus call then returned active/running, devices=0 and an empty error in
approximately 0.12 seconds, confirming the shared reply socket works live.
