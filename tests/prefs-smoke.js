// Run only through run-shell-smoke.sh, against its isolated Wayland display/bus.
import Adw from 'gi://Adw';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Gtk from 'gi://Gtk';

Gio.resources_register(Gio.Resource.load('/usr/share/gnome-shell/org.gnome.Shell.Extensions.src.gresource'));
Gtk.init();
Adw.init();
const {default: Preferences} = await import('../extension/prefs.js');
const preferences = new Preferences({uuid: 'hosplot@hrr-yassin.github.io',
    path: GLib.get_current_dir() + '/extension',
    dir: Gio.File.new_for_path(GLib.get_current_dir() + '/extension')});
const window = new Adw.PreferencesWindow();
preferences.fillPreferencesWindow(window);
window.present();
const {call} = await import('../extension/client.js');
const sleep = () => new Promise(resolve => GLib.timeout_add(GLib.PRIORITY_DEFAULT, 40, () => {
    resolve();
    return GLib.SOURCE_REMOVE;
}));
async function until(predicate, message) {
    for (let i = 0; i < 200; i++) {
        if (await predicate())
            return;
        await sleep();
    }
    throw new Error(message);
}
function widgets() {
    const result = [];
    function inspect(widget) {
        result.push(widget);
        for (let child = widget.get_first_child(); child; child = child.get_next_sibling())
            inspect(child);
    }
    inspect(window);
    return result;
}
function find(type, title) {
    const widget = widgets().find(w => w instanceof type && (w.title === title || w.label === title));
    if (!widget)
        throw new Error(`Missing control: ${title}`);
    return widget;
}
await until(() => widgets().some(w => w instanceof Adw.ExpanderRow && w.title.startsWith('Test phone')),
    'Device dashboard did not load');
const power = find(Adw.SwitchRow, 'Share this Wi-Fi connection');
await until(() => power.sensitive, 'Power control unavailable');
power.active = true;
await until(async () => (await call('GetStatus')).service === 'active' && power.sensitive,
    'Dashboard power on failed');
power.active = false;
await until(async () => (await call('GetStatus')).service === 'inactive' && power.sensitive,
    'Dashboard power off failed');
const ssid = find(Adw.EntryRow, 'Network name (SSID)');
const password = find(Adw.PasswordEntryRow, 'New password');
const save = find(Gtk.Button, 'Save network properties');
ssid.text = 'GUI test';
password.text = 'gui-test-password';
save.emit('clicked');
await until(async () => (await call('GetStatus')).ssid === 'GUI test' && save.sensitive,
    'Save button did not configure backend');
if (password.text !== '')
    throw new Error('Password not cleared after save');
const share = find(Adw.ActionRow, 'Wi-Fi QR code');
share.activatable_widget.emit('clicked');
await until(() => share.subtitle === 'Password: test-password', 'QR code did not appear');
share.activatable_widget.emit('clicked');
if (share.subtitle.includes('test-password'))
    throw new Error('Password still visible after hiding the QR code');
const row = widgets().find(w => w instanceof Adw.ExpanderRow);
row.expanded = true;
const blocked = find(Adw.SwitchRow, 'Block this MAC address');
blocked.active = true;
find(Adw.EntryRow, 'Upload limit (kbit/s, 0 = unlimited)').text = '64';
find(Adw.EntryRow, 'Download limit (kbit/s, 0 = unlimited)').text = '128';
find(Adw.EntryRow, 'Combined quota (MB, 0 = unlimited)').text = '1.5';
find(Adw.ComboRow, 'When quota is reached').selected = 1;
const apply = find(Gtk.Button, 'Apply policy');
apply.emit('clicked');
await until(async () => {
    const p = (await call('GetDevices')).devices[0].policy;
    return p.blocked && p.upload_kbps === 64 && p.download_kbps === 128 &&
        p.quota_bytes === 1500000 && p.quota_action === 'disconnect' && apply.is_sensitive();
}, 'Apply policy controls did not reach backend');
blocked.active = false;
apply.emit('clicked');
await until(async () => !(await call('GetDevices')).devices[0].policy.blocked && apply.is_sensitive(),
    'Unblock failed');
find(Gtk.Button, 'Reset usage').emit('clicked');
await until(async () => (await call('GetDevices')).devices[0].upload_bytes === 0 && apply.is_sensitive(),
    'Reset usage failed');
find(Gtk.Button, 'Disconnect').emit('clicked');
await until(async () => !(await call('GetDevices')).devices[0].connected && apply.is_sensitive(),
    'Disconnect failed');
const theme = Gtk.IconTheme.get_for_display(window.get_display());
for (const name of ['network-wireless-hotspot-symbolic', 'network-wireless-offline-symbolic']) {
    if (!theme.has_icon(name))
        throw new Error(`Missing icon: ${name}`);
}
ssid.text = 'Slow close test';
password.text = 'pending-password';
save.emit('clicked');
window.close();
for (let i = 0; i < 20; i++)
    await sleep();
print('Preferences close during pending mutation passed.');
print('Hotspot GTK controls: power, save, expand, policy fields, quota menu, block/unblock, reset, disconnect, icons and cleanup passed.');

// Close immediately while the initial asynchronous status request is outstanding.
const closing = new Adw.PreferencesWindow();
preferences.fillPreferencesWindow(closing);
closing.present();
closing.close();
for (let i = 0; i < 10; i++)
    await sleep();
print('Preferences close during pending status request passed.');
