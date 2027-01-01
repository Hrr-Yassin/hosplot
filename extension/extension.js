// SPDX-License-Identifier: GPL-3.0-or-later
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import * as QuickSettings from 'resource:///org/gnome/shell/ui/quickSettings.js';
import {call, errorMessage, isMissing, SETUP_URL} from './client.js';
import {QRDialog} from './qrDialog.js';
import {viewState} from './state.js';

const ICON = 'network-wireless-hotspot-symbolic';

const HotspotToggle = GObject.registerClass(
class HosplotToggle extends QuickSettings.QuickMenuToggle {
    constructor(extension) {
        super({title: 'Hotspot', iconName: ICON, toggleMode: false, reactive: false});
        this.menu.setHeader(ICON, 'Hotspot');
        this.qrItem = this.menu.addAction('Show QR Code…', () => extension.showQR());
        this.guideItem = this.menu.addAction('Setup Guide', () => extension.showGuide());
        this.guideItem.visible = false;
        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        this.settingsItem = this.menu.addAction('Hotspot Settings', () => extension.showPreferences());
        this.connect('clicked', () => extension.activateTile());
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
        this._qrPending = false;
        this._dialog?.destroy();
        this._dialog = null;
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

    async showQR() {
        if (!this._indicator || this._qrPending || this._dialog)
            return;
        const cancellable = this._cancellable;
        this._qrPending = true;
        try {
            const connection = await call('GetConnectionQR', null, cancellable);
            if (cancellable.is_cancelled())
                return;
            this._dialog = new QRDialog(connection);
            this._dialog.connect('destroy', () => (this._dialog = null));
            this._dialog.open();
        } catch (error) {
            const message = errorMessage(error);
            if (!cancellable.is_cancelled() && message)
                Main.notify('Hosplot', message);
        } finally {
            if (!cancellable.is_cancelled())
                this._qrPending = false;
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
        toggle.qrItem.visible = true;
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
        toggle.qrItem.visible = false;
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
