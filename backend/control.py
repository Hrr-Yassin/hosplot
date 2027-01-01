# SPDX-License-Identifier: GPL-3.0-or-later
"""Narrow privileged adapter for the existing hotspot engine. No Shell dependencies."""
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import threading
from devices import associated_macs
from errors import ControlError, ServiceQueryError

# PREFIX/lib/hosplot/control.py belongs to PREFIX/bin/hosplot.
ENGINE = Path(__file__).resolve().parents[2] / 'bin/hosplot'

# The engine publishes only these identifiers; its own messages may name networks or commands.
REASONS = {
    'forbidden-channel': 'Your Wi-Fi uses a channel where this adapter cannot host a hotspot. '
                         'Connect to a 2.4 GHz network; sharing resumes automatically if it is still on.',
    'unsupported-adapter': 'This Wi-Fi adapter cannot share a connection while it is using it.',
    'no-upstream': 'Connect to a Wi-Fi network first, then turn on the hotspot.',
    'no-wifi': 'No usable Wi-Fi adapter was found. Check airplane mode.',
    'missing-tool': 'A required program is missing. Run sudo hosplot doctor for details.',
    'firewall': 'The hotspot firewall could not be applied, so sharing was refused. Run sudo hosplot doctor.',
    'conflict': 'Another service or network conflicts with the hotspot. Run sudo hosplot doctor.',
}


def load_engine(path=ENGINE):
    loader = importlib.machinery.SourceFileLoader('hosplot_engine', str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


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
        query = ['systemctl', 'show', self.engine.UNIT, '--property=ActiveState', '--value']
        try:
            rc, out = self.command(query, timeout=3)
        except subprocess.TimeoutExpired:
            # A busy computer can need longer than usual: be patient once.
            try:
                rc, out = self.command(query, timeout=10)
            except subprocess.TimeoutExpired:
                raise ServiceQueryError('The system is too busy to report the hotspot state.') from None
        if rc or out.strip() not in ('active', 'inactive', 'failed', 'activating',
                                     'deactivating', 'reloading', 'refreshing', 'maintenance'):
            raise ServiceQueryError('Cannot query the hotspot unit. Check its installation.')
        return out.strip()

    def status(self):
        service = self.service_state()
        cfg = self.engine.load_config()
        state = self.engine.read_state() if service in ('active', 'failed') else {}
        reason = REASONS.get(state.get('reason'), '')
        if service == 'failed':
            state = {}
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
                           'error': reason or (
                               'Hotspot needs attention. Run sudo hosplot doctor '
                               'and inspect the service journal.'
                               if service == 'failed' or state.get('phase') in ('error', 'degraded') else '')})

    def connection_qr(self):
        # Credentials stay out of status replies, command arguments and disk artifacts.
        try:
            import qrcode
        except ImportError:
            raise ControlError('Install python3-qrcode to display the Wi-Fi QR code.') from None
        with self.lock:
            cfg = self.engine.load_config()
            if not cfg['passphrase']:
                raise ControlError('Set a Wi-Fi password first.')
            def escape(value):
                return "".join("\\" + char if char in "\\;,:\"" else char for char in value)
            payload = f"WIFI:T:WPA;S:{escape(cfg['ssid'])};P:{escape(cfg['passphrase'])};;"
            code = qrcode.QRCode(border=4, error_correction=qrcode.constants.ERROR_CORRECT_M)
            code.add_data(payload)
            code.make(fit=True)
            # The matrix already encodes the password; text helps devices without a camera.
            return json.dumps({'ssid': cfg['ssid'], 'password': cfg['passphrase'],
                               'matrix': code.get_matrix()})

    def set_enabled(self, enabled):
        with self.lock:
            rc, _ = self.command([str(ENGINE), 'start' if enabled else 'stop'], timeout=100)
            if rc:
                reason = REASONS.get(self.engine.read_state().get('reason')) if enabled else None
                raise ControlError(reason or 'Hotspot operation failed. Run sudo hosplot doctor '
                                   'and inspect journalctl -u hosplot.')

    def configure(self, ssid, password):
        with self.lock:
            if self.service_state() not in ('inactive', 'failed'):
                raise ControlError('Turn off the hotspot before changing its settings.')
            cfg = self.engine.load_config()
            values = {'ssid': ssid}
            if password:
                values['passphrase'] = password
            elif not cfg['passphrase']:
                values['passphrase'] = self.engine.generate_passphrase()
            try:
                self.engine.validate({**cfg, **values})
            except self.engine.HotspotError:
                raise ControlError('Use an SSID of 1-32 UTF-8 bytes and a password of '
                                   '8-63 printable ASCII characters without line breaks.') from None
            try:
                self.engine.save_config(values)
            except self.engine.HotspotError as error:
                raise ControlError(error.msg) from None
