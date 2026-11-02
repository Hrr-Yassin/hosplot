# Architecture

The hotspot engine remains the supplied Python CLI. Only its English text changed.
Its NetworkManager profile cloning, regulatory checks, single-radio STA/AP channel
handling, hostapd, dnsmasq, firewall setup, systemd supervision, cleanup and recovery
remain in place. `fedora-mobile-hotspot.original` remains a historical reference;
its text is also translated. The exact supplied files are in the `main` baseline commit.

## Components and communication

```text
GNOME Shell Quick Settings         libadwaita preferences process
          |                                  |
          +-------- asynchronous system D-Bus-+
                             |
              org.fedoraproject.MobileHotspot1
                  /org/fedoraproject/MobileHotspot1
                             |
                 Polkit unique-sender authorization
                             |
                  desktop controller (root)
                  |                    |
            existing CLI        validated atomic config write
                  |
               systemd
                  |
      existing engine -> NetworkManager / hostapd / dnsmasq / firewall
```

`extension/extension.js` uses GNOME 50 ES modules, `SystemIndicator`,
`QuickMenuToggle` and `addExternalIndicator`. GNOME places it in the same Quick
Settings grid as Wi-Fi and Bluetooth; exact ordering depends on Shell and other
extensions. Its menu displays the operational phase and associated-device count.
`extension/prefs.js` runs outside Shell, using GTK 4 and libadwaita, with a switch,
SSID editor and masked new-password entry. No stylesheet overrides GNOME themes.
The Windows Mobile Hotspot inspiration is the power switch, network properties
and connected-device display, expressed with native GNOME controls.

`extension/client.js` makes asynchronous, cancellable calls. Five-second polling
tracks CLI-driven changes, failed services, and controller recovery. Disabling the
extension cancels pending desktop requests, removes timers and destroys all Shell
actors. It does not stop the hotspot. Cancellation cannot undo an already authorized
backend operation; reopen settings to see its final state.

`backend/service.py` exports these methods on the system bus:

| Method | Input | Result | Authorization |
| --- | --- | --- | --- |
| `GetStatus` | none | JSON string: service, phase, SSID, devices, sanitized error | active local session |
| `SetEnabled` | boolean | no payload | administrator authentication |
| `Configure` | SSID, new password | no payload | administrator authentication |

An empty password means keep the current key. There is no method for reading it.
A device count of -1 means unavailable; zero means a successful query found no
associated stations. DHCP leases are not used because they can outlive associations.
Inactive units ignore preserved runtime state so stale errors are not reported as
current failures. Service active and AP running are displayed separately.

Polkit checks the unique D-Bus sender supplied by dbus-python, using a
`system-bus-name` subject. Clients cannot supply their own identity. Read checks
never launch authentication dialogs. Changes require `auth_admin`, without cached
permission; inactive and remote sessions receive no permission. The bus configuration
allows only root to own the service name. A bounded set of pending requests and a
worker pool keep authorization and slow CLI calls outside the GLib event loop.
A mutation lock serializes changes originating from the bridge.

`backend/control.py` imports validation and config parsing from the installed,
root-owned engine. It invokes only fixed CLI start/stop commands without a shell;
passwords never enter argv, subprocess output, notifications or status JSON.
Configuration editing is refused unless systemd reports inactive or failed. Writes
preserve unrelated keys, sections and comments, use a same-directory temporary file,
fsync and atomic replacement, and set mode 0600. Symlinks are refused. Surrounding
whitespace is rejected for edited properties because ConfigParser trims it.

## Security and concurrency boundaries

The system bus transports a newly submitted password between local processes.
Root and privileged bus monitors can inspect that traffic; this design does not
claim secrecy from the machine administrator. Memory-managed UI/D-Bus strings
cannot be reliably zeroized. The input is cleared promptly, and stored passwords
are never returned to the desktop. Existing engine credentials and defaults remain
unchanged; set a strong private password before sharing.

The root service is intentionally narrow rather than a general command executor.
Its systemd unit applies a private temporary directory, private home access,
restrictive umask and no-new-privileges. It needs normal system visibility to invoke
the established root CLI. NetworkManager and firewall privileges stay in the engine.

The bridge lock cannot serialize a simultaneous administrator CLI invocation.
Do not edit configuration or start the CLI concurrently with graphical edits.
Configuration is global, shared by local users. Settings changes require the hotspot
to be off and apply on the next start, avoiding an implicit client-disconnecting
restart. A separate control service restart does not restart the engine.

## API references

Implementation checked against [GNOME Quick Settings guidance](https://gjs.guide/extensions/topics/quick-settings.html),
[GNOME Shell 50 source](https://github.com/GNOME/gnome-shell/blob/gnome-50/js/ui/quickSettings.js),
[GNOME 50 migration guidance](https://gjs.guide/extensions/upgrading/gnome-shell-50.html),
and the [Polkit Authority API](https://www.freedesktop.org/software/polkit/docs/latest/eggdbus-interface-org.freedesktop.PolicyKit1.Authority.html).
