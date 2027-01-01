// SPDX-License-Identifier: GPL-3.0-or-later
import Adw from 'gi://Adw';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Gtk from 'gi://Gtk';
import {ExtensionPreferences} from 'resource:///org/gnome/Shell/Extensions/js/extensions/prefs.js';
import {call, errorMessage, isMissing, SETUP_URL} from './client.js';
import {drawQR, viewState} from './state.js';
import {deviceDashboard} from './devices.js';

export default class HotspotPreferences extends ExtensionPreferences {
    fillPreferencesWindow(window) {
        const cancellable = new Gio.Cancellable();
        const page = new Adw.PreferencesPage({title: 'Network', icon_name: 'network-wireless-hotspot-symbolic'});
        const controls = new Adw.PreferencesPage({title: 'Controls', icon_name: 'preferences-system-symbolic'});
        const status = new Adw.PreferencesGroup({title: 'Hotspot'});
        const power = new Adw.SwitchRow({title: 'Share this Wi-Fi connection', sensitive: false});
        const info = new Adw.ActionRow({title: 'Status', subtitle: 'Checking…'});
        const spinner = new Gtk.Spinner({spinning: true, visible: true, valign: Gtk.Align.CENTER});
        info.add_suffix(spinner);
        const guide = new Gtk.Button({label: 'Setup Guide', visible: false, valign: Gtk.Align.CENTER});
        guide.connect('clicked', () => new Gtk.UriLauncher({uri: SETUP_URL}).launch(window, null, null));
        info.add_suffix(guide);
        status.add(power);
        status.add(info);
        controls.add(status);
        const settings = new Adw.PreferencesGroup({title: 'Wi-Fi credentials',
            description: 'Leave the password blank to keep your current one.'});
        const ssid = new Adw.EntryRow({title: 'Network name (SSID)'});
        const password = new Adw.PasswordEntryRow({title: 'New password'});
        settings.add(ssid);
        settings.add(password);
        const save = new Gtk.Button({label: 'Save network properties', valign: Gtk.Align.CENTER,
            css_classes: ['suggested-action'], sensitive: false});
        settings.set_header_suffix(save);
        page.add(settings);
        const sharing = new Adw.PreferencesGroup({title: 'Share with a QR code'});
        const shareHint = 'Scan with your phone to join. Showing it requires your password.';
        const shareRow = new Adw.ActionRow({title: 'Wi-Fi QR code', subtitle: shareHint, use_markup: false});
        shareRow.add_prefix(new Gtk.Image({icon_name: 'camera-photo-symbolic'}));
        const qr = new Gtk.DrawingArea({content_width: 192, content_height: 192, margin_top: 12,
            halign: Gtk.Align.CENTER, visible: false,
            accessible_role: Gtk.AccessibleRole.IMG, tooltip_text: 'Scan this Wi-Fi QR code with your phone camera'});
        let matrix = null;
        let qrLoading = false;
        let qrSSID = null;
        let qrRevision = 0;
        qr.set_draw_func((_area, cr, width, height) => {
            drawQR(cr, width, height, matrix);
        });
        const revealQR = new Gtk.Button({label: 'Show', valign: Gtk.Align.CENTER});
        shareRow.add_suffix(revealQR);
        shareRow.activatable_widget = revealQR;
        sharing.add(shareRow);
        sharing.add(qr);
        page.add(sharing);
        window.add(page);
        window.add(controls);
        let dashboard;
        let busy = false;
        let updating = false;
        let loaded = false;
        let polling = false;
        let active = true;
        let enabled = false;
        let refreshPending = false;
        let failed = false;
        const hideQR = () => {
            qrRevision++;
            matrix = null;
            qrSSID = null;
            qr.visible = false;
            shareRow.subtitle = shareHint;
            shareRow.subtitle_selectable = false;
            revealQR.label = 'Show';
        };
        const loadQR = async () => {
            if (!active || qrLoading || busy)
                return;
            qrLoading = true;
            const revision = qrRevision;
            revealQR.sensitive = false;
            try {
                const result = await call('GetConnectionQR', null, cancellable);
                if (!active || revision !== qrRevision)
                    return;
                matrix = result.matrix;
                qrSSID = result.ssid;
                qr.visible = true;
                qr.queue_draw();
                shareRow.subtitle = `Password: ${result.password}`;
                shareRow.subtitle_selectable = true;
                revealQR.label = 'Hide';
            } catch (error) {
                const message = errorMessage(error);
                if (active && revision === qrRevision && message)
                    window.add_toast(new Adw.Toast({title: message}));
            } finally {
                qrLoading = false;
                if (active)
                    revealQR.sensitive = true;
            }
        };
        revealQR.connect('clicked', () => {
            if (qr.visible)
                hideQR();
            else
                loadQR();
        });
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
                failed = false;
                guide.visible = false;
                enabled = view.enabled;
                if (qrSSID !== null && qrSSID !== state.ssid)
                    hideQR();
                power.active = enabled;
                power.sensitive = !view.transitioning;
                updating = false;
                const editable = view.editable;
                settings.description = editable ? 'Leave the password blank to keep your current one.' :
                    'Turn off the hotspot in Controls to edit these settings.';
                save.sensitive = editable;
                ssid.sensitive = editable;
                password.sensitive = editable;
                if (!loaded) {
                    ssid.text = state.ssid;
                    loaded = true;
                }
                const statusLabel = view.transitioning ? 'Changing…' : view.on ? 'On' :
                    view.enabled || state.service === 'failed' ? 'Needs attention' : 'Off';
                const devices = state.devices < 0 ? 'Device count unavailable' :
                    `${state.devices} ${state.devices === 1 ? 'device' : 'devices'} connected`;
                info.subtitle = state.error || `${statusLabel} · ${devices}`;
                try {
                    await dashboard.refresh();
                } catch (error) {
                    if (active) {
                        console.warn(`Device refresh failed: ${error}`);
                        dashboard.showUnavailable();
                    }
                }
            } catch (error) {
                if (active) {
                    if (!failed)
                        console.warn(`Status refresh failed: ${error}`);
                    failed = true;
                    guide.visible = isMissing(error);
                    info.subtitle = isMissing(error)
                        ? 'The Hosplot service is not installed.'
                        : 'The Hosplot service is not responding.';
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
            if (method === 'Configure')
                hideQR();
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
        dashboard = deviceDashboard(window, controls, operate, cancellable);
        refresh();
        const timer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 2, () => {
            refresh();
            return GLib.SOURCE_CONTINUE;
        });
        window.connect('close-request', () => {
            active = false;
            matrix = null;
            qr.set_draw_func(null);
            shareRow.subtitle = shareHint;
            cancellable.cancel();
            password.text = '';
            GLib.source_remove(timer);
            return false;
        });
    }
}
