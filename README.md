# Azure Secure Networking & BGP Failover Lab

A portfolio lab for secure production access, cloud networking, network automation, and incident diagnosis. The repository intentionally separates **real Azure infrastructure templates** from a **local FRRouting emulation**. No Microsoft internal services, HRE environment, or production network is accessed.

## Architecture

```mermaid
flowchart TB
  E[Enterprise edge AS65001] --> P[Primary transit AS65002]
  E --> B[Backup transit AS65003]
  P --> C[Cloud-side router AS65004]
  B --> C
  C --> S[Workload loopback 10.50.0.10]
```

The separate Azure topology models a hub VNet (10.40.0.0/16), a spoke VNet (10.50.0.0/16), management and private workload subnets, bidirectional peering, an NSG and route table. Optional paid modules add an active-active, BGP-enabled VPN gateway and Azure Firewall. They are not connected to the local lab. No ExpressRoute circuit, IPsec tunnel, workload VM, or production traffic is provisioned.

## Repository map

| Path | Purpose |
|---|---|
| `lab/topology.clab.yml` | Four-node Containerlab topology |
| `lab/configs/` | FRR integrated configuration, route policies and peer addressing |
| `scripts/failover.py` | Automated control-plane and forwarding checks; JSON evidence |
| `azure/main.bicep` | Hub/spoke networks, segmentation, peering and UDR |
| `azure/vpn.bicep` | Optional paid active-active VPN gateway |
| `azure/firewall.bicep` | Optional paid Azure Firewall, limited outbound allowlist |
| `scripts/deploy.ps1` | PowerShell wrapper for Azure Bicep build and what-if |
| `scripts/azure_audit.py` | Read-only validation of deployed Azure resource configuration |
| `tests/` | Offline Python unit tests |
| `docs/incident-runbook.md` | Troubleshooting and evidence collection |
| `.github/workflows/ci.yml` | Unit tests and Bicep build on GitHub Actions |

## 1. Run the offline checks

Python 3.10+ (standard library only):

```bash
python3 -m unittest discover -s tests -v
```

## 2. Run the local network lab

Use an Ubuntu/Linux host or Linux VM with Docker Engine, Containerlab with native `frr` kind (0.80+ recommended), `make`, and Python 3.10+. Docker Desktop on macOS alone is not a supported assumption for Containerlab network namespace operations. Use a Linux VM on Mac, with a compatible image architecture (x86_64 recommended if the FRR image is unavailable for ARM). See official installation guidance. The machine needs permission to create privileged lab containers; use only an isolated development host. Docker access is effectively root-equivalent.

```bash
make deploy
# use sudo if your local Docker access requires it:
make verify
# or sudo python3 scripts/failover.py
cat results/failover.json
make destroy
```

`make verify` changes routing only in the four dedicated lab containers. It restores the primary session and baseline prefix policy in a finally block. If an interruption prevents cleanup, destroy and redeploy the lab. Never point these commands at production routers.

### Addressing

| Link | Left | Right |
|---|---|---|
| edge-primary | 172.31.0.1/30 | 172.31.0.2/30 |
| edge-backup | 172.31.0.5/30 | 172.31.0.6/30 |
| primary-cloud | 172.31.0.9/30 | 172.31.0.10/30 |
| backup-cloud | 172.31.0.13/30 | 172.31.0.14/30 |

The cloud router originates /24 and /25 using discard routes, while 10.50.0.10/32 is a real loopback address. The edge originates 10.60.0.1/32 to enable return traffic. The primary advertises only the /24 toward edge; the backup advertises the /24 with two extra copies of its ASN. In the more-specific experiment, the backup additionally advertises the /25. Discard routes are for this isolated lab only; they do not represent a real workload subnet.

### Expected outcomes (not measured results)

| Experiment | Expected edge forwarding next hop |
|---|---|
| Baseline: both /24 routes present | Primary 172.31.0.2 |
| Primary BGP session administratively shut | Backup 172.31.0.6 |
| Primary session restored | Primary 172.31.0.2 |
| Backup announces /25 | Backup 172.31.0.6 for 10.50.0.10 |
| /25 withdrawn | Primary 172.31.0.2 |

The verifier checks FRR best path, Linux forwarding next hop, and sourced ICMP reachability. It records time from polling start until observing the expected BGP/FIB state, plus a separate reachability check duration. This is **not** an SLA, continuous packet-loss measurement, or proof of subsecond failover. Administrative BGP shutdown is also not a physical link or silent packet-drop failure test.

## 3. Optional: Azure infrastructure deployment

You can study and build the templates without an Azure subscription. Actual Azure validation and deployment require Azure CLI, an authenticated subscription, permissions, and provider availability. The default deployment creates no gateway, firewall, VMs, or public IP addresses. Peering traffic and any other added services may still incur charges. The optional VPN gateway and firewall incur ongoing charges even while idle. Review pricing and delete the dedicated sandbox when finished. Never reuse an existing production resource group.

```bash
az bicep install
az bicep build --file azure/main.bicep --stdout > /tmp/spa-lab.json
az login
az account show --output table
az group create --name rg-spa-lab-demo --location westus2
az deployment group what-if --resource-group rg-spa-lab-demo --template-file azure/main.bicep
# After reviewing what-if and costs, explicitly deploy the default resources:
az deployment group create --resource-group rg-spa-lab-demo --template-file azure/main.bicep
python3 scripts/azure_audit.py --group rg-spa-lab-demo
```

PowerShell alternative (existing group):

```powershell
./scripts/deploy.ps1 -ResourceGroup rg-spa-lab-demo
./scripts/deploy.ps1 -ResourceGroup rg-spa-lab-demo -Apply
```

Paid optional modules: review only with `az deployment group what-if ... --parameters enableVpnGateway=true enableFirewall=true` using the same group and template arguments above. Do not deploy paid resources unless you explicitly accept the costs and verify SKU support in your region. The gateway has no local network gateways or connections, so it cannot establish a real BGP session by itself. The firewall module only steers the workload default route; more-specific Azure routes can bypass it. The workload NSG permits inbound HTTPS from the management subnet and denies other inbound traffic; it is not a complete zero-trust or HRE implementation. No public VM ingress is configured. There is no proxy or ExpressRoute deployment.

When finished, verify the resource group name and delete only this dedicated sandbox:

```bash
az group delete --name rg-spa-lab-demo --yes
```

## 4. Results and interview preparation

The offline unit tests were executed during packaging. Docker/Containerlab and Azure CLI were unavailable in that environment; the local integration lab, Bicep compilation and live Azure deployment have not been verified there. Run them yourself before claiming the corresponding outcomes. CI is included but has not been run on GitHub. Save the actual JSON result and, if you deploy Azure, the what-if and audit output (redact subscription identifiers and private account details). Do not commit secrets or access tokens.

Understand why AS-path length compares routes for the same prefix, while longest-prefix match determines which installed route is used for a destination; why an NSG differs from a centralized firewall; and why route selection and reachability are different signals. In Azure, route source preference and service-specific behavior also matter; this local lab is not a claim of Azure VPN failover equivalence.

## References

- Containerlab native FRR kind: https://containerlab.dev/manual/kinds/frr/
- FRR BGP configuration: https://docs.frrouting.org/en/latest/bgp.html
- Microsoft Bicep virtual networking: https://learn.microsoft.com/azure/azure-resource-manager/bicep/scenarios-virtual-networks
- Azure virtual network route selection: https://learn.microsoft.com/en-us/azure/virtual-network/virtual-networks-udr-overview
- Azure VPN Gateway BGP: https://learn.microsoft.com/en-us/azure/vpn-gateway/configure-bgp
- Azure Route Server AS-path preference: https://learn.microsoft.com/en-us/azure/route-server/hub-routing-preference
- Azure pricing calculator: https://azure.microsoft.com/pricing/calculator/
