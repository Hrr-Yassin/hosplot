// SPDX-License-Identifier: GPL-3.0-or-later
// Run only through run-shell-smoke.sh, against its private bus and mock service.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Shell from 'gi://Shell';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as Scripting from 'resource:///org/gnome/shell/ui/scripting.js';

function assert(condition, message) {
    if (!condition)
        throw new Error(message);
}

async function until(predicate, message) {
    for (let attempt = 0; attempt < 200; attempt++) {
        if (predicate())
            return;
        await Scripting.sleep(50);
    }
    throw new Error(message);
}

async function screenshot(name) {
    const directory = GLib.getenv('HOSPLOT_SCREENSHOTS');
    if (!directory)
        return;
    await Scripting.sleep(500);
    const stream = Gio.File.new_for_path(`${directory}/${name}.png`).replace(null, false, 0, null);
    await new Promise((resolve, reject) => new Shell.Screenshot().screenshot(false, stream, (object, result) => {
        try {
            resolve(object.screenshot_finish(result));
        } catch (error) {
            reject(error);
        }
    }));
    stream.close(null);
}

export async function run() {
    const uuid = 'hosplot@hrr-yassin.github.io';
    await until(() => {
        const extension = Main.extensionManager.lookup(uuid);
        assert(!extension?.error, `Extension failed to enable: ${extension?.error}`);
        return extension?.stateObj?._indicator;
    }, 'Extension did not enable');
    const object = Main.extensionManager.lookup(uuid).stateObj;
    const policy = (method, signature, value) => Gio.DBus.system.call_sync(
        'org.freedesktop.PolicyKit1', '/org/freedesktop/PolicyKit1/Authority',
        'org.example.TestPolicy', method, new GLib.Variant(signature, [value]),
        null, Gio.DBusCallFlags.NONE, 5000, null);
    const refresh = async () => {
        await until(() => !object._polling && !object._busy, 'Extension stayed busy');
        await object._refresh();
    };
    const toggle = object._indicator.toggle;
    const icon = object._indicator.icon;
    policy('AllowManagement', '(b)', true);
    await refresh();
    assert(toggle.title === 'Hotspot' && !toggle.subtitle && !toggle.checked, 'Unexpected idle tile');

    // Settings launch, and its failure.
    const openPreferences = object.openPreferences;
    let opened = 0;
    object.openPreferences = async () => opened++;
    toggle.settingsItem.emit('activate', null);
    assert(opened === 1, 'Settings item did nothing');
    object.openPreferences = async () => { throw new Error('Expected launch rejection'); };
    assert(await object.showPreferences() === false, 'Launch rejection was not reported');
    object.openPreferences = openPreferences;

    // Power, from the tile only.
    for (const on of [true, false, true]) {
        toggle.emit('clicked', 1);
        await refresh();
        assert(toggle.checked === on && icon.visible === on, `Tile did not switch ${on ? 'on' : 'off'}`);
        assert(!toggle.menu.isOpen, 'Switching must not open the menu');
    }
    assert(icon.get_style()?.includes('#33d17a'), 'Active panel color missing');

    // Opening the menu shows the QR code, closing it forgets the password.
    const quickSettings = Main.panel.statusArea.quickSettings;
    quickSettings.menu.open();
    assert(!toggle.qrItem.visible, 'QR code shown before opening the menu');
    for (let i = 0; i < 2; i++) {
        toggle.menu.open();
        await until(() => toggle.qrItem.visible && toggle._qrMatrix, 'QR code did not appear');
        if (i === 0)
            await screenshot('quick-settings-menu');
        toggle.menu.close();
        assert(!toggle._qrMatrix && !toggle.qrItem.visible, 'QR code retained after closing the menu');
    }
    // A reply that arrives after closing is dropped, and a refusal shows nothing.
    toggle.menu.open();
    toggle.menu.close();
    await Scripting.sleep(300);
    assert(!toggle._qrMatrix, 'Late QR code was kept');
    policy('AllowManagement', '(b)', false);
    toggle.menu.open();
    await Scripting.sleep(300);
    assert(!toggle.qrItem.visible, 'QR code shown without authorization');
    toggle.menu.close();
    policy('AllowManagement', '(b)', true);
    Main.panel.closeQuickSettings();

    for (const state of ['activating', 'deactivating', 'failed', 'inactive']) {
        policy('SetServiceState', '(s)', state);
        await refresh();
        assert(!toggle.checked && !icon.visible && !icon.get_style(), `Incorrect indication for ${state}`);
        assert(toggle.reactive === !['activating', 'deactivating'].includes(state), `Wrong sensitivity for ${state}`);
    }
    policy('SetServiceState', '(s)', '');
    await refresh();

    // A missing system service is explained, and the tile leads to the instructions.
    let guides = 0;
    object.showGuide = () => guides++;
    object._showFailure(new GLib.Error(Gio.DBusError, Gio.DBusError.SERVICE_UNKNOWN, 'expected by the test'));
    assert(toggle.subtitle === 'Service not installed' && toggle.guideItem.visible && !toggle.qrItem.visible,
        'Missing service is not explained');
    toggle.emit('clicked', 1);
    assert(guides === 1, 'Tile does not open the setup guide');
    delete object.showGuide;
    await refresh();
    assert(!toggle.subtitle && !toggle.guideItem.visible, 'Extension did not recover');

    // Teardown with pending requests, and the way GNOME Shell destroys the panel at logout.
    object.disable();
    object.enable();
    await until(() => object._indicator.toggle.reactive, 'Extension did not restart');
    object._refresh();
    object._indicator.toggle.destroy();
    assert(!object._timer && !object._indicator && !object._cancellable, 'Activity survived the widgets');
    await Scripting.sleep(200);
    object.disable();
    object.enable();
    object.loadQR();
    object.disable();
    await Scripting.sleep(200);
    object.enable();

    const launcher = new Gio.SubprocessLauncher({flags: Gio.SubprocessFlags.NONE});
    launcher.setenv('WAYLAND_DISPLAY', 'gnome-shell-test-display', true);
    launcher.setenv('GDK_BACKEND', 'wayland', true);
    launcher.setenv('GI_TYPELIB_PATH', '/usr/lib64/gnome-shell/girepository-1.0', true);
    launcher.setenv('LD_LIBRARY_PATH', '/usr/lib64/gnome-shell', true);
    const [filename] = GLib.filename_from_uri(import.meta.url);
    const process = launcher.spawnv(['gjs', '-m', `${GLib.path_get_dirname(filename)}/prefs-smoke.js`]);
    await new Promise((resolve, reject) => process.wait_check_async(null, (source, result) => {
        try {
            source.wait_check_finish(result);
            resolve();
        } catch (error) {
            reject(error);
        }
    }));
    print('Hosplot Quick Settings smoke test passed.');
}
