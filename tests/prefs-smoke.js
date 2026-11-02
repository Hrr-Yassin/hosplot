// Run only through run-shell-smoke.sh, against its isolated Wayland display/bus.
import Adw from 'gi://Adw';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Gtk from 'gi://Gtk';

Gio.resources_register(Gio.Resource.load('/usr/share/gnome-shell/org.gnome.Shell.Extensions.src.gresource'));
Gtk.init();
Adw.init();
const {default: Preferences} = await import('../extension/prefs.js');
const preferences = new Preferences({uuid: 'mobile-hotspot@fedora-mobile-hotspot.local',
    path: GLib.get_current_dir() + '/extension',
    dir: Gio.File.new_for_path(GLib.get_current_dir() + '/extension')});
const window = new Adw.PreferencesWindow();
preferences.fillPreferencesWindow(window);
const loop = new GLib.MainLoop(null, false);
GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 1, () => {
    window.emit('close-request');
    window.destroy();
    loop.quit();
    return GLib.SOURCE_REMOVE;
});
loop.run();
print('Hotspot GTK/libadwaita preferences construction and cleanup passed.');
