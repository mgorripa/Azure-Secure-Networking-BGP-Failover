"""Read-only post-deployment configuration audit (not packet-level verification)."""
import argparse
import json
import subprocess


def az(*args):
    result = subprocess.run(['az', *args, '-o', 'json'], check=True,
                            capture_output=True, text=True, timeout=120)
    return json.loads(result.stdout)


def audit(group, prefix):
    nsg = az('network', 'nsg', 'show', '-g', group, '-n', f'{prefix}-workload-nsg')
    subnet = az('network', 'vnet', 'subnet', 'show', '-g', group,
                '--vnet-name', f'{prefix}-spoke', '-n', 'workload')
    rt = az('network', 'route-table', 'show', '-g', group, '-n', f'{prefix}-workload-rt')
    peering = az('network', 'vnet', 'peering', 'show', '-g', group,
                 '--vnet-name', f'{prefix}-spoke', '-n', 'spoke-to-hub')
    rules = {r['name']: r for r in nsg['securityRules']}
    allow = rules.get('AllowManagementHttps', {})
    deny = rules.get('DenyOtherInbound', {})
    checks = {
        'nsg_associated': subnet.get('networkSecurityGroup', {}).get('id', '').lower() == nsg['id'].lower(),
        'route_table_associated': subnet.get('routeTable', {}).get('id', '').lower() == rt['id'].lower(),
        'management_https_only_rule': all(allow.get(k) == v for k, v in {
            'sourceAddressPrefix': '10.40.1.0/24', 'destinationAddressPrefix': '10.50.0.0/24',
            'destinationPortRange': '443', 'protocol': 'Tcp', 'access': 'Allow', 'direction': 'Inbound', 'priority': 100}.items()),
        'explicit_inbound_deny': all(deny.get(k) == v for k, v in {
            'sourceAddressPrefix': '*', 'destinationAddressPrefix': '*', 'destinationPortRange': '*',
            'protocol': '*', 'access': 'Deny', 'direction': 'Inbound', 'priority': 200}.items()),
        'no_unexpected_higher_priority_inbound_rules': all(r['name'] in {'AllowManagementHttps', 'DenyOtherInbound'} or r.get('direction') != 'Inbound' or r.get('priority', 9999) > 200 for r in rules.values()),
        'bgp_propagation_enabled': rt.get('disableBgpRoutePropagation') is False,
        'private_subnet': subnet.get('defaultOutboundAccess') is False,
        'peering_connected': peering.get('peeringState') == 'Connected',
    }
    print(json.dumps(checks, indent=2))
    return all(checks.values())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--group', required=True)
    parser.add_argument('--prefix', default='spa-lab')
    args = parser.parse_args()
    raise SystemExit(0 if audit(args.group, args.prefix) else 1)
