import Adw from 'gi://Adw';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Gtk from 'gi://Gtk';
import {ExtensionPreferences} from 'resource:///org/gnome/Shell/Extensions/js/extensions/prefs.js';
import {call, errorMessage} from './client.js';
import {viewState} from './state.js';
import {deviceDashboard} from './devices.js';

export default class HotspotPreferences extends ExtensionPreferences {
    fillPreferencesWindow(window) {
        const cancellable = new Gio.Cancellable();
        const page = new Adw.PreferencesPage({title: 'Mobile Hotspot', icon_name: 'network-wireless-hotspot-symbolic'});
        const status = new Adw.PreferencesGroup({title: 'Share your Wi-Fi connection',
            description: 'Active local sessions can switch power directly. Administrator authorization for settings and device policies is cached briefly.'});
        const power = new Adw.SwitchRow({title: 'Mobile Hotspot', sensitive: false});
        const info = new Adw.ActionRow({title: 'Status', subtitle: 'Checking…'});
        status.add(power);
        status.add(info);
        page.add(status);
        const settings = new Adw.PreferencesGroup({title: 'Network properties',
            description: 'Turn off the hotspot before editing. Leave the password empty to keep it. Passwords are never read back.'});
        const ssid = new Adw.EntryRow({title: 'Network name (SSID)'});
        const password = new Adw.PasswordEntryRow({title: 'New password'});
        settings.add(ssid);
        settings.add(password);
        const save = new Gtk.Button({label: 'Save network properties', halign: Gtk.Align.END, margin_top: 12, sensitive: false});
        settings.add(save);
        page.add(settings);
        window.add(page);
        let dashboard;
        let busy = false;
        let updating = false;
        let loaded = false;
        let polling = false;
        let active = true;
        const refresh = async () => {
            if (polling || busy || !active)
                return;
            polling = true;
            try {
                const state = await call('GetStatus', null, cancellable);
                if (!active || busy)
                    return;
                updating = true;
                const view = viewState(state);
                power.active = view.on;
                power.sensitive = !view.transitioning;
                updating = false;
                const editable = view.editable;
                save.sensitive = editable;
                ssid.sensitive = editable;
                password.sensitive = editable;
                if (!loaded) {
                    ssid.text = state.ssid;
                    loaded = true;
                }
                await dashboard.refresh();
                if (!active)
                    return;
                info.subtitle = `${state.phase} · Connected devices: ${state.devices < 0 ? 'unknown' : state.devices}${state.error ? ` · ${state.error}` : ''}`;
            } catch (_error) {
                if (active) {
                    info.subtitle = 'Controller unavailable. Check the desktop controller installation.';
                    power.sensitive = false;
                    save.sensitive = false;
                }
            } finally {
                polling = false;
            }
        };
        const operate = async (method, parameters) => {
            if (busy || !active)
                return;
            busy = true;
            power.sensitive = false;
            save.sensitive = false;
            ssid.sensitive = false;
            password.sensitive = false;
            try {
                await call(method, parameters, cancellable);
                if (active)
                    window.add_toast(new Adw.Toast({title: 'Hotspot operation completed'}));
            } catch (error) {
                const message = errorMessage(error);
                if (active && message)
                    window.add_toast(new Adw.Toast({title: message, timeout: 10}));
            } finally {
                parameters = null;
                password.text = '';
                busy = false;
                if (active)
                    refresh();
            }
        };
        power.connect('notify::active', () => {
            if (!updating && !busy)
                operate('SetEnabled', new GLib.Variant('(b)', [power.active]));
        });
        save.connect('clicked', () => {
            const bytes = new TextEncoder().encode(ssid.text).length;
            if (bytes < 1 || bytes > 32 || /[\r\n]/.test(ssid.text) || ssid.text.trim() !== ssid.text ||
                (password.text && !/^[\x20-\x7e]{8,63}$/.test(password.text))) {
                window.add_toast(new Adw.Toast({title: 'Use an SSID of 1–32 bytes and a password of 8–63 printable ASCII characters.'}));
                return;
            }
            const parameters = new GLib.Variant('(ss)', [ssid.text, password.text]);
            password.text = '';
            operate('Configure', parameters);
        });
        dashboard = deviceDashboard(window, page, operate, cancellable);
        refresh();
        const timer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 2, () => {
            refresh();
            return GLib.SOURCE_CONTINUE;
        });
        window.connect('close-request', () => {
            active = false;
            cancellable.cancel();
            password.text = '';
            GLib.source_remove(timer);
            return false;
        });
    }
}
