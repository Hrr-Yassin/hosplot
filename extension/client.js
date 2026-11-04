import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

export const NAME = 'org.fedoraproject.MobileHotspot1';
export const PATH = '/org/fedoraproject/MobileHotspot1';

export function call(method, parameters = null, cancellable = null) {
    return new Promise((resolve, reject) => {
        Gio.DBus.system.call(NAME, PATH, NAME, method, parameters,
            ['GetStatus', 'GetDevices', 'GetConnectionQR'].includes(method) ? new GLib.VariantType('(s)') : null,
            Gio.DBusCallFlags.NONE, ['GetStatus', 'GetDevices'].includes(method) ? 10000 : 180000, cancellable, (connection, result) => {
                try {
                    const value = connection.call_finish(result).deepUnpack();
                    resolve(['GetStatus', 'GetDevices', 'GetConnectionQR'].includes(method) ? JSON.parse(value[0]) : null);
                } catch (error) {
                    reject(error);
                }
            });
    });
}

export function errorMessage(error) {
    if (error.matches?.(Gio.IOErrorEnum, Gio.IOErrorEnum.CANCELLED))
        return null;
    const remote = Gio.DBusError.get_remote_error(error);
    if (remote === `${NAME}.Busy`)
        return 'The hotspot controller is busy. Try again shortly.';
    if (error.matches?.(Gio.DBusError, Gio.DBusError.SERVICE_UNKNOWN) ||
        error.matches?.(Gio.DBusError, Gio.DBusError.NAME_HAS_NO_OWNER))
        return 'Hotspot controller unavailable. Install or restart fedora-mobile-hotspot-control.service.';
    if (error.message?.includes('Authorization denied or cancelled.'))
        return 'Authorization denied or cancelled. Use an active local session; device and network edits require an administrator.';
    if (remote === `${NAME}.Failed`) {
        Gio.DBusError.strip_remote_error(error);
        return error.message;
    }
    // Never display raw transport errors, which may contain method arguments.
    return 'Operation failed or authorization was cancelled. Check that the desktop controller is installed. For hotspot failures, run sudo fedora-mobile-hotspot doctor.';
}
