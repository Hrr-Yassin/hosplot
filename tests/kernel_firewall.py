#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Real packets through the guest isolation rules, in new user and network namespaces.

guest (10.42.0.20) -- hotspot0 [this computer] uplink0 -- 192.168.1.50 (home network)
                                                       \\- 198.51.100.7 (stands for the Internet)
"""
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
from control import load_engine

SERVER = '''
import socket, sys, threading
def serve(port):
    s = socket.create_server(("0.0.0.0", port))
    while True:
        c, peer = s.accept()
        c.sendall(peer[0].encode()); c.close()
for port in map(int, sys.argv[1:]):
    threading.Thread(target=serve, args=(port,)).start()
print("ready", flush=True)
'''
CLIENT = '''
import socket, sys
try:
    print(socket.create_connection((sys.argv[1], int(sys.argv[2])), 1).recv(99).decode())
except OSError:
    print("blocked")
'''


class Host:
    def __init__(self):
        self.process = subprocess.Popen(['unshare', '--net', 'sleep', '60'])
        own = Path('/proc/self/ns/net').readlink()
        while Path(f'/proc/{self.process.pid}/ns/net').readlink() == own:
            time.sleep(.01)
        self.enter = ['nsenter', '--net', '--target', str(self.process.pid)]

    def run(self, *args):
        return subprocess.check_output([*self.enter, *args], text=True).strip()

    def serve(self, *ports):
        return serve(ports, self.enter)

    def connect(self, address, port):
        return self.run(sys.executable, '-c', CLIENT, address, str(port))


def serve(ports, prefix=()):
    process = subprocess.Popen([*prefix, sys.executable, '-c', SERVER, *map(str, ports)], stdout=subprocess.PIPE)
    process.stdout.readline()
    return process


def main():
    ip = lambda *args: subprocess.run(['ip', *args], check=True)
    guest, upstream = Host(), Host()
    processes = [guest.process, upstream.process]
    try:
        for name, host, peer in (('hotspot0', guest, 'wlan0'), ('uplink0', upstream, 'eth0')):
            ip('link', 'add', name, 'type', 'veth', 'peer', 'name', peer, 'netns', str(host.process.pid))
            ip('link', 'set', name, 'up')
            host.run('ip', 'link', 'set', peer, 'up')
        ip('link', 'set', 'lo', 'up')
        ip('addr', 'add', '10.42.0.1/24', 'dev', 'hotspot0')
        ip('addr', 'add', '192.168.1.10/24', 'dev', 'uplink0')
        ip('route', 'add', 'default', 'via', '192.168.1.50')
        guest.run('ip', 'addr', 'add', '10.42.0.20/24', 'dev', 'wlan0')
        guest.run('ip', 'route', 'add', 'default', 'via', '10.42.0.1')
        upstream.run('ip', 'link', 'set', 'lo', 'up')
        upstream.run('ip', 'addr', 'add', '192.168.1.50/24', 'dev', 'eth0')
        upstream.run('ip', 'addr', 'add', '198.51.100.7/32', 'dev', 'lo')
        upstream.run('ip', 'route', 'add', '10.42.0.0/24', 'via', '192.168.1.10')
        Path('/proc/sys/net/ipv4/ip_forward').write_text('1')
        processes += [serve((53, 8080)), upstream.serve(80), guest.serve(9000)]

        engine = load_engine(ROOT / 'backend/hosplot')
        cfg = dict(engine.DEFAULTS, passphrase='test-password')
        # Without rules every path works, so each block below is caused by the rules themselves.
        assert guest.connect('192.168.1.50', 80) == '10.42.0.20'
        assert guest.connect('10.42.0.1', 8080) == '10.42.0.20'
        assert upstream.connect('10.42.0.20', 9000) == '192.168.1.50'

        for _ in range(2):  # applying twice must replace, not accumulate
            engine.nft_apply(cfg, masquerade=True)
        checks = {
            'Internet works, behind NAT': (guest.connect('198.51.100.7', 80), '192.168.1.10'),
            'home network is blocked': (guest.connect('192.168.1.50', 80), 'blocked'),
            'services on this computer are blocked': (guest.connect('10.42.0.1', 8080), 'blocked'),
            'its other addresses are blocked too': (guest.connect('192.168.1.10', 8080), 'blocked'),
            'DNS on the gateway works': (guest.connect('10.42.0.1', 53), '10.42.0.20'),
            'home network cannot reach guests': (upstream.connect('10.42.0.20', 9000), 'blocked'),
            'this computer still accepts its own network': (upstream.connect('192.168.1.10', 8080), '192.168.1.50'),
        }
        guest.run('ip', 'addr', 'add', '172.20.0.9/32', 'dev', 'wlan0')
        spoof = CLIENT.replace('int(sys.argv[2])), 1)', 'int(sys.argv[2])), 1, ("172.20.0.9", 0))')
        checks['spoofed source addresses are blocked'] = (
            guest.run(sys.executable, '-c', spoof, '198.51.100.7', '80'), 'blocked')
        engine.nft_apply(dict(cfg, allow_lan='yes'), masquerade=True)
        checks['allow_lan = yes opens the home network'] = (guest.connect('192.168.1.50', 80), '192.168.1.10')
        checks['... but not this computer'] = (guest.connect('10.42.0.1', 8080), 'blocked')
        for name, (actual, expected) in checks.items():
            print('PASS' if actual == expected else f'FAIL ({actual!r}, expected {expected!r})', name)
        if any(actual != expected for actual, expected in checks.values()):
            sys.exit(1)
    finally:
        for process in reversed(processes):
            process.kill()


if __name__ == '__main__':
    if '--inner' in sys.argv:
        main()
    else:
        sys.exit(subprocess.run(['unshare', '--user', '--map-root-user', '--net', '--pid', '--fork', '--kill-child',
                                 '--mount-proc', sys.executable, '-B', str(Path(__file__).resolve()),
                                 '--inner']).returncode)
