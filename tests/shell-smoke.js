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
    print('Hotspot GNOME 50 Quick Settings lifecycle smoke test passed.');
}
