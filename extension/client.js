// SPDX-License-Identifier: GPL-3.0-or-later
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

export const NAME = 'io.github.hrr_yassin.Hosplot';
export const PATH = '/io/github/hrr_yassin/Hosplot';
export const SETUP_URL = 'https://github.com/Hrr-Yassin/fedora-hosplot#installation';

// Methods answering with JSON. The others return nothing.
const QUERIES = ['GetStatus', 'GetDevices', 'GetConnectionQR'];
// Everything else can wait for the user to authenticate, or for Wi-Fi to reconnect.
const QUICK = ['GetStatus', 'GetDevices'];

export function call(method, parameters = null, cancellable = null) {
    const query = QUERIES.includes(method);
    return new Promise((resolve, reject) => {
        Gio.DBus.system.call(NAME, PATH, NAME, method, parameters,
            query ? new GLib.VariantType('(s)') : null, Gio.DBusCallFlags.NONE,
            QUICK.includes(method) ? 10000 : 180000, cancellable, (connection, result) => {
                try {
                    const value = connection.call_finish(result).deepUnpack();
                    resolve(query ? JSON.parse(value[0]) : null);
                } catch (error) {
                    reject(error);
                }
            });
    });
}

/** Whether the system service is absent, as opposed to failing. */
export function isMissing(error) {
    return Boolean(error.matches?.(Gio.DBusError, Gio.DBusError.SERVICE_UNKNOWN) ||
        error.matches?.(Gio.DBusError, Gio.DBusError.NAME_HAS_NO_OWNER));
}

/** A message that is safe to display, or null when the request was cancelled. */
export function errorMessage(error) {
    if (error.matches?.(Gio.IOErrorEnum, Gio.IOErrorEnum.CANCELLED))
        return null;
    if (isMissing(error))
        return 'The Hosplot service is not installed.';
    const remote = Gio.DBusError.get_remote_error(error);
    if (remote === `${NAME}.Busy`)
        return 'The hotspot is busy. Try again shortly.';
    if (error.message?.includes('Authorization denied or cancelled.'))
        return 'Authentication was cancelled or denied.';
    if (remote === `${NAME}.Failed`) {
        Gio.DBusError.strip_remote_error(error);
        return error.message;
    }
    // Raw transport errors may contain method arguments, so never display them.
    return 'Operation failed. Check the Hosplot service journal.';
}
