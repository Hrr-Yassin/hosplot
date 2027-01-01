// SPDX-License-Identifier: GPL-3.0-or-later
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import St from 'gi://St';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import * as QuickSettings from 'resource:///org/gnome/shell/ui/quickSettings.js';
import {call, errorMessage, isMissing, SETUP_URL} from './client.js';
import {drawQR, viewState} from './state.js';

const ICON = 'network-wireless-hotspot-symbolic';

const HotspotToggle = GObject.registerClass(
class HosplotToggle extends QuickSettings.QuickMenuToggle {
    constructor(extension) {
        super({title: 'Hotspot', iconName: ICON, toggleMode: false, reactive: false});
        this.menu.setHeader(ICON, 'Hotspot');
        this.qrArea = new St.DrawingArea({width: 192, height: 192, x_expand: true,
            x_align: Clutter.ActorAlign.CENTER, accessible_name: 'Wi-Fi connection QR code'});
        this.qrArea.connect('repaint', area => {
            const cr = area.get_context();
            drawQR(cr, ...area.get_surface_size(), this._qrMatrix);
            cr.$dispose();
        });
        this.qrItem = new PopupMenu.PopupBaseMenuItem({reactive: false, can_focus: false});
        this.qrItem.add_child(this.qrArea);
        this.qrItem.visible = false;
        this.menu.addMenuItem(this.qrItem);
        this.menu.connect('open-state-changed', (_menu, open) => {
            if (open)
                extension.loadQR();
            else
                this.setQR(null);
        });
        this.guideItem = this.menu.addAction('Setup Guide', () => extension.showGuide());
        this.guideItem.visible = false;
        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        this.settingsItem = this.menu.addAction('Hotspot Settings', () => extension.showPreferences());
        this.connect('clicked', () => extension.activateTile());
    }

    /** Show a code, or forget it. It contains the password, so it is only kept while visible. */
    setQR(matrix) {
        this._qrMatrix = matrix;
        this.qrItem.visible = matrix !== null;
        this.qrArea.queue_repaint();
    }
});

const Indicator = GObject.registerClass(
class HosplotIndicator extends QuickSettings.SystemIndicator {
    constructor(extension) {
        super();
        this.icon = this._addIndicator();
        this.icon.icon_name = ICON;
        this.icon.visible = false;
        this.toggle = new HotspotToggle(extension);
        this.quickSettingsItems.push(this.toggle);
    }

    destroy() {
        this.quickSettingsItems.forEach(item => item.destroy());
        super.destroy();
    }
});

export default class HosplotExtension extends Extension {
    enable() {
        this._cancellable = new Gio.Cancellable();
        this._enabled = false;
        this._missing = false;
        this._failed = false;
        this._busy = false;
        this._polling = false;
        this._refreshPending = false;
        this._lastError = '';
        this._indicator = new Indicator(this);
        // At logout GNOME Shell destroys the panel without disabling extensions first.
        this._indicator.toggle.connect('destroy', () => this._release());
        Main.panel.statusArea.quickSettings.addExternalIndicator(this._indicator);
        this._placeAfterPowerMode();
        this._refresh();
        this._timer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 5, () => {
            this._refresh();
            return GLib.SOURCE_CONTINUE;
        });
    }

    disable() {
        const indicator = this._indicator;
        this._release();
        indicator?.destroy();
    }

    /** Stop all activity. Safe to call repeatedly, and while the widgets are being destroyed. */
    _release() {
        this._cancellable?.cancel();
        this._cancellable = null;
        if (this._timer)
            GLib.source_remove(this._timer);
        this._timer = null;
        this._indicator = null;
    }

    _placeAfterPowerMode() {
        const quickSettings = Main.panel.statusArea.quickSettings;
        const powerMode = quickSettings._powerProfiles?.quickSettingsItems?.at(-1);
        const tile = this._indicator.toggle;
        const parent = tile.get_parent();
        if (powerMode && parent === powerMode.get_parent())
            parent.set_child_above_sibling(tile, powerMode);
    }

    activateTile() {
        if (this._missing)
            this.showGuide();
        else
            this.setEnabled(!this._enabled);
    }

    showGuide() {
        Main.panel.closeQuickSettings();
        Gio.AppInfo.launch_default_for_uri(SETUP_URL, global.create_app_launch_context(0, -1));
    }

    async showPreferences() {
        try {
            await this.openPreferences();
            return true;
        } catch (error) {
            console.error(`Hosplot preferences failed: ${error}`);
            if (this._indicator)
                Main.notify('Hosplot', 'Could not open Hotspot Settings.');
            return false;
        }
    }

    async loadQR() {
        const cancellable = this._cancellable;
        const toggle = this._indicator?.toggle;
        if (!toggle || this._missing)
            return;
        try {
            const {matrix} = await call('GetConnectionQR', null, cancellable);
            if (!cancellable.is_cancelled() && toggle.menu.isOpen)
                toggle.setQR(matrix);
        } catch (error) {
            if (!cancellable.is_cancelled())
                console.warn(`Hosplot could not load the QR code: ${error}`);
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
            this._failed = false;
            this._showState(state);
        } catch (error) {
            if (!cancellable.is_cancelled())
                this._showFailure(error);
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

    _showState(state) {
        const {icon, toggle} = this._indicator;
        const view = viewState(state);
        this._placeAfterPowerMode();
        this._missing = false;
        this._enabled = view.enabled;
        toggle.checked = view.on;
        toggle.reactive = !view.transitioning;
        toggle.subtitle = view.needsAttention ? 'Needs attention' : null;
        toggle.guideItem.visible = false;
        icon.visible = view.on;
        icon.set_style(view.on ? 'color: #33d17a;' : null);
        if (state.error && state.error !== this._lastError)
            Main.notify('Hosplot', state.error);
        this._lastError = state.error;
    }

    _showFailure(error) {
        const {icon, toggle} = this._indicator;
        // Polling continues, but one problem deserves one log entry.
        if (!this._failed)
            console.warn(`Hosplot status refresh failed: ${error}`);
        this._failed = true;
        this._missing = isMissing(error);
        this._enabled = false;
        toggle.checked = false;
        toggle.reactive = this._missing;
        toggle.subtitle = this._missing ? 'Service not installed' : 'Service unavailable';
        toggle.setQR(null);
        toggle.guideItem.visible = this._missing;
        icon.visible = false;
        icon.set_style(null);
    }

    async setEnabled(enabled) {
        if (this._busy || !this._indicator?.toggle.reactive)
            return;
        const cancellable = this._cancellable;
        const toggle = this._indicator.toggle;
        const previous = toggle.checked;
        this._busy = true;
        toggle.reactive = false;
        toggle.checked = enabled;
        try {
            await call('SetEnabled', new GLib.Variant('(b)', [enabled]), cancellable);
        } catch (error) {
            if (!cancellable.is_cancelled()) {
                toggle.checked = previous;
                // The next refresh would report the same failure again.
                this._lastError = errorMessage(error);
                if (this._lastError)
                    Main.notify('Hosplot', this._lastError);
            }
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
}
