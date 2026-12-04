# Network incident runbook (lab)

## Scope and triage

Symptoms: workload 10.50.0.10 unreachable or unexpected primary/backup path. Record observed impact, UTC timestamp, configuration change, and whether one or both links are affected. This runbook applies only to the isolated lab.

## Gather evidence

```bash
docker exec clab-azure-ha-edge vtysh -c 'show bgp summary'
docker exec clab-azure-ha-edge vtysh -c 'show bgp ipv4 unicast 10.50.0.0/24 json'
docker exec clab-azure-ha-edge vtysh -c 'show bgp ipv4 unicast 10.50.0.0/25 json'
docker exec clab-azure-ha-edge ip route get 10.50.0.10
docker exec clab-azure-ha-edge ping -I 10.60.0.1 -c 3 10.50.0.10
docker exec clab-azure-ha-cloud ip route get 10.60.0.1
docker exec clab-azure-ha-backup vtysh -c 'show running-config'
```

| Finding | Likely cause | Next step |
|---|---|---|
| BGP neighbor Idle | Admin shutdown, interface or peer mismatch | Check interface addresses, peer ASN and shutdown state |
| Both /24 routes visible, backup selected | Unexpected AS path or policy | Compare path attributes and export route map |
| /24 primary but kernel uses backup | More-specific /25 present | Inspect route prefix and longest-prefix match |
| BGP/FIB correct, ping fails | Return path or ICMP filtering | Check cloud's reverse route and interface state |
| Azure peering connected but no access | NSG, route table or firewall policy | Run audit; inspect effective rules/routes on a real NIC if present |

## Restore and verify

Run the verifier to exercise and restore lab policy, or destroy and redeploy the isolated topology. Confirm both /24 paths, primary forwarding, /25 absent, and reachability. For Azure, inspect what-if and reconcile the Bicep configuration; do not blindly overwrite a live environment. Network Watcher next-hop, connection troubleshoot, and IP flow verify are useful with suitable deployed NICs/VMs; this template has no VMs, so those packet-level checks are not implemented here.

## RCA template

- Impact, duration, scope, detection method.
- Evidence: peer state, advertised prefixes, best path, kernel route and ping.
- Root cause versus contributing factors.
- Mitigation, validation, rollback status.
- Prevention: route-policy tests, configuration review, change approvals, monitoring.
