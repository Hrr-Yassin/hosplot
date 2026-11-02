#!/usr/bin/python3
"""Real nftables/tc packet tests, confined to a new user/network namespace."""
import json
import errno
from pathlib import Path
import socket
import struct
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from control import Controller, load_engine
from devices import Devices, DEFAULT


def command(*args):
    return subprocess.check_output(args, text=True)


def checksum(data):
    values = struct.unpack('!10H', data)
    value = sum(values)
    value = (value & 65535) + (value >> 16)
    return (~((value & 65535) + (value >> 16))) & 65535


def main():
    command('ip', 'link', 'add', 'hotspot0', 'type', 'veth', 'peer', 'name', 'peer0')
    command('ip', 'link', 'set', 'hotspot0', 'address', '02:00:00:00:00:01')
    command('ip', 'link', 'set', 'peer0', 'address', '02:11:22:33:44:55')
    command('ip', 'addr', 'add', '10.42.0.1/24', 'dev', 'hotspot0')
    for iface in ('hotspot0', 'peer0', 'lo'):
        command('ip', 'link', 'set', iface, 'up')
    mac = '02:11:22:33:44:55'
    with tempfile.TemporaryDirectory() as directory:
        engine = load_engine(ROOT / 'fedora-mobile-hotspot')
        devices = Devices(Controller(engine), Path(directory) / 'devices.json')
        record = devices.record(mac)
        upload = socket.socket(socket.AF_PACKET, socket.SOCK_RAW)
        upload.bind(('peer0', 0))
        download = socket.socket(socket.AF_PACKET, socket.SOCK_RAW)
        download.bind(('hotspot0', 0))
        receiver = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        receiver.bind(('10.42.0.1', 15000))
        receiver.settimeout(.05)
        peer = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(0x88b5))
        peer.bind(('peer0', 0))
        peer.settimeout(.05)
        src = socket.inet_aton('10.42.0.2')
        dst = socket.inet_aton('10.42.0.1')
        payload = b'x' * 200
        ip = struct.pack('!BBHHHBBH4s4s', 0x45, 0, 228, 0, 0, 64, 17, 0, src, dst)
        ip = ip[:10] + struct.pack('!H', checksum(ip)) + ip[12:]
        udp = struct.pack('!HHHH', 16000, 15000, 208, 0)
        frame_up = bytes.fromhex('0200000000010211223344550800') + ip + udp + payload
        frame_down = bytes.fromhex('02112233445502000000000188b5') + payload

        def received(sock):
            count = 0
            while True:
                try:
                    sock.recv(65535)
                    count += 1
                except socket.timeout:
                    return count

        def send(up=1, down=1):
            for _ in range(up):
                upload.send(frame_up)
            for _ in range(down):
                try:
                    download.send(frame_down)
                except OSError as exc:
                    if exc.errno != errno.ENOBUFS:
                        raise
            time.sleep(.02)
            return received(receiver), received(peer)

        devices.firewall('hotspot0', False)
        devices.bandwidth('hotspot0')
        assert send() == (1, 1), 'Unrestricted packets must pass in both directions'
        assert devices.counters()
        assert record['upload_bytes'] > 0 and record['download_bytes'] > 0
        measured = record['upload_bytes'] + record['download_bytes']
        print('Kernel counters measured upload/download:', measured, 'bytes')

        record['policy'] = dict(DEFAULT, blocked=True)
        devices.firewall('hotspot0', True)
        assert send() == (0, 0), 'Blocked MAC leaked traffic'
        record['policy'] = dict(DEFAULT)
        devices.firewall('hotspot0', True)
        assert send() == (1, 1), 'Unblocked MAC did not recover'

        record['upload_bytes'] = record['download_bytes'] = 0
        record['policy'] = dict(DEFAULT, quota_bytes=600)
        devices.firewall('hotspot0', True)
        assert send() == (1, 1), 'Quota must permit initial traffic'
        assert send(10, 10) == (0, 0), 'Shared quota failed to block both directions'
        devices.counters()
        devices.save()
        restarted = Devices(devices.controller, devices.path)
        assert restarted.exhausted(restarted.records[mac])
        restarted.firewall('hotspot0', True)
        assert send() == (0, 0), 'Restart restored quota allowance'

        record['policy'] = dict(DEFAULT, upload_kbps=64, download_kbps=64)
        devices.firewall('hotspot0', True)
        devices.bandwidth('hotspot0')
        up, down = send(100, 100)
        assert up < 100 and down < 100, 'Bandwidth policers did not drop bursts'
        for hook in ('ingress', 'egress'):
            stats = json.loads(command('tc', '-j', '-s', 'filter', 'show', 'dev', 'hotspot0', hook))
            actions = [a for f in stats for a in f.get('options', {}).get('actions', [])]
            assert any(a.get('stats', {}).get('drops', 0) > 0 for a in actions), stats
        print('64 kbit/s policers passed burst packets:', up, down, '(less than 100 each)')
        record['policy'] = dict(DEFAULT)
        devices.bandwidth('hotspot0')
        assert send(10, 10) == (10, 10), 'Removing bandwidth limits failed'
        print('Kernel MAC blocking/unblocking, shared quota, restart persistence, and both bandwidth directions passed.')


if __name__ == '__main__':
    if '--inner' in sys.argv:
        main()
    else:
        subprocess.run(['unshare', '--user', '--map-root-user', '--net',
                        sys.executable, '-B', str(Path(__file__).resolve()), '--inner'], check=True)
