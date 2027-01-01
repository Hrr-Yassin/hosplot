// SPDX-License-Identifier: GPL-3.0-or-later
// Presentation logic shared by GNOME Shell and the preferences window. Imports nothing.

export function viewState(state) {
    const transitioning = ['activating', 'deactivating', 'reloading', 'refreshing'].includes(state.service) ||
        (state.service === 'active' && state.phase === 'starting');
    return {
        on: state.service === 'active' && state.phase === 'running',
        enabled: ['active', 'activating', 'reloading', 'refreshing'].includes(state.service),
        transitioning,
        needsAttention: state.service === 'active' &&
            ['degraded', 'error', 'waiting-upstream'].includes(state.phase),
        editable: ['inactive', 'failed'].includes(state.service),
    };
}

export function bytes(value) {
    if (value === null || value === undefined)
        return 'Unavailable';
    if (value < 1e3)
        return `${Math.round(value)} B`;
    if (value < 1e6)
        return `${(value / 1e3).toFixed(1)} kB`;
    if (value < 1e9)
        return `${(value / 1e6).toFixed(1)} MB`;
    return `${(value / 1e9).toFixed(2)} GB`;
}

/** Draw a QR matrix, which includes its quiet zone, centered on a white background. */
export function drawQR(cr, width, height, matrix) {
    cr.setSourceRGB(1, 1, 1);
    cr.paint();
    if (!matrix)
        return;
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
