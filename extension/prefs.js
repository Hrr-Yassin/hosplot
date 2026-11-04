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
        const spinner = new Gtk.Spinner({spinning: true, visible: true, valign: Gtk.Align.CENTER});
        info.add_suffix(spinner);
        status.add(power);
        status.add(info);
        page.add(status);
        const settings = new Adw.PreferencesGroup({title: 'Network properties',
            description: 'Turn off the hotspot before editing. Leave the password empty to keep it. Scan the QR code below to connect another device.'});
        const ssid = new Adw.EntryRow({title: 'Network name (SSID)'});
        const password = new Adw.PasswordEntryRow({title: 'New password'});
        settings.add(ssid);
        settings.add(password);
        const save = new Gtk.Button({label: 'Save network properties', halign: Gtk.Align.END, margin_top: 12, sensitive: false});
        settings.add(save);
        page.add(settings);
        const sharing = new Adw.PreferencesGroup({title: 'Connect with your camera',
            description: 'Scan to join Wi-Fi. This code contains your network password; share it only with people you trust.'});
        const card = new Gtk.Box({orientation: Gtk.Orientation.VERTICAL, spacing: 12,
            margin_top: 16, margin_bottom: 16, margin_start: 16, margin_end: 16});
        const qrTitle = new Gtk.Label({label: 'Wi-Fi connection', css_classes: ['title-2'], wrap: true});
        const qr = new Gtk.DrawingArea({content_width: 280, content_height: 280,
            halign: Gtk.Align.CENTER, visible: false,
            accessible_role: Gtk.AccessibleRole.IMG, tooltip_text: 'Scan this Wi-Fi QR code with your phone camera'});
        let matrix = null;
        let qrLoading = false;
        let qrSSID = null;
        qr.set_draw_func((_area, cr, width, height) => {
            cr.setSourceRGB(1, 1, 1);
            cr.paint();
            if (!matrix)
                return;
            const cell = Math.floor(Math.min(width, height) / matrix.length);
            const left = Math.floor((width - cell * matrix.length) / 2);
            const top = Math.floor((height - cell * matrix.length) / 2);
            cr.setSourceRGB(0, 0, 0);
            matrix.forEach((row, y) => row.forEach((dark, x) => {
                if (dark)
                    cr.rectangle(left + x * cell, top + y * cell, cell, cell);
            }));
            cr.fill();
        });
        const qrHint = new Gtk.Label({label: 'Show the code and scan it with your phone to connect.',
            wrap: true, justify: Gtk.Justification.CENTER, css_classes: ['dim-label']});
        const revealQR = new Gtk.Button({label: 'Show Wi-Fi QR code', halign: Gtk.Align.CENTER,
            css_classes: ['suggested-action', 'pill']});
        card.append(qrTitle);
        card.append(qr);
        card.append(qrHint);
        card.append(revealQR);
        sharing.add(card);
        page.add(sharing);
        window.add(page);
        let dashboard;
        let busy = false;
        let updating = false;
        let loaded = false;
        let polling = false;
        let active = true;
        let enabled = false;
        let refreshPending = false;
        const loadQR = async () => {
            if (!active || qrLoading)
                return;
            qrLoading = true;
            revealQR.sensitive = false;
            try {
                const result = await call('GetConnectionQR', null, cancellable);
                if (!active)
                    return;
                matrix = result.matrix;
                qrSSID = result.ssid;
                qrTitle.label = result.ssid;
                qr.visible = true;
                qr.queue_draw();
                qrHint.label = 'Open your phone camera and scan to connect.';
                revealQR.visible = false;
            } catch (error) {
                if (active)
                    qrHint.label = errorMessage(error) ?? 'QR request cancelled.';
            } finally {
                qrLoading = false;
                if (active)
                    revealQR.sensitive = true;
            }
        };
        revealQR.connect('clicked', loadQR);
        const refresh = async () => {
            if (polling || busy || !active) {
                refreshPending = active;
                return;
            }
            refreshPending = false;
            polling = true;
            spinner.spinning = !loaded;
            spinner.visible = !loaded;
            try {
                const state = await call('GetStatus', null, cancellable);
                if (!active || busy)
                    return;
                updating = true;
                const view = viewState(state);
                enabled = view.enabled;
                if (qrSSID !== null && qrSSID !== state.ssid) {
                    matrix = null;
                    qrSSID = null;
                    qr.visible = false;
                    revealQR.visible = true;
                }
                if (!loaded && view.on)
                    loadQR();
                power.active = enabled;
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
                try {
                    await dashboard.refresh();
                } catch (error) {
                    if (active) {
                        console.warn(`Device refresh failed: ${error.stack ?? error.name}`);
                        window.add_toast(new Adw.Toast({title: 'Device monitor unavailable. Retrying…'}));
                    }
                }
                if (!active || busy)
                    return;
                info.subtitle = `${state.phase} · Connected devices: ${state.devices < 0 ? 'unknown' : state.devices}${state.error ? ` · ${state.error}` : ''}`;
            } catch (error) {
                if (active) {
                    console.warn(`Status refresh failed: ${error.stack ?? error.name}`);
                    info.subtitle = 'Controller unavailable. Check the desktop controller installation.';
                    power.sensitive = false;
                    save.sensitive = false;
                    ssid.sensitive = false;
                    password.sensitive = false;
                }
            } finally {
                polling = false;
                if (active) {
                    spinner.spinning = busy;
                    spinner.visible = busy;
                }
                if (refreshPending && !busy && active)
                    refresh();
            }
        };
        const operate = async (method, parameters) => {
            if (busy || !active)
                return;
            busy = true;
            dashboard.setBusy(true);
            info.subtitle = 'Applying change…';
            spinner.spinning = true;
            spinner.visible = true;
            power.sensitive = false;
            save.sensitive = false;
            ssid.sensitive = false;
            password.sensitive = false;
            let success = false;
            try {
                await call(method, parameters, cancellable);
                success = true;
                if (active)
                    window.add_toast(new Adw.Toast({title: ({SetEnabled: 'Power request completed', Configure: 'Network properties saved', SetDevicePolicy: 'Device policy applied', DisconnectDevice: 'Device disconnected', ResetDeviceUsage: 'Device usage reset'})[method]}));
            } catch (error) {
                const message = errorMessage(error);
                if (active && message)
                    window.add_toast(new Adw.Toast({title: message, timeout: 10}));
            } finally {
                parameters = null;
                if (active) {
                    password.text = '';
                    if (success && method === 'Configure') {
                        matrix = null;
                        qrSSID = null;
                        qr.visible = false;
                        revealQR.visible = true;
                    }
                    if (success && method === 'SetEnabled' && !enabled)
                        loadQR();
                }
                busy = false;
                if (active)
                    dashboard.setBusy(false);
                if (active)
                    refresh();
            }
            return success;
        };
        power.connect('notify::active', () => {
            if (!updating && !busy)
                operate('SetEnabled', new GLib.Variant('(b)', [!enabled]));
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
            matrix = null;
            qr.set_draw_func(null);
            cancellable.cancel();
            password.text = '';
            GLib.source_remove(timer);
            return false;
        });
    }
}
