import Adw from 'gi://Adw';
import GLib from 'gi://GLib';
import Gtk from 'gi://Gtk';
import {call} from './client.js';
import {bytes} from './state.js';

export function deviceDashboard(window, page, operate, cancellable) {
    const group = new Adw.PreferencesGroup({title: 'Connected devices and saved policies',
        description: 'Measured AP interface traffic. Rates are bytes/second. Names and IPv4 addresses come from DHCP; unavailable values are shown explicitly. Policies identify MAC addresses, not people.'});
    page.add(group);
    const health = new Adw.ActionRow({title: 'Device monitor', subtitle: 'Checking…'});
    group.add(health);
    const rows = new Map();
    const fields = [['upload_kbps', 'Upload limit (kbit/s, 0 = unlimited)'],
        ['download_kbps', 'Download limit (kbit/s, 0 = unlimited)'],
        ['quota_bytes', 'Combined quota (bytes, 0 = unlimited)']];
    function add(device) {
        const row = new Adw.ExpanderRow({title: device.mac, use_markup: false});
        const telemetry = new Adw.ActionRow({title: 'Measured traffic', use_markup: false});
        row.add_row(telemetry);
        const blocked = new Adw.SwitchRow({title: 'Block this MAC address', active: device.policy.blocked});
        row.add_row(blocked);
        const inputs = {};
        for (const [key, title] of fields) {
            inputs[key] = new Adw.EntryRow({title, text: String(device.policy[key])});
            row.add_row(inputs[key]);
        }
        const action = new Adw.ComboRow({title: 'When quota is reached',
            model: Gtk.StringList.new(['Block until quota is reset', 'Disconnect (reconnects have no data access)']),
            selected: device.policy.quota_action === 'block' ? 0 : 1});
        row.add_row(action);
        const controls = new Adw.ActionRow({title: 'Device actions'});
        for (const [label, method, parameters] of [
            ['Disconnect', 'DisconnectDevice', () => new GLib.Variant('(s)', [device.mac])],
            ['Reset usage', 'ResetDeviceUsage', () => new GLib.Variant('(s)', [device.mac])],
            ['Apply policy', 'SetDevicePolicy', () => {
                const policy = {blocked: blocked.active, quota_action: action.selected === 0 ? 'block' : 'disconnect'};
                for (const [key] of fields) {
                    const text = inputs[key].text;
                    if (!/^\d+$/.test(text) || !Number.isSafeInteger(Number(text))) {
                        window.add_toast(new Adw.Toast({title: 'Limits and quotas must be non-negative whole numbers.'}));
                        return null;
                    }
                    policy[key] = Number(text);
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
                        await operate(method, args);
                    } finally {
                        if (!cancellable.is_cancelled())
                            controls.sensitive = true;
                    }
                }
            });
        }
        row.add_row(controls);
        group.add(row);
        rows.set(device.mac, {row, telemetry});
    }
    return {
        async refresh() {
            const snapshot = await call('GetDevices', null, cancellable);
            if (cancellable.is_cancelled())
                return;
            health.subtitle = snapshot.error || (snapshot.available ? 'Monitoring · policy enforcement active' : 'Unavailable while the hotspot is off or starting');
            for (const device of snapshot.devices) {
                if (!rows.has(device.mac))
                    add(device);
                const {row, telemetry} = rows.get(device.mac);
                const status = device.connected === null ? 'Status unavailable' : device.connected ? 'Connected' : 'Disconnected';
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
