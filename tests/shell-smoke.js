import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as Scripting from 'resource:///org/gnome/shell/ui/scripting.js';

export async function run() {
    const uuid = 'mobile-hotspot@fedora-mobile-hotspot.local';
    let extension;
    for (let attempt = 0; attempt < 100; attempt++) {
        extension = Main.extensionManager.lookup(uuid);
        if (extension?.stateObj?._indicator)
            break;
        if (extension?.error)
            throw new Error(`Hotspot extension failed to enable: ${extension.error}`);
        await Scripting.sleep(100);
    }
    if (!extension?.stateObj?._indicator)
        throw new Error('Hotspot extension did not enable within ten seconds');
    const object = extension.stateObj;
    if (object._indicator.toggle.title !== 'Mobile Hotspot')
        throw new Error('Quick Settings toggle missing');
    const policy = (method, signature, value) => Gio.DBus.system.call_sync(
        'org.freedesktop.PolicyKit1', '/org/freedesktop/PolicyKit1/Authority',
        'org.example.TestPolicy', method, new GLib.Variant(signature, [value]),
        null, Gio.DBusCallFlags.NONE, 5000, null);
    const refresh = async () => {
        while (object._polling)
            await Scripting.sleep(20);
        await object._refresh();
    };
    policy('AllowManagement', '(b)', true);
    await refresh();
    let opened = 0;
    const openPreferences = object.openPreferences;
    object.openPreferences = () => opened++;
    object._indicator.toggle.devicesItem.emit('activate', null);
    if (opened !== 1)
        throw new Error('Device dashboard navigation handler failed');
    object.openPreferences = openPreferences;
    // Exercise the real Shell preferences D-Bus launch from the menu handler.
    let launched = false;
    object.openPreferences = async () => {
        await openPreferences.call(object);
        launched = true;
    };
    object._indicator.toggle.devicesItem.emit('activate', null);
    for (let i = 0; i < 100 && !launched; i++)
        await Scripting.sleep(50);
    if (!launched)
        throw new Error('Direct Quick Settings preferences launch failed');
    object.openPreferences = async () => { throw new Error('Expected launch rejection'); };
    try {
        if (await object.showPreferences() !== false)
            throw new Error('Preferences launch rejection was not reported');
    } finally {
        object.openPreferences = openPreferences;
    }

    object._indicator.toggle.menu.close();
    opened = 0;
    object.openPreferences = () => opened++;
    object._indicator.toggle.powerItem.emit('activate', null);
    while (object._busy)
        await Scripting.sleep(20);
    await refresh();
    if (opened !== 0 || object._indicator.toggle.menu.isOpen)
        throw new Error('Starting hotspot opened Settings or the popup automatically');
    await object.showQR();
    if (object._indicator.toggle.menu.isOpen)
        throw new Error('QR loading opened the popup automatically');
    object.openPreferences = openPreferences;
    if (!object._indicator.toggle.checked || !object._indicator.icon.visible)
        throw new Error('Active service is not visibly enabled');
    if (!object._indicator.icon.get_style()?.includes('#33d17a'))
        throw new Error('Active panel color missing');
    object._indicator.toggle.emit('clicked', 1);
    while (object._busy)
        await Scripting.sleep(20);
    await refresh();
    if (object._indicator.toggle.checked || object._indicator.toggle.menu.isOpen)
        throw new Error('Clicking the hotspot tile did not stop sharing without opening the submenu');
    object._indicator.toggle.emit('clicked', 1);
    while (object._busy)
        await Scripting.sleep(20);
    await refresh();
    if (!object._indicator.toggle.checked || object._indicator.toggle.menu.isOpen)
        throw new Error('Clicking the hotspot tile did not start sharing without opening the submenu');
    object._indicator.toggle._menuButton.emit('clicked', 1);
    if (!object._indicator.toggle.menu.isOpen)
        throw new Error('Clicking the arrow did not open the QR submenu');
    if (!object._indicator.toggle.checked)
        throw new Error('Opening the QR submenu stopped the hotspot');
    policy('AllowManagement', '(b)', false);
    for (let i = 0; i < 100 && object._indicator.toggle.qrRequest; i++)
        await Scripting.sleep(20);
    if (!object._indicator.toggle.qrItem.visible || !object._indicator.toggle.qrMatrix)
        throw new Error('QR code did not appear automatically in popup');
    await object.showQR();
    if (!object._indicator.toggle.qrMatrix || !object._indicator.toggle.qrArea.visible)
        throw new Error('Inline QR failed without administrator authorization');
    object._indicator.toggle.menu.close();
    if (object._indicator.toggle.qrMatrix !== null)
        throw new Error('QR credentials retained after closing popup');
    object._indicator.toggle.menu.open();
    object._indicator.toggle.menu.close();
    object._indicator.toggle.menu.open();
    for (let i = 0; i < 100 && object._indicator.toggle.qrRequest; i++)
        await Scripting.sleep(20);
    if (!object._indicator.toggle.qrMatrix)
        throw new Error('QR failed after quickly reopening the submenu');
    object._indicator.toggle.menu.close();
    policy('AllowManagement', '(b)', true);
    for (const state of ['activating', 'deactivating', 'failed', 'inactive']) {
        policy('SetServiceState', '(s)', state);
        await refresh();
        if (object._indicator.toggle.checked || object._indicator.icon.visible)
            throw new Error(`Incorrect active indication for ${state}`);
        if (object._indicator.icon.get_style()?.includes('#33d17a'))
            throw new Error(`Stale active color for ${state}`);
        if (['activating', 'deactivating'].includes(state) && object._indicator.toggle.reactive)
            throw new Error('Toggle is reactive during service transition');
    }
    policy('SetServiceState', '(s)', '');
    await refresh();
    object._indicator.toggle.powerItem.emit('activate', null);
    while (object._busy)
        await Scripting.sleep(20);
    await refresh();
    if (object._indicator.toggle.checked)
        throw new Error('Power off did not synchronize');
    // Exercise teardown with pending asynchronous refreshes, then enable again.
    object.disable();
    object.enable();
    await Scripting.sleep(1000);
    if (!object._indicator.toggle.statusItem)
        throw new Error('Hotspot menu missing after restart');
    object.disable();
    object.enable();
    const launcher = new Gio.SubprocessLauncher({flags: Gio.SubprocessFlags.NONE});
    launcher.setenv('WAYLAND_DISPLAY', 'gnome-shell-test-display', true);
    launcher.setenv('GDK_BACKEND', 'wayland', true);
    launcher.setenv('GI_TYPELIB_PATH', '/usr/lib64/gnome-shell/girepository-1.0', true);
    launcher.setenv('LD_LIBRARY_PATH', '/usr/lib64/gnome-shell', true);
    const [filename] = GLib.filename_from_uri(import.meta.url);
    const process = launcher.spawnv(['gjs', '-m', GLib.path_get_dirname(filename) + '/prefs-smoke.js']);
    await new Promise((resolve, reject) => {
        process.wait_check_async(null, (source, result) => {
            try {
                source.wait_check_finish(result);
                resolve();
            } catch (error) {
                reject(error);
            }
        });
    });
    print('Hotspot Quick Settings lifecycle smoke test passed.');
}
