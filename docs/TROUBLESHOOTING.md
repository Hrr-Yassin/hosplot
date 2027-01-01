# Troubleshooting

Start with these. `doctor` only reads information, unless you add `--live`.

```bash
sudo hosplot doctor
hosplot status
sudo journalctl -u hosplot -u hosplot-control -b --no-pager
```

Remove passwords, MAC addresses and network names before sharing logs.

| Symptom | What to do |
| --- | --- |
| Tile is missing | Log out and back in, then run `gnome-extensions enable hosplot@hrr-yassin.github.io`. GNOME 50 or 51 is required. |
| *Service not installed* | Install the system service: the extension alone cannot share Wi-Fi. |
| *Service unavailable* | `systemctl status hosplot-control` |
| *This Wi-Fi adapter cannot share a connection while it is using it* | The driver does not support both modes at once. Use a second adapter or another model. |
| *Your Wi-Fi uses a channel where this adapter cannot host a hotspot* | No 2.4 GHz access point with the same name was found. Move closer, enable 2.4 GHz on the router, or connect to another network. Sharing resumes by itself. |
| Settings cannot be saved | Turn off the hotspot first. |
| Phone connects but has no Internet | Open any captive portal on the laptop first. Then check VPN kill switches, and the firewalls below. |
| Guests cannot open the router page or a printer | This is intentional. See `allow_lan` in the [user guide](USER_GUIDE.md). |
| Sharing stopped by itself | A rule for a device could not be enforced. See the `hosplot-control` journal. |

## Docker

Docker drops forwarded traffic that it does not know. Allow the hotspot interface; the guest isolation of
Hosplot still applies:

```bash
sudo iptables -I DOCKER-USER -i hotspot0 -j ACCEPT
sudo iptables -I DOCKER-USER -o hotspot0 -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT
```

These rules last until Docker or the computer restarts.

## ufw

```bash
sudo ufw allow in on hotspot0 to any port 67 proto udp
sudo ufw allow in on hotspot0 to any port 53
sudo ufw route allow in on hotspot0
```

## Your own Wi-Fi did not return to the original profile

To leave a forbidden channel, Hosplot uses a temporary NetworkManager profile named `hosplot-fallback-…`.
It is removed when sharing stops. If that failed, run `sudo hosplot cleanup`. Restarting NetworkManager
also discards it.
