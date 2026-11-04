import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
const source = await readFile(new URL('../extension/state.js', import.meta.url), 'utf8');
const {viewState, bytes} = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`);
for (const [service, phase, on, transitioning] of [
    ['active', 'running', true, false], ['active', 'starting', false, true],
    ['active', 'waiting-upstream', false, false],
    ['reloading', 'running', false, true], ['refreshing', 'running', false, true],
    ['active', 'degraded', false, false], ['activating', 'starting', false, true],
    ['deactivating', 'running', false, true], ['failed', 'running', false, false],
    ['inactive', 'running', false, false], ['active', 'error', false, false],
]) {
    const view = viewState({service, phase, ssid: 'Test'});
    assert.equal(view.on, on);
    const enabled = ['active', 'activating', 'reloading', 'refreshing'].includes(service);
    assert.equal(view.enabled, enabled);
    assert.equal(!view.enabled, !enabled); // requested SetEnabled target
    assert.equal(view.editable, ['inactive', 'failed'].includes(service));
    const attention = service === 'active' && ['waiting-upstream', 'degraded', 'error'].includes(phase);
    assert.equal(view.needsAttention, attention);
    if (attention) assert.match(view.subtitle, /Needs attention/);
    assert.equal(view.transitioning, transitioning);
    assert.equal(view.icon, on ? 'network-wireless-hotspot-symbolic' : 'network-wireless-offline-symbolic');
}
assert.equal(bytes(null), 'Unavailable');
assert.equal(bytes(0), '0 B');
assert.equal(bytes(2048), '2.0 KiB');
console.log('UI service state and measured/unavailable value tests passed.');

// Exercise the production client with a minimal Gio error API.
const client = (await readFile(new URL('../extension/client.js', import.meta.url), 'utf8'))
    .replace("import Gio from 'gi://Gio';", '')
    .replace("import GLib from 'gi://GLib';", '');
globalThis.Gio = {IOErrorEnum: {CANCELLED: 1}, DBusError: {
    SERVICE_UNKNOWN: 2, NAME_HAS_NO_OWNER: 3,
    get_remote_error: e => e.remote,
    strip_remote_error: e => { e.message = e.message.replace(/^GDBus.Error:[^:]+: ?/, ''); },
}};
const {errorMessage} = await import(`data:text/javascript;base64,${Buffer.from(client).toString('base64')}`);
assert.equal(errorMessage({remote: 'org.fedoraproject.MobileHotspot1.Failed',
    message: 'GDBus.Error:org.fedoraproject.MobileHotspot1.Failed: The hotspot is not active.'}), 'The hotspot is not active.');
assert.match(errorMessage({remote: 'other', message: 'SECRET'}), /Operation failed/);
assert.equal(errorMessage({matches: (domain, code) => code === 1}), null);
assert.match(errorMessage({remote: 'org.fedoraproject.MobileHotspot1.Busy'}), /busy/);
assert.match(errorMessage({matches: (domain, code) => code === 2}), /unavailable/);
assert.match(errorMessage({message: 'Authorization denied or cancelled.'}), /active local session/);
console.log('Safe remote error presentation tests passed.');

// Run the actual dashboard against small widget doubles, without GTK or a session.
class Widget {
    constructor(properties = {}) { Object.assign(this, properties); this.children = []; this.signals = {}; }
    add_row(row) { this.children.push(row); }
    add_suffix(row) { this.children.push(row); }
    add(row) { this.children.push(row); }
    remove(row) { this.children.splice(this.children.indexOf(row), 1); }
    connect(name, callback) { this.signals[name] = callback; }
}
globalThis.Adw = Object.fromEntries(['PreferencesGroup', 'ActionRow', 'ExpanderRow', 'SwitchRow', 'EntryRow', 'ComboRow', 'Toast'].map(name => [name, Widget]));
globalThis.Gtk = {Button: Widget, Align: {CENTER: 0}, StringList: {new: values => values}};
globalThis.GLib = {Variant: class { constructor(type, value) { this.value = value; } }};
globalThis.bytes = bytes;
const saved = {blocked: false, upload_kbps: 10, download_kbps: 0, quota_bytes: 0, quota_action: 'block'};
const device = {mac: '02:11:22:33:44:55', policy: saved, connected: null,
    duration_seconds: null, upload_bytes: 0, download_bytes: 0};
const snapshot = {devices: [device], available: false, error: ''};
globalThis.call = async () => structuredClone(snapshot);
const dashboardSource = (await readFile(new URL('../extension/devices.js', import.meta.url), 'utf8'))
    .replace(/^import .*;\n/gm, '');
const {deviceDashboard} = await import(`data:text/javascript;base64,${Buffer.from(dashboardSource).toString('base64')}`);
const page = new Widget();
const dashboard = deviceDashboard({add_toast() {}}, page, async method => {
    if (method === 'SetDevicePolicy') saved.upload_kbps = 42;
    if (method === 'ResetDeviceUsage') saved.download_kbps = 7;
    return true;
}, {is_cancelled: () => false});
await dashboard.refresh();
const row = page.children[0].children[1];
assert.match(row.title, /Hotspot off/);
snapshot.error = 'Monitoring failed';
await dashboard.refresh();
assert.match(row.title, /Status unavailable/);
const uploadInput = row.children[2];
uploadInput.text = '123';
uploadInput.signals.changed();
saved.upload_kbps = 25;
await dashboard.refresh();
assert.equal(uploadInput.text, '123', 'polling must preserve an unsaved edit');
const controls = row.children.at(-1);
await controls.children.find(button => button.label === 'Apply policy').signals.clicked();
await dashboard.refresh();
assert.equal(uploadInput.text, '42', 'successful Apply must refresh saved policy fields');
await controls.children.find(button => button.label === 'Reset usage').signals.clicked();
await dashboard.refresh();
assert.equal(row.children[3].text, '7', 'successful Reset must refresh saved policy fields');
console.log('Dashboard off/error status and policy edit/refresh tests passed.');

const shell = await readFile(new URL('../extension/extension.js', import.meta.url), 'utf8');
const preferences = await readFile(new URL('../extension/prefs.js', import.meta.url), 'utf8');
assert.match(shell, /toggle\.checked = view\.on/);
assert.match(shell, /setEnabled\(!this\._enabled\)/);
assert.match(preferences, /power\.active = enabled/);
assert.match(preferences, /new GLib\.Variant\('\(b\)', \[!enabled\]\)/);

uploadInput.text = '999';
uploadInput.signals.changed();
await controls.children.find(button => button.label === 'Reset usage').signals.clicked();
await dashboard.refresh();
assert.equal(uploadInput.text, '999', 'Reset must preserve an unsaved policy edit');
