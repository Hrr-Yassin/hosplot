// SPDX-License-Identifier: GPL-3.0-or-later
import Clutter from 'gi://Clutter';
import GObject from 'gi://GObject';
import St from 'gi://St';
import {ModalDialog} from 'resource:///org/gnome/shell/ui/modalDialog.js';
import {drawQR} from './state.js';

export const QRDialog = GObject.registerClass(
class HosplotQRDialog extends ModalDialog {
    constructor({ssid, password, matrix}) {
        super();
        const box = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, style: 'spacing: 12px;'});
        const label = (text, style = null) => box.add_child(new St.Label({text, style,
            x_align: Clutter.ActorAlign.CENTER}));
        label(ssid, 'font-weight: bold; font-size: 1.3em;');
        const area = new St.DrawingArea({width: 240, height: 240, x_align: Clutter.ActorAlign.CENTER,
            accessible_name: 'Wi-Fi connection QR code'});
        area.connect('repaint', () => {
            const cr = area.get_context();
            drawQR(cr, ...area.get_surface_size(), matrix);
            cr.$dispose();
        });
        box.add_child(area);
        label(`Password: ${password}`);
        this.contentLayout.add_child(box);
        this.setButtons([{label: 'Close', action: () => this.close(), default: true, key: Clutter.KEY_Escape}]);
    }
});
