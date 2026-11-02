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
window.present();
await new Promise(resolve => {
    GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 2, () => {
        let devices = 0;
        function inspect(widget) {
            if (widget instanceof Adw.ExpanderRow && widget.title.startsWith('Test phone'))
                devices++;
            for (let child = widget.get_first_child(); child; child = child.get_next_sibling())
                inspect(child);
        }
        inspect(window);
        if (devices !== 1) {
            printerr('Device dashboard did not construct its controls from D-Bus data');
            imports.system.exit(1);
        }
        window.emit('close-request');
        window.destroy();
        resolve();
        return GLib.SOURCE_REMOVE;
    });
});
print('Hotspot GTK/libadwaita preferences construction and cleanup passed.');
