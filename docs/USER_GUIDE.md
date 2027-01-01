# User guide

## Sharing

Click **Hotspot** in Quick Settings to start or stop sharing. The tile is highlighted and a green icon
appears in the top bar while the hotspot is ready for devices. *Needs attention* means that it is switched
on but cannot share at the moment, for example because your own Wi-Fi is disconnected; a notification
explains why. Sharing continues when you close the settings, disable the extension or log out.

The arrow opens a menu with the QR code for a phone to join, and **Hotspot Settings** for the network name,
the password and the connected devices. The settings can also show the password as text, for devices
without a camera.

Turn off the hotspot before changing its name or password. Names can have 1–32 bytes, passwords 8–63 ASCII
characters. An empty password field keeps the current one.

## Devices

Expand a device in **Hotspot Settings → Controls** to see its usage and to change its rules. Choose
**Apply policy** to save them.

- **Disconnect** ends the connection once; the device may come back.
- **Block this MAC address** keeps it away until you unblock it.
- **Limits** are in kbit/s and the **quota** in MB for both directions together. Zero means unlimited.
- **Reset usage** starts counting from zero. Quotas do not reset by themselves.

Rules are kept when the hotspot or the computer restarts. Phones often use a random MAC address for each
network; rules follow the address, not the person. See [Device management](DEVICE_MANAGEMENT.md).

## Settings file

`sudo hosplot configure` asks for the common settings. All of them are in the `[hotspot]` section of
`/etc/hosplot.conf`, and take effect the next time the hotspot starts.

| Setting | Default | Meaning |
| --- | --- | --- |
| `ssid` | `Hosplot` | Network name |
| `passphrase` | random | Wi-Fi password |
| `security` | `wpa2` | `wpa2`, or `wpa3-transition` for WPA3 with WPA2 as a fallback |
| `allow_lan` | `no` | `yes` lets guests reach private networks: your router, printers, NAS, VPNs and containers |
| `auto_fallback` | `yes` | Reconnect to 2.4 GHz when a hotspot is not allowed on the current channel |
| `country` | `auto` | Two-letter regulatory country code |
| `max_clients` | `8` | Maximum number of devices |
| `dns_servers` | `auto` | IP addresses separated by commas; `auto` uses those of the laptop |
| `subnet` | `10.42.0.0/24` | Preferred private /24 network; another one is chosen if it is in use |
| `sta_iface` | `auto` | Wi-Fi interface that is connected to the Internet |
| `ap_iface` | `hotspot0` | Name of the hotspot interface. The udev rule must match it |
| `ap_mac` | `auto` | MAC address of the hotspot |
| `grace_seconds` | `15` | How long to keep the hotspot when your own Wi-Fi drops |
| `poll_seconds` | `2` | How often to check the connection |

For scripts, pass the password on standard input so that it does not appear in the process list:

```bash
sudo hosplot configure --ssid 'My hotspot' --passphrase-stdin < password.txt
sudo hosplot configure --generate-passphrase
```

## Protecting the QR code

The QR code contains the Wi-Fi password, and anyone using your unlocked session can see it. To require
your login password first, save this as `/etc/polkit-1/rules.d/50-hosplot.rules`:

```js
polkit.addRule(function(action, subject) {
    if (action.id === 'io.github.hrr-yassin.hosplot.share' && subject.active && subject.local)
        return polkit.Result.AUTH_SELF_KEEP;
});
```

Authenticating closes the Quick Settings menu; open it again to see the code.

## How Hosplot chooses the channel

Most adapters can only use one channel at a time, so the hotspot follows your own Wi-Fi connection. In many
countries laptops may not host a hotspot on some or all 5 GHz channels. If you are on such a channel, when
you start sharing or after roaming there, Hosplot looks for an access point with the same name on 2.4 GHz
and reconnects to the strongest one. Your connection is interrupted for a few seconds.

It uses a temporary NetworkManager profile for this. Your saved networks are not modified, and the original
profile is restored when you stop sharing, unless you chose another network in the meantime.

If there is no such access point, the hotspot waits. It tries again after 30 seconds and then less and less
often, up to every 10 minutes, and resumes at once when your Wi-Fi moves to an allowed channel.

## Checking a new installation

Automated tests cannot cover radio hardware. After installing, try the following with a phone: join with
the QR code, open a website, confirm that your router page does *not* open, block and unblock the phone,
and stop the hotspot.
