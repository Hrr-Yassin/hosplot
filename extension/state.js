// Pure presentation logic, shared by Shell and preferences and tested without GI.
export function viewState(state) {
    const transitioning = ['activating', 'deactivating', 'reloading', 'refreshing'].includes(state.service) ||
        (state.service === 'active' && state.phase === 'starting');
    const on = state.service === 'active' && state.phase === 'running';
    const enabled = ['active', 'activating', 'reloading', 'refreshing'].includes(state.service);
    const needsAttention = state.service === 'active' && ['degraded', 'error', 'waiting-upstream'].includes(state.phase);
    return {on, enabled, transitioning, needsAttention, editable: ['inactive', 'failed'].includes(state.service),
        subtitle: `${on ? 'On' : transitioning ? 'Changing' : state.service === 'failed' ? 'Failed' : state.service === 'active' ? 'Needs attention' : 'Off'} · ${state.ssid}`,
        icon: on ? 'network-wireless-hotspot-symbolic' : 'network-wireless-offline-symbolic'};
}

export function bytes(value) {
    if (value === null || value === undefined)
        return 'Unavailable';
    if (value < 1024)
        return `${Math.round(value)} B`;
    if (value < 1024 * 1024)
        return `${(value / 1024).toFixed(1)} KiB`;
    return `${(value / (1024 * 1024)).toFixed(2)} MiB`;
}
