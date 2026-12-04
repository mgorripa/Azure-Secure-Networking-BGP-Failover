"""Exercise local BGP policies and record actual observations, never synthetic metrics."""
import argparse
import json
import subprocess
import time
from pathlib import Path

PRIMARY = '172.31.0.2'
BACKUP = '172.31.0.6'
AGG = '10.50.0.0/24'
SPECIFIC = '10.50.0.0/25'
DEST = '10.50.0.10'


def docker(node, *args):
    return subprocess.run(['docker', 'exec', f'clab-azure-ha-{node}', *args],
                          capture_output=True, text=True, check=True, timeout=20).stdout


def vty(node, *commands):
    return docker(node, 'vtysh', *(arg for cmd in commands for arg in ('-c', cmd)))


def best_path(data, prefix):
    """Handle FRR's table JSON and detailed-prefix JSON forms."""
    paths = data.get('routes', {}).get(prefix, data.get('paths', []))
    for path in paths:
        best = path.get('bestpath', path.get('best', False))
        if isinstance(best, dict):
            best = best.get('overall', False)
        if best:
            return path
    return None


def next_hop(path):
    if not path:
        return None
    return next((n['ip'] for n in path.get('nexthops', []) if 'ip' in n), None)


def table():
    return json.loads(vty('edge', 'show bgp ipv4 unicast json'))


def kernel_hop():
    return json.loads(docker('edge', 'ip', '-j', 'route', 'get', DEST))[0].get('gateway')


def ping():
    docker('edge', 'ping', '-I', '10.60.0.1', '-c', '2', '-W', '2', DEST)


def set_primary(up):
    vty('edge', 'configure terminal', 'router bgp 65001',
        ('no ' if up else '') + f'neighbor {PRIMARY} shutdown')


def set_specific(enabled):
    action = 'permit' if enabled else 'deny'
    vty('backup', 'configure terminal',
        'no ip prefix-list TO-EDGE seq 5',
        f'ip prefix-list TO-EDGE seq 5 {action} 10.50.0.0/25')
    vty('backup', 'clear bgp ipv4 unicast 172.31.0.5 soft out')


def wait_state(prefix, expected, timeout, absent=None, both_paths=False):
    start = time.monotonic()
    last = None
    while time.monotonic() - start < timeout:
        data = table()
        path = best_path(data, prefix)
        last = next_hop(path)
        paths = data.get('routes', {}).get(prefix, [])
        peers = {next_hop(p) for p in paths if p.get('valid', True)}
        if (last == expected and (not absent or best_path(data, absent) is None)
                and (not both_paths or {PRIMARY, BACKUP} <= peers)
                and kernel_hop() == expected):
            return {'prefix': prefix, 'next_hop': last,
                    'as_path': path.get('path', path.get('aspath')),
                    'route_observation_seconds': round(time.monotonic() - start, 3)}
        time.sleep(0.5)
    raise TimeoutError(f'{prefix}: wanted {expected}, last BGP next hop {last}')


def run(timeout, output):
    results = []
    def scenario(name, prefix, hop, absent=None, both_paths=False):
        row = wait_state(prefix, hop, timeout, absent, both_paths)
        # Remote return path may converge after the edge's FIB. Retry separately.
        started = time.monotonic()
        while True:
            try:
                ping()
                break
            except subprocess.CalledProcessError:
                if time.monotonic() - started >= timeout:
                    raise
                time.sleep(0.5)
        row.update(scenario=name, ping='passed',
                   reachability_check_seconds=round(time.monotonic() - started, 3))
        results.append(row)
        print(json.dumps(row), flush=True)
    failure = None
    try:
        set_primary(True)
        set_specific(False)
        scenario('baseline_shorter_as_path', AGG, PRIMARY, SPECIFIC, True)
        set_primary(False)
        scenario('primary_peer_shutdown', AGG, BACKUP, SPECIFIC)
        set_primary(True)
        scenario('primary_restored', AGG, PRIMARY, SPECIFIC, True)
        set_specific(True)
        scenario('more_specific_overrides_as_path', SPECIFIC, BACKUP)
        set_specific(False)
        scenario('more_specific_withdrawn', AGG, PRIMARY, SPECIFIC, True)
    except Exception as exc:
        failure = str(exc)
        raise
    finally:
        # Always try both cleanup steps, even if an individual command fails.
        cleanup = []
        for fn, value in ((set_specific, False), (set_primary, True)):
            try:
                fn(value)
            except Exception as exc:
                cleanup.append(str(exc))
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps({'scenarios': results, 'error': failure,
                                      'cleanup_errors': cleanup}, indent=2) + '\n')
        if cleanup and failure is None:
            raise RuntimeError(f'Cleanup failed: {cleanup}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--timeout', type=float, default=60)
    parser.add_argument('--output', type=Path, default=Path('results/failover.json'))
    args = parser.parse_args()
    run(args.timeout, args.output)
