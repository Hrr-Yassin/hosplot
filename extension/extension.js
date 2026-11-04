import Gio from 'gi://Gio';
import St from 'gi://St';
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import * as QuickSettings from 'resource:///org/gnome/shell/ui/quickSettings.js';
import {call, errorMessage} from './client.js';
import {viewState} from './state.js';

const HotspotToggle = GObject.registerClass(
class HotspotToggle extends QuickSettings.QuickMenuToggle {
    constructor(extension) {
        super({title: 'Mobile Hotspot', subtitle: 'Connecting…',
            iconName: 'network-wireless-hotspot-symbolic', toggleMode: false, reactive: false});
        this.menu.setHeader('network-wireless-hotspot-symbolic', 'Mobile Hotspot',
            'Share your Wi-Fi connection');
        this.statusItem = new PopupMenu.PopupMenuItem('Checking service…', {reactive: false});
        this.devicesItem = new PopupMenu.PopupMenuItem('Connected devices: unknown');
        this.devicesItem.connect('activate', () => extension.showPreferences());
        this.menu.addMenuItem(this.statusItem);
        this.menu.addMenuItem(this.devicesItem);
        this.powerItem = this.menu.addAction('Start Hotspot',
            () => extension.setEnabled(!this._enabled));
        this.qrItem = new PopupMenu.PopupBaseMenuItem({reactive: false, can_focus: false});
        const card = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, x_expand: true,
            style: 'spacing: 8px; padding: 12px;'});
        this.qrTitle = new St.Label({text: 'Scan to connect', x_align: Clutter.ActorAlign.CENTER});
        this.qrArea = new St.DrawingArea({width: 192, height: 192,
            x_align: Clutter.ActorAlign.CENTER, accessible_name: 'Wi-Fi connection QR code'});
        this.qrHint = new St.Label({text: 'Open your phone camera', x_align: Clutter.ActorAlign.CENTER,
            style_class: 'dim-label'});
        this.qrArea.connect('repaint', area => {
            const cr = area.get_context();
            const [width, height] = area.get_surface_size();
            cr.setSourceRGB(1, 1, 1);
            cr.paint();
            const matrix = this.qrMatrix;
            if (matrix) {
                const cell = Math.floor(Math.min(width, height) / matrix.length);
                const left = Math.floor((width - cell * matrix.length) / 2);
                const top = Math.floor((height - cell * matrix.length) / 2);
                cr.setSourceRGB(0, 0, 0);
                matrix.forEach((row, y) => row.forEach((dark, x) => {
                    if (dark)
                        cr.rectangle(left + x * cell, top + y * cell, cell, cell);
                }));
                cr.fill();
            }
            cr.$dispose();
        });
        card.add_child(this.qrTitle);
        card.add_child(this.qrArea);
        card.add_child(this.qrHint);
        this.qrItem.add_child(card);
        this.menu.addMenuItem(this.qrItem, 0);
        this.qrItem.visible = true;
        this.menu.connect('open-state-changed', (_menu, open) => {
            if (open)
                extension.showQR();
            if (!open) {
                this.qrRequest?.cancel();
                this.qrRequest = null;
                this.qrMatrix = null;
                this.qrArea.queue_repaint();
            }
        });
        this.menu.addAction('Hotspot Settings', () => extension.showPreferences());
        this.connect('clicked', () => extension.setEnabled(!this._enabled));
    }
});

const Indicator = GObject.registerClass(
class Indicator extends QuickSettings.SystemIndicator {
    constructor(extension) {
        super();
        this.icon = this._addIndicator();
        this.icon.icon_name = 'network-wireless-hotspot-symbolic';
        this.icon.visible = false;
        this.toggle = new HotspotToggle(extension);
        this.quickSettingsItems.push(this.toggle);
    }

    destroy() {
        this.quickSettingsItems.forEach(item => item.destroy());
        super.destroy();
    }
});

export default class HotspotExtension extends Extension {
    enable() {
        this._cancellable = new Gio.Cancellable();
        this._indicator = new Indicator(this);
        Main.panel.statusArea.quickSettings.addExternalIndicator(this._indicator);
        this._placeAfterPowerMode();
        this._busy = false;
        this._polling = false;
        this._lastError = '';
        this._refreshPending = false;
        this._refresh();
        this._timer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 5, () => {
            this._refresh();
            return GLib.SOURCE_CONTINUE;
        });
    }

    _placeAfterPowerMode() {
        const quickSettings = Main.panel.statusArea.quickSettings;
        const powerMode = quickSettings._powerProfiles?.quickSettingsItems?.at(-1);
        const tile = this._indicator.toggle;
        const parent = tile.get_parent();
        if (powerMode && parent === powerMode.get_parent())
            parent.set_child_above_sibling(tile, powerMode);
    }

    async showPreferences() {
        try {
            await this.openPreferences();
            return true;
        } catch (error) {
            console.error(`Mobile Hotspot preferences failed: ${error.name}: ${error.message}`);
            if (this._indicator)
                Main.notify('Mobile Hotspot', 'Could not open Hotspot Settings. Check the GNOME Shell journal.');
            return false;
        }
    }

    async showQR() {
        const toggle = this._indicator?.toggle;
        // QR loading responds only to an explicitly opened submenu.
        if (!toggle?.menu.isOpen || toggle.qrRequest)
            return;
        const cancellable = new Gio.Cancellable();
        toggle.qrRequest = cancellable;
        toggle.qrItem.visible = true;
        toggle.qrMatrix = null;
        toggle.qrArea.visible = false;
        toggle.qrTitle.text = 'Wi-Fi connection';
        toggle.qrHint.text = 'Loading…';
        try {
            const result = await call('GetConnectionQR', null, cancellable);
            if (cancellable.is_cancelled() || !toggle.menu.isOpen)
                return;
            toggle.qrMatrix = result.matrix;
            toggle.qrTitle.text = result.ssid;
            toggle.qrHint.text = 'Scan with your phone to connect';
            toggle.qrArea.visible = true;
            toggle.qrArea.queue_repaint();
        } catch (error) {
            if (!cancellable.is_cancelled())
                toggle.qrHint.text = errorMessage(error) ?? 'Could not load QR code';
        } finally {
            if (toggle.qrRequest === cancellable)
                toggle.qrRequest = null;
        }
    }

    async _refresh() {
        if (this._polling || !this._indicator)
            return;
        this._polling = true;
        const cancellable = this._cancellable;
        try {
            const state = await call('GetStatus', null, cancellable);
            if (cancellable.is_cancelled() || this._busy)
                return;
            const toggle = this._indicator.toggle;
            const view = viewState(state);
            this._placeAfterPowerMode();
            toggle._enabled = view.enabled;
            toggle.checked = view.on;
            toggle.powerItem.label.text = view.enabled ? 'Stop Hotspot' : 'Start Hotspot';
            toggle.powerItem.setSensitive(!view.transitioning);
            toggle.iconName = view.icon;
            toggle.subtitle = view.subtitle;
            toggle.statusItem.label.text = `Status: ${state.phase}`;
            toggle.devicesItem.label.text = `Connected devices: ${state.devices < 0 ? 'unknown' : state.devices}`;
            toggle.reactive = !this._busy && !view.transitioning;
            this._indicator.icon.visible = view.on;
            this._indicator.icon.icon_name = view.icon;
            this._indicator.icon.set_style(view.on ? 'color: #33d17a;' : null);
            if (state.error && state.error !== this._lastError)
                Main.notify('Mobile Hotspot', state.error);
            this._lastError = state.error;
        } catch (error) {
            if (!cancellable.is_cancelled()) {
                console.warn(`Mobile Hotspot status refresh failed: ${error.stack ?? error.name}`);
                this._indicator.toggle.subtitle = 'Controller unavailable';
                this._indicator.toggle.checked = false;
                this._indicator.toggle.iconName = 'network-wireless-offline-symbolic';
                this._indicator.icon.visible = false;
                this._indicator.icon.icon_name = 'network-wireless-offline-symbolic';
                this._indicator.icon.set_style(null);
                this._indicator.toggle.reactive = false;
                this._indicator.toggle.powerItem.setSensitive(false);
                this._indicator.toggle.statusItem.label.text = 'Check the desktop controller installation';
                this._indicator.toggle.devicesItem.label.text = 'Connected devices: unknown';
            }
        } finally {
            if (!cancellable.is_cancelled()) {
                this._polling = false;
                if (this._refreshPending) {
                    this._refreshPending = false;
                    this._refresh();
                }
            }
        }
    }

    async setEnabled(enabled) {
        if (this._busy || !this._indicator || !this._indicator.toggle.reactive)
            return;
        const cancellable = this._cancellable;
        this._busy = true;
        this._indicator.toggle.reactive = false;
        this._indicator.toggle.powerItem.setSensitive(false);
        this._indicator.toggle.subtitle = enabled ? 'Starting…' : 'Stopping…';
        try {
            await call('SetEnabled', new GLib.Variant('(b)', [enabled]), cancellable);
        } catch (error) {
            const message = errorMessage(error);
            if (!cancellable.is_cancelled() && message)
                Main.notify('Mobile Hotspot', message);
        } finally {
            if (!cancellable.is_cancelled()) {
                this._busy = false;
                if (this._polling)
                    this._refreshPending = true;
                else
                    this._refresh();
            }
        }
    }

    disable() {
        this._cancellable.cancel();
        this._indicator.toggle.qrRequest?.cancel();
        if (this._timer)
            GLib.source_remove(this._timer);
        this._timer = null;
        this._indicator.destroy();
        this._indicator = null;
        this._cancellable = null;
    }
}
