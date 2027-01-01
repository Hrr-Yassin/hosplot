# SPDX-License-Identifier: GPL-3.0-or-later
"""MAC scoped accounting and policy enforcement on the dedicated AP interface."""
import copy
from contextlib import contextmanager
import fcntl
import ipaddress
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import time
from errors import ServiceQueryError

MAC = re.compile(r'(?:[0-9a-f]{2}:){5}[0-9a-f]{2}')
TABLE = 'hosplot_devices'
QUERY_FAILURES = 3  # unanswered systemd queries tolerated before failing closed
DEFAULT = dict(blocked=False, upload_kbps=0, download_kbps=0, quota_bytes=0,
               quota_action='block')


def mac_address(value):
    value = str(value).lower()
    if not MAC.fullmatch(value) or int(value[:2], 16) & 1 or value == '00:00:00:00:00:00':
        raise ValueError('Use a unicast MAC address.')
    return value


def associated_macs(output):
    """Do not mistake unauthenticated hostapd station records for associations."""
    stations = set()
    current = None
    for line in output.lower().splitlines():
        if MAC.fullmatch(line):
            current = line
        elif current and line.startswith('flags=') and '[assoc]' in line:
            stations.add(mac_address(current))
    return stations


def policy_value(value):
    if not isinstance(value, dict) or set(value) != set(DEFAULT):
        raise ValueError('Invalid device policy fields.')
    if type(value['blocked']) is not bool or value['quota_action'] not in ('block', 'disconnect'):
        raise ValueError('Invalid device policy.')
    for key, maximum in [('upload_kbps', 10000000), ('download_kbps', 10000000),
                         ('quota_bytes', 10**15)]:
        if type(value[key]) is not int or not 0 <= value[key] <= maximum:
            raise ValueError('Invalid bandwidth or quota value.')
    return dict(value)


class Devices:
    def __init__(self, controller, path=Path('/var/lib/hosplot/devices.json'), clock=time.monotonic):
        self.controller, self.path, self.clock = controller, path, clock
        self.lock = threading.RLock()
        self.cache_lock = threading.Lock()
        self.records = {}
        self.sessions = {}
        self.samples = {}
        self.identity = None
        self.signature = None
        self.error = ''
        self.available = False
        self.transaction_depth = 0
        self.disk_identity = None
        self.saved_content = None
        self.last_save = self.clock()
        self.acl = {}
        self.acl_refresh = 0
        self.load_error = False
        self.query_failures = 0
        try:
            self.load()
        except (ValueError, KeyError, TypeError, OSError):
            self.load_error = True
            self.error = 'Saved device data is invalid. Restore devices.json from a trusted backup; it has not been overwritten.'

        self._publish_snapshot()

    def load(self):
        if not self.path.exists():
            return
        stat = self.path.stat()
        identity = (stat.st_ino, stat.st_mtime_ns, stat.st_size)
        if identity == self.disk_identity:
            return
        content = self.path.read_text()
        data = json.loads(content)
        if not isinstance(data, dict) or len(data) > 512:
            raise ValueError('Invalid device history.')
        for mac, record in data.items():
            if mac_address(mac) != mac:
                raise ValueError('Invalid saved MAC address.')
            policy_value(record['policy'])
            if any(type(record[k]) is not int or record[k] < 0 for k in ('upload_bytes', 'download_bytes')):
                raise ValueError('Invalid saved accounting data.')
            if set(record) != {'policy', 'upload_bytes', 'download_bytes', 'name', 'ipv4', 'last_seen'}:
                raise ValueError('Invalid saved device fields.')
            if any(record[k] is not None and not isinstance(record[k], str) for k in ('name', 'ipv4')):
                raise ValueError('Invalid saved device metadata.')
            if record['last_seen'] is not None and type(record['last_seen']) is not int:
                raise ValueError('Invalid saved timestamp.')
        self.records = data
        self.disk_identity = identity
        self.saved_content = json.dumps(data, sort_keys=True)
        self.load_error = False

    @contextmanager
    def transaction(self):
        # Also serializes the engine's pre-association policy helper with this daemon.
        if self.transaction_depth:
            yield
            return
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (self.path.parent / 'devices.lock').open('a') as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            try:
                self.load()
                if self.load_error:
                    raise ValueError('Saved device data is invalid.')
            except (ValueError, KeyError, TypeError, OSError):
                self.load_error = True
                self.available = False
                self.error = 'Saved device data is invalid. Restore devices.json from a trusted backup; it has not been overwritten.'
                self._publish_snapshot()
                self.controller.command(['systemctl', 'stop', self.controller.engine.UNIT], timeout=90)
                raise ValueError('Saved device data is invalid.') from None
            self.transaction_depth += 1
            try:
                yield
            finally:
                self.transaction_depth -= 1

    def prepare(self):
        with self.lock, self.transaction():
            cfg = self.controller.engine.load_config()
            self.counters()
            self.firewall(cfg['ap_iface'], self.controller.command(
                ['nft', 'list', 'table', 'netdev', TABLE])[0] == 0)
            self.bandwidth(cfg['ap_iface'])
            denied = [mac for mac, record in self.records.items()
                      if record['policy']['blocked'] or
                      (self.exhausted(record) and record['policy']['quota_action'] == 'block')]
            path = self.controller.engine.RUN / 'device-deny'
            path.write_text(''.join(mac + '\n' for mac in denied))
            path.chmod(0o600)
            self.save()

    def save(self):
        if self.load_error:
            raise ValueError('Saved device data is invalid.')
        content = json.dumps(self.records, sort_keys=True)
        if content == self.saved_content:
            return
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix='.devices-', dir=self.path.parent)
        try:
            with os.fdopen(fd, 'w') as stream:
                os.fchmod(stream.fileno(), 0o600)
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
            stat = self.path.stat()
            self.disk_identity = (stat.st_ino, stat.st_mtime_ns, stat.st_size)
            self.saved_content = content
            self.last_save = self.clock()
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def record(self, mac):
        if mac not in self.records:
            if len(self.records) >= 512:
                raise ValueError('Device history is full (512 MAC addresses). Ask an administrator to archive it.')
            self.records[mac] = dict(policy=dict(DEFAULT), upload_bytes=0, download_bytes=0,
                                     name=None, ipv4=None, last_seen=None)
        return self.records[mac]

    def run(self, args):
        rc, out = self.controller.command(args)
        if rc:
            raise RuntimeError('Device networking command failed.')
        return out

    def hostapd(self, cfg, *args):
        ctrl = str(self.controller.engine.RUN / 'hostapd')
        # hostapd cannot reply to sockets in the controller's PrivateTmp.
        return self.run(['hostapd_cli', '-p', ctrl, '-s', ctrl,
                         '-i', cfg['ap_iface'], *args])

    def nft(self, script):
        # Fixed grammar assembled only from validated interface names, MACs and integers.
        import subprocess
        result = subprocess.run(['nft', '-f', '-'], input=script, text=True,
                                capture_output=True, timeout=10)
        if result.returncode:
            raise RuntimeError('Device firewall transaction failed.')

    def counters(self):
        rc, out = self.controller.command(['nft', '-j', 'list', 'table', 'netdev', TABLE])
        if rc:
            return False
        for obj in json.loads(out)['nftables']:
            counter = obj.get('counter', {})
            name = counter.get('name', '')
            if re.fullmatch(r'[ud]_[0-9a-f]{12}', name):
                mac = ':'.join(name[2:][i:i+2] for i in range(0, 12, 2))
                if mac in self.records:
                    key = 'upload_bytes' if name[0] == 'u' else 'download_bytes'
                    self.records[mac][key] = max(self.records[mac][key], int(counter['bytes']))
        return True

    def exhausted(self, record):
        quota = record['policy']['quota_bytes']
        return bool(quota and record['upload_bytes'] + record['download_bytes'] >= quota)

    def firewall(self, iface, exists):
        lines = [f'delete table netdev {TABLE}'] if exists else []
        lines += [f'add table netdev {TABLE}']
        for direction, hook in [('u', 'ingress'), ('d', 'egress')]:
            lines.append(f'add chain netdev {TABLE} {direction} {{ type filter hook {hook} device "{iface}" priority -500; policy accept; }}')
        for mac, record in sorted(self.records.items()):
            suffix = mac.replace(':', '')
            policy = record['policy']
            used = min(policy['quota_bytes'], record['upload_bytes'] + record['download_bytes'])
            if policy['quota_bytes']:
                lines.append(f'add quota netdev {TABLE} q_{suffix} {{ over {policy["quota_bytes"]} bytes used {used} bytes; }}')
            for direction, field, key in [('u', 'saddr', 'upload_bytes'), ('d', 'daddr', 'download_bytes')]:
                prefix = f'add rule netdev {TABLE} {direction} ether {field} {mac}'
                if policy['blocked']:
                    lines.append(prefix + ' drop')
                lines.append(f'add counter netdev {TABLE} {direction}_{suffix} {{ packets 0 bytes {record[key]}; }}')
                lines.append(prefix + f' counter name {direction}_{suffix}')
                if policy['quota_bytes']:
                    lines.append(prefix + f' quota name q_{suffix} drop')
        self.nft('\n'.join(lines) + '\n')

    def bandwidth(self, iface):
        rc, out = self.controller.command(['tc', 'qdisc', 'show', 'dev', iface])
        if rc:
            raise RuntimeError('Cannot inspect AP queue discipline.')
        if 'clsact' not in out:
            self.run(['tc', 'qdisc', 'add', 'dev', iface, 'clsact'])
        # This interface belongs to the hotspot. Reserve priorities 49000..49511 only.
        for index, (mac, record) in enumerate(sorted(self.records.items())):
            for hook, field, key in [('ingress', 'src_mac', 'upload_kbps'), ('egress', 'dst_mac', 'download_kbps')]:
                base = ['tc', 'filter', 'replace', 'dev', iface, hook, 'protocol', 'all',
                        'pref', str(49000 + index), 'handle', '1', 'flower', 'skip_hw', field, mac]
                rate = record['policy'][key]
                action = ['police', 'rate', f'{rate}kbit', 'burst', str(max(1600, rate * 125 // 10)),
                          'conform-exceed', 'drop/ok'] if rate else ['gact', 'pass']
                self.run(base + ['action'] + action)

    def tick(self):
        with self.lock, self.transaction():
            try:
                self._tick()
                self.error = ''
                self.query_failures = 0
            except Exception as exc:
                self.available = False
                self.error = 'Device monitoring or enforcement failed. Check the controller journal and networking dependencies.'
                # Policies already in the kernel stay enforced while systemd is merely slow to answer.
                unanswered = isinstance(exc, ServiceQueryError)
                self.query_failures = self.query_failures + 1 if unanswered else 0
                if unanswered and self.query_failures < QUERY_FAILURES:
                    raise
                # A failed enforcement pass must not leave a supposedly protected AP running.
                if any(r['policy'] != DEFAULT for r in self.records.values()):
                    self.controller.command(['systemctl', 'stop', self.controller.engine.UNIT], timeout=90)
                raise
            finally:
                self._publish_snapshot()

    def _tick(self):
        service = self.controller.service_state()
        if service != 'active':
            self.sessions.clear()
            self.samples.clear()
            self.available = False
            self.identity = None
            self.acl.clear()
            self.save()
            return
        runtime = self.controller.engine.read_state()
        if runtime.get('phase') != 'running':
            self.sessions.clear()
            self.available = False
            return
        cfg = self.controller.engine.load_config()
        iface = cfg['ap_iface']
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,15}', iface):
            raise ValueError('Invalid AP interface.')
        identity = (iface, Path('/sys/class/net', iface, 'ifindex').read_text().strip())
        output = self.hostapd(cfg, 'all_sta')
        if 'FAIL' in output or 'UNKNOWN COMMAND' in output:
            raise RuntimeError('Association query failed.')
        stations = associated_macs(output)
        now = self.clock()
        self.sessions = {mac: self.sessions.get(mac, now) for mac in stations}
        for mac in stations:
            record = self.record(mac)
            record['last_seen'] = int(time.time())
            record['name'] = record['ipv4'] = None
        leasefile = self.controller.engine.RUN / 'dnsmasq.leases'
        if leasefile.exists():
            for line in leasefile.read_text().splitlines():
                parts = line.split()
                if len(parts) < 4 or parts[1].lower() not in stations:
                    continue
                try:
                    if int(parts[0]) and int(parts[0]) < time.time():
                        continue
                    address = str(ipaddress.IPv4Address(parts[2]))
                    if ipaddress.IPv4Address(address) not in ipaddress.ip_network(runtime.get('subnet', cfg['subnet'])):
                        continue
                except ValueError:
                    continue
                record = self.records[parts[1].lower()]
                record['ipv4'] = address
                record['name'] = ''.join(c for c in parts[3][:128] if c.isprintable()) if parts[3] != '*' else None
        exists = self.counters()
        signature = json.dumps({m: r['policy'] for m, r in self.records.items()}, sort_keys=True)
        if not exists or identity != self.identity or signature != self.signature:
            self.firewall(iface, exists)
            self.bandwidth(iface)
            self.identity, self.signature = identity, signature
            self.samples.clear()
        for mac, record in self.records.items():
            exhausted = self.exhausted(record)
            denied = record['policy']['blocked'] or (exhausted and record['policy']['quota_action'] == 'block')
            # Periodic reconciliation also covers hostapd restarts on the same VIF.
            if self.acl.get(mac) != denied or now >= self.acl_refresh:
                result = self.hostapd(cfg, 'deny_acl', 'ADD_MAC' if denied else 'DEL_MAC', mac)
                if 'FAIL' in result or 'UNKNOWN COMMAND' in result:
                    raise RuntimeError('Hostapd ACL update failed.')
                self.acl[mac] = denied
            if (denied or exhausted) and mac in stations:
                result = self.hostapd(cfg, 'deauthenticate', mac)
                if 'FAIL' in result:
                    raise RuntimeError('Device disconnect failed.')
            up, down = record['upload_bytes'], record['download_bytes']
            previous = self.samples.get(mac)
            rates = [None, None]
            if previous and now > previous[0] and mac in stations:
                rates = [max(0, up - previous[1]) / (now - previous[0]),
                         max(0, down - previous[2]) / (now - previous[0])]
            self.samples[mac] = (now, up, down, *rates)
        self.available = True
        if now >= self.acl_refresh:
            self.acl_refresh = now + 30
        if self.saved_content is None or now - self.last_save >= 30:
            self.save()

    def _publish_snapshot(self):
        # Caller holds the monitor lock; readers only take the independent cache lock.
        now = self.clock()
        rows = []
        for mac, record in sorted(self.records.items()):
            connected = mac in self.sessions and self.available
            sample = self.samples.get(mac)
            rows.append(dict(mac=mac, **copy.deepcopy(record),
                connected=connected if self.available else None,
                duration_seconds=int(now - self.sessions[mac]) if connected else None,
                upload_bps=sample[3] if connected and sample else None,
                download_bps=sample[4] if connected and sample else None,
                quota_reached=self.exhausted(record),
                randomized=bool(int(mac[:2], 16) & 2)))
        # Serialized JSON is immutable, and encoding never holds the reader lock.
        snapshot = json.dumps(dict(devices=rows, available=self.available, error=self.error))
        with self.cache_lock:
            self.cache = snapshot

    def snapshot(self):
        with self.cache_lock:
            cached = self.cache
        # Decode outside the short lock; callers receive their own mutable copy.
        return json.loads(cached)

    def set_policy(self, mac, policy):
        mac, policy = mac_address(mac), policy_value(policy)
        with self.lock, self.transaction():
            self.record(mac)['policy'] = policy
            self.save()
            self.signature = None
            self.tick()

    def reset_usage(self, mac):
        mac = mac_address(mac)
        with self.lock, self.transaction():
            self.counters()
            record = self.record(mac)
            # Rebuild first; otherwise the old kernel counter would restore the reset usage.
            old = (record['upload_bytes'], record['download_bytes'])
            record['upload_bytes'] = record['download_bytes'] = 0
            try:
                if self.controller.service_state() == 'active' and self.controller.engine.read_state().get('phase') == 'running':
                    cfg = self.controller.engine.load_config()
                    exists = self.controller.command(['nft', 'list', 'table', 'netdev', TABLE])[0] == 0
                    self.firewall(cfg['ap_iface'], exists)
                else:
                    rc, _ = self.controller.command(['nft', 'list', 'table', 'netdev', TABLE])
                    if not rc:
                        self.run(['nft', 'delete', 'table', 'netdev', TABLE])
            except Exception:
                record['upload_bytes'], record['download_bytes'] = old
                raise
            self.samples.clear()
            self.save()
            self.tick()

    def disconnect(self, mac):
        mac = mac_address(mac)
        with self.lock, self.transaction():
            if self.controller.service_state() != 'active':
                raise ValueError('The hotspot is not active.')
            result = self.hostapd(self.controller.engine.load_config(), 'deauthenticate', mac)
            if 'FAIL' in result or 'UNKNOWN COMMAND' in result:
                raise RuntimeError('The device could not be disconnected.')
            self.sessions.pop(mac, None)
            self._publish_snapshot()
