"""Narrow privileged adapter for the existing hotspot engine. No Shell dependencies."""
import configparser
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
from devices import associated_macs

ENGINE = Path('/usr/local/sbin/fedora-mobile-hotspot')


def load_engine(path=ENGINE):
    loader = importlib.machinery.SourceFileLoader('fmh_engine', str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class ControlError(Exception):
    pass


class Controller:
    def __init__(self, engine=None):
        self.engine = engine or load_engine()
        self.lock = threading.Lock()

    def command(self, args, timeout=10):
        # No shell, credentials in argv, or captured output forwarded to desktop clients.
        result = subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                                env=dict(os.environ, LC_ALL='C'))
        return result.returncode, result.stdout

    def service_state(self):
        rc, out = self.command(['systemctl', 'show', self.engine.UNIT,
                                '--property=ActiveState', '--value'], timeout=3)
        if rc or out.strip() not in ('active', 'inactive', 'failed', 'activating',
                                     'deactivating', 'reloading', 'refreshing', 'maintenance'):
            raise ControlError('Cannot query the hotspot unit. Check its installation.')
        return out.strip()

    def status(self):
        service = self.service_state()
        cfg = self.engine.load_config()
        state = self.engine.read_state() if service == 'active' else {}
        count = -1
        if service == 'active' and state.get('phase') == 'running':
            # Replies must use a shared runtime path, outside PrivateTmp.
            ctrl = str(self.engine.RUN / 'hostapd')
            try:
                rc, out = self.command(['hostapd_cli', '-p', ctrl, '-s', ctrl,
                                        '-i', cfg['ap_iface'], 'all_sta'], timeout=3)
            except subprocess.TimeoutExpired:
                rc, out = 124, ''
            if rc == 0 and 'FAIL' not in out:
                count = len(associated_macs(out))
        # Explicit allowlist: never serialize configuration or raw state/error output.
        return json.dumps({'service': service, 'phase': state.get('phase', service),
                           'ssid': cfg['ssid'], 'devices': count,
                           'error': ('Hotspot needs attention. Run sudo fedora-mobile-hotspot doctor '
                                     'and inspect the service journal.')
                           if service == 'failed' or state.get('phase') in ('error', 'degraded') else ''})

    def connection_qr(self):
        # Credentials stay out of status replies, command arguments and disk artifacts.
        try:
            import qrcode
        except ImportError:
            raise ControlError('Install python3-qrcode to display the Wi-Fi QR code.') from None
        with self.lock:
            cfg = self.engine.load_config()
            def escape(value):
                return "".join("\\" + char if char in "\\;,:\"" else char for char in value)
            payload = f"WIFI:T:WPA;S:{escape(cfg['ssid'])};P:{escape(cfg['passphrase'])};;"
            code = qrcode.QRCode(border=4, error_correction=qrcode.constants.ERROR_CORRECT_M)
            code.add_data(payload)
            code.make(fit=True)
            return json.dumps({'ssid': cfg['ssid'], 'matrix': code.get_matrix()})

    def set_enabled(self, enabled):
        with self.lock:
            rc, _ = self.command([str(ENGINE), 'start' if enabled else 'stop'], timeout=100)
            if rc:
                raise ControlError('Hotspot operation failed. Run sudo fedora-mobile-hotspot doctor '
                                   'and inspect journalctl -u fedora-mobile-hotspot.')

    def configure(self, ssid, password):
        with self.lock:
            if self.service_state() not in ('inactive', 'failed'):
                raise ControlError('Turn off the hotspot before changing its settings.')
            cfg = self.engine.load_config()
            cfg['ssid'] = ssid
            if password:
                cfg['passphrase'] = password
            try:
                self.engine.validate(cfg)
            except self.engine.HotspotError:
                raise ControlError('Use an SSID of 1-32 UTF-8 bytes and a password of '
                                   '8-63 printable ASCII characters without line breaks.') from None
            self._save(cfg, bool(password))

    def _save(self, cfg, change_password):
        path = self.engine.CONF
        # Refuse unexpected links rather than following them as root.
        if path.is_symlink():
            raise ControlError('Configuration symlinks are not supported by the graphical editor.')
        text = path.read_text() if path.exists() else '[hotspot]\n'
        lines = text.splitlines(keepends=True)
        section = False
        found = set()
        keys = {'ssid': cfg['ssid']}
        if change_password:
            keys['passphrase'] = cfg['passphrase']
        # Preserve unrelated keys, sections and comments; ConfigParser validates the result.
        result = []
        def append_missing():
            for key, value in keys.items():
                if key not in found:
                    result.append(f'{key} = {value}\n')
                    found.add(key)
        seen_section = False
        for line in lines:
            if line.lstrip().startswith('['):
                if section:
                    append_missing()
                section = line.strip() == '[hotspot]'
                seen_section |= section
            match = re.match(r'\s*([^#;\s:=]+)\s*[:=]', line) if section else None
            if match and match[1].lower() in keys:
                key = match[1].lower()
                result.append(f'{key} = {keys[key]}\n')
                found.add(key)
            else:
                result.append(line if line.endswith('\n') else line + '\n')
        if not seen_section:
            result.append('[hotspot]\n')
        append_missing()
        content = ''.join(result)
        parser = configparser.ConfigParser(interpolation=None)
        parser.read_string(content)
        # ConfigParser trims surrounding whitespace; reject edits that would silently change SSID.
        if any(parser['hotspot'][key] != value for key, value in keys.items()):
            raise ControlError('Network properties cannot begin or end with whitespace in this configuration format.')
        self.engine.validate(dict(self.engine.DEFAULTS, **dict(parser['hotspot'])))
        fd, temporary = tempfile.mkstemp(prefix='.fmh-', dir=path.parent)
        try:
            with os.fdopen(fd, 'w') as stream:
                os.fchmod(stream.fileno(), 0o600)
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
