
import subprocess
import json
import re
import time
import sqlite3
from prometheus_client import start_http_server, Gauge

LAB = 'clab-netmon'
NODES = ['r1', 'r2', 'r3', 'r4']
LOOPS = {'r1': '1.1.1.1', 'r2': '2.2.2.2', 'r3': '3.3.3.3', 'r4': '4.4.4.4'}
IFACES = ['eth1', 'eth2', 'eth3']

BGP_UP = Gauge('bgp_peer_up', 'BGP peer established', ['node', 'peer'])
OSPF_FULL = Gauge('ospf_neighbor_full', 'OSPF neighbor full', ['node', 'neighbor'])
LAT = Gauge('loopback_latency_ms', 'Average latency', ['src', 'dst'])
RXERR = Gauge('iface_rx_errors', 'RX errors', ['node', 'iface'])

SCHEMA = '''
CREATE TABLE IF NOT EXISTS ospf (ts INT, node TEXT, neighbor TEXT, state TEXT);
CREATE TABLE IF NOT EXISTS bgp (ts INT, node TEXT, peer TEXT, state TEXT, prefixes INT);
CREATE TABLE IF NOT EXISTS iface (ts INT, node TEXT, name TEXT, rx_err INT, tx_err INT);
CREATE TABLE IF NOT EXISTS latency (ts INT, src TEXT, dst TEXT, avg_ms REAL);
'''


def run(node, cmd):
    r = subprocess.run(['docker', 'exec', f'{LAB}-{node}'] + cmd,
                       capture_output=True, text=True)
    return r.stdout


def vtysh(node, q):
    try:
        return json.loads(run(node, ['vtysh', '-c', q]) or '{}')
    except json.JSONDecodeError:
        return {}


def collect_node(node, ts):
    ospf, bgp, ifs, lat = [], [], [], []
    nb = vtysh(node, 'show ip ospf neighbor json').get('neighbors', {})
    for nbr, lst in nb.items():
        state = lst[0].get('nbrState', 'unknown').split('/')[0]
        ospf.append((ts, node, nbr, state))
    peers = vtysh(node, 'show bgp summary json').get('ipv4Unicast', {}).get('peers', {})
    for peer, d in peers.items():
        bgp.append((ts, node, peer, d.get('state', 'unknown'), d.get('pfxRcd', 0)))
    for i in IFACES:
        base = f'/sys/class/net/{i}/statistics/'
        rx = run(node, ['cat', base + 'rx_errors']).strip()
        if rx.isdigit():
            tx = run(node, ['cat', base + 'tx_errors']).strip() or '0'
            ifs.append((ts, node, i, int(rx), int(tx)))
    for dst, ip in LOOPS.items():
        if dst == node:
            continue
        out = run(node, ['ping', '-c', '2', '-W', '1', ip])
        m = re.search(r'= [\d.]+/([\d.]+)/', out)
        lat.append((ts, node, dst, float(m.group(1)) if m else None))
    return ospf, bgp, ifs, lat


def save(db, ospf, bgp, ifs, lat):
    db.executemany('INSERT INTO ospf VALUES (?,?,?,?)', ospf)
    db.executemany('INSERT INTO bgp VALUES (?,?,?,?,?)', bgp)
    db.executemany('INSERT INTO iface VALUES (?,?,?,?,?)', ifs)
    db.executemany('INSERT INTO latency VALUES (?,?,?,?)', lat)
    db.commit()


def publish(ospf, bgp, ifs, lat):
    for ts, n, peer, st, pfx in bgp:
        BGP_UP.labels(n, peer).set(1 if st == 'Established' else 0)
    for ts, n, nbr, st in ospf:
        OSPF_FULL.labels(n, nbr).set(1 if st == 'Full' else 0)
    for ts, s, d, ms in lat:
        if ms is not None:
            LAT.labels(s, d).set(ms)
    for ts, n, i, rx, tx in ifs:
        RXERR.labels(n, i).set(rx)


if __name__ == '__main__':
    db = sqlite3.connect('data/netmon.db')
    db.executescript(SCHEMA)
    start_http_server(8000)
    print('Collector running. Metrics on :8000')
    while True:
        ts = int(time.time())
        for n in NODES:
            data = collect_node(n, ts)
            save(db, *data)
            publish(*data)
        time.sleep(15)
