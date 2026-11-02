import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
const source = await readFile(new URL('../extension/state.js', import.meta.url), 'utf8');
const {viewState, bytes} = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`);
for (const [service, phase, on, transitioning] of [
    ['active', 'running', true, false], ['active', 'starting', false, true],
    ['active', 'degraded', false, false], ['activating', 'starting', false, true],
    ['deactivating', 'running', false, true], ['failed', 'running', false, false],
    ['inactive', 'running', false, false], ['active', 'error', false, false],
]) {
    const view = viewState({service, phase, ssid: 'Test'});
    assert.equal(view.on, on);
    assert.equal(view.transitioning, transitioning);
    assert.equal(view.icon, on ? 'network-wireless-hotspot-symbolic' : 'network-wireless-offline-symbolic');
}
assert.equal(bytes(null), 'Unavailable');
assert.equal(bytes(0), '0 B');
assert.equal(bytes(2048), '2.0 KiB');
console.log('UI service state and measured/unavailable value tests passed.');
