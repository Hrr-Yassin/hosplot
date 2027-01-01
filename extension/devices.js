// SPDX-License-Identifier: GPL-3.0-or-later
import Adw from 'gi://Adw';
import GLib from 'gi://GLib';
import Gtk from 'gi://Gtk';
import {call} from './client.js';
import {bytes} from './state.js';

export function deviceDashboard(window, page, operate, cancellable) {
    const group = new Adw.PreferencesGroup({title: 'Devices',
        description: 'Open a device to see usage, set limits, or block access.'});
    page.add(group);
    const health = new Adw.ActionRow({title: 'Device monitor', subtitle: 'Checking…'});
    group.add(health);
    const rows = new Map();
    const fields = [['upload_kbps', 'Upload limit (kbit/s, 0 = unlimited)'],
        ['download_kbps', 'Download limit (kbit/s, 0 = unlimited)'],
        ['quota_bytes', 'Combined quota (MB, 0 = unlimited)']];
    // Quotas are stored in bytes and edited in megabytes.
    const shown = (key, value) => String(key === 'quota_bytes' ? value / 1e6 : value);
    function add(device) {
        let dirty = false;
        let syncing = false;
        const changed = () => { if (!syncing) dirty = true; };
        const row = new Adw.ExpanderRow({title: device.mac, use_markup: false});
        const telemetry = new Adw.ActionRow({title: 'Measured traffic', use_markup: false});
        row.add_row(telemetry);
        const blocked = new Adw.SwitchRow({title: 'Block this MAC address', active: device.policy.blocked});
        row.add_row(blocked);
        const inputs = {};
        for (const [key, title] of fields) {
            inputs[key] = new Adw.EntryRow({title, text: shown(key, device.policy[key])});
            row.add_row(inputs[key]);
        }
        const action = new Adw.ComboRow({title: 'When quota is reached',
            model: Gtk.StringList.new(['Block until quota is reset', 'Disconnect (reconnects have no data access)']),
            selected: device.policy.quota_action === 'block' ? 0 : 1});
        row.add_row(action);
        blocked.connect('notify::active', changed);
        action.connect('notify::selected', changed);
        for (const input of Object.values(inputs))
            input.connect('changed', changed);
        const controls = new Adw.ActionRow({title: 'Device actions'});
        for (const [label, method, parameters] of [
            ['Disconnect', 'DisconnectDevice', () => new GLib.Variant('(s)', [device.mac])],
            ['Reset usage', 'ResetDeviceUsage', () => new GLib.Variant('(s)', [device.mac])],
            ['Apply policy', 'SetDevicePolicy', () => {
                const policy = {blocked: blocked.active, quota_action: action.selected === 0 ? 'block' : 'disconnect'};
                for (const [key] of fields) {
                    const quota = key === 'quota_bytes';
                    const text = inputs[key].text.trim().replace(',', '.');
                    const value = quota ? Math.round(Number(text) * 1e6) : Number(text);
                    if (!(quota ? /^\d+(\.\d+)?$/ : /^\d+$/).test(text) || value > (quota ? 1e15 : 1e7)) {
                        window.add_toast(new Adw.Toast({title: 'Use 0–10,000,000 kbit/s for limits and 0–1,000,000,000 MB for the quota.'}));
                        return null;
                    }
                    policy[key] = value;
                }
                return new GLib.Variant('(ss)', [device.mac, JSON.stringify(policy)]);
            }],
        ]) {
            const button = new Gtk.Button({label, valign: Gtk.Align.CENTER});
            controls.add_suffix(button);
            button.connect('clicked', async () => {
                const args = parameters();
                if (args) {
                    controls.sensitive = false;
                    try {
                        const revision = JSON.stringify([blocked.active, action.selected,
                            ...fields.map(([key]) => inputs[key].text)]);
                        const success = await operate(method, args);
                        if (cancellable.is_cancelled())
                            return;
                        if (success && method === 'SetDevicePolicy' && revision === JSON.stringify([blocked.active, action.selected,
                            ...fields.map(([key]) => inputs[key].text)]))
                            dirty = false;
                    } finally {
                        if (!cancellable.is_cancelled())
                            controls.sensitive = true;
                    }
                }
            });
        }
        row.add_row(controls);
        group.add(row);
        rows.set(device.mac, {row, telemetry, syncPolicy(policy) {
            if (dirty)
                return;
            syncing = true;
            blocked.active = policy.blocked;
            action.selected = policy.quota_action === 'block' ? 0 : 1;
            for (const [key] of fields)
                inputs[key].text = shown(key, policy[key]);
            syncing = false;
        }});
    }
    return {
        showUnavailable() {
            health.subtitle = 'Device monitor unavailable';
        },
        setBusy(busy) {
            group.sensitive = !busy;
        },
        async refresh() {
            const snapshot = await call('GetDevices', null, cancellable);
            if (cancellable.is_cancelled())
                return;
            health.subtitle = snapshot.error || (snapshot.devices.length === 0 ? 'No connected devices or saved policies' : snapshot.available ? 'Monitoring · policy enforcement active' : 'Unavailable while the hotspot is off or starting');
            const present = new Set(snapshot.devices.map(device => device.mac));
            for (const [mac, entry] of rows) {
                if (!present.has(mac)) {
                    group.remove(entry.row);
                    rows.delete(mac);
                }
            }
            for (const device of snapshot.devices) {
                if (!rows.has(device.mac))
                    add(device);
                const {row, telemetry, syncPolicy} = rows.get(device.mac);
                syncPolicy(device.policy);
                const status = device.connected === null ? (snapshot.error ? 'Status unavailable' : 'Hotspot off') : device.connected ? 'Connected' : 'Disconnected';
                row.title = `${device.name || 'Unknown device'} · ${status}${device.quota_reached ? ' · Quota reached' : ''}`;
                row.subtitle = `${device.mac} · ${device.connected ? 'IPv4' : 'Last known IPv4'}: ${device.ipv4 || 'Unavailable'}${device.randomized ? ' · Locally administered MAC (may be randomized)' : ''}`;
                const duration = device.duration_seconds === null ? 'Unavailable' : `${device.duration_seconds} s (observed)`;
                const policy = device.policy;
                telemetry.subtitle = `Upload: ${bytes(device.upload_bps)}/s · Download: ${bytes(device.download_bps)}/s\n` +
                    `Totals: ↑ ${bytes(device.upload_bytes)} · ↓ ${bytes(device.download_bytes)} · Duration: ${duration}\n` +
                    `Saved policy: ${policy.blocked ? 'Blocked' : 'Allowed'} · ↑ ${policy.upload_kbps} kbit/s · ↓ ${policy.download_kbps} kbit/s · Quota: ${policy.quota_bytes ? bytes(policy.quota_bytes) : 'Unlimited'}`;
            }
        },
    };
}
