import Gio from 'gi://Gio';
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
            iconName: 'network-wireless-hotspot-symbolic', toggleMode: false});
        this.menu.setHeader('network-wireless-hotspot-symbolic', 'Mobile Hotspot',
            'Share your Wi-Fi connection');
        this.statusItem = new PopupMenu.PopupMenuItem('Checking service…', {reactive: false});
        this.devicesItem = new PopupMenu.PopupMenuItem('Connected devices: unknown', {reactive: false});
        this.menu.addMenuItem(this.statusItem);
        this.menu.addMenuItem(this.devicesItem);
        this.menu.addAction('Hotspot Settings', () => extension.openPreferences());
        this.connect('clicked', () => extension.setEnabled(!this.checked));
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
        this._busy = false;
        this._polling = false;
        this._lastError = '';
        this._refresh();
        this._timer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 2, () => {
            this._refresh();
            return GLib.SOURCE_CONTINUE;
        });
    }

    async _refresh() {
        if (this._polling || !this._indicator)
            return;
        this._polling = true;
        const cancellable = this._cancellable;
        try {
            const state = await call('GetStatus', null, cancellable);
            if (cancellable.is_cancelled())
                return;
            const toggle = this._indicator.toggle;
            const view = viewState(state);
            toggle.checked = view.on;
            toggle.iconName = view.icon;
            toggle.subtitle = view.subtitle;
            toggle.statusItem.label.text = `Status: ${state.phase}`;
            toggle.devicesItem.label.text = `Connected devices: ${state.devices < 0 ? 'unknown' : state.devices}`;
            toggle.reactive = !this._busy && !view.transitioning;
            this._indicator.icon.visible = view.on;
            this._indicator.icon.set_style(view.on ? 'color: #33d17a;' : null);
            if (state.error && state.error !== this._lastError)
                Main.notify('Mobile Hotspot', state.error);
            this._lastError = state.error;
        } catch (_error) {
            if (!cancellable.is_cancelled()) {
                this._indicator.toggle.subtitle = 'Controller unavailable';
                this._indicator.toggle.checked = false;
                this._indicator.toggle.iconName = 'network-wireless-offline-symbolic';
                this._indicator.icon.visible = false;
                this._indicator.toggle.statusItem.label.text = 'Check the desktop controller installation';
                this._indicator.toggle.devicesItem.label.text = 'Connected devices: unknown';
            }
        } finally {
            if (!cancellable.is_cancelled())
                this._polling = false;
        }
    }

    async setEnabled(enabled) {
        if (this._busy)
            return;
        const cancellable = this._cancellable;
        this._busy = true;
        this._indicator.toggle.reactive = false;
        try {
            await call('SetEnabled', new GLib.Variant('(b)', [enabled]), cancellable);
        } catch (error) {
            const message = errorMessage(error);
            if (!cancellable.is_cancelled() && message)
                Main.notify('Mobile Hotspot', message);
        } finally {
            if (!cancellable.is_cancelled()) {
                this._busy = false;
                this._refresh();
            }
        }
    }

    disable() {
        this._cancellable.cancel();
        if (this._timer)
            GLib.source_remove(this._timer);
        this._timer = null;
        this._indicator.destroy();
        this._indicator = null;
        this._cancellable = null;
    }
}
