// Resource-group scoped. No compute, public IP, or paid gateway by default.
param location string = resourceGroup().location
@minLength(2)
@maxLength(12)
param prefix string = 'spa-lab'
param enableVpnGateway bool = false
param enableFirewall bool = false

var hubCidr = '10.40.0.0/16'
var spokeCidr = '10.50.0.0/16'
var managementCidr = '10.40.1.0/24'
var workloadCidr = '10.50.0.0/24'
var tags = { project: 'secure-networking-lab', environment: 'sandbox' }

resource nsg 'Microsoft.Network/networkSecurityGroups@2024-05-01' = {
  name: '${prefix}-workload-nsg'
  location: location
  tags: tags
  properties: {
    securityRules: [
      {
        name: 'AllowManagementHttps'
        properties: {
          priority: 100
          direction: 'Inbound'
          access: 'Allow'
          protocol: 'Tcp'
          sourceAddressPrefix: managementCidr
          sourcePortRange: '*'
          destinationAddressPrefix: workloadCidr
          destinationPortRange: '443'
        }
      }
      {
        name: 'DenyOtherInbound'
        properties: {
          priority: 200
          direction: 'Inbound'
          access: 'Deny'
          protocol: '*'
          sourceAddressPrefix: '*'
          sourcePortRange: '*'
          destinationAddressPrefix: '*'
          destinationPortRange: '*'
        }
      }
    ]
  }
}

resource hub 'Microsoft.Network/virtualNetworks@2024-05-01' = {
  name: '${prefix}-hub'
  location: location
  tags: tags
  properties: {
    addressSpace: { addressPrefixes: [hubCidr] }
    subnets: [
      { name: 'management', properties: { addressPrefix: managementCidr } }
      { name: 'GatewaySubnet', properties: { addressPrefix: '10.40.254.0/27' } }
      { name: 'AzureFirewallSubnet', properties: { addressPrefix: '10.40.253.0/26' } }
    ]
  }
}

module gateway 'vpn.bicep' = if (enableVpnGateway) {
  name: '${prefix}-vpn-deployment'
  params: {
    location: location
    prefix: prefix
    subnetId: '${hub.id}/subnets/GatewaySubnet'
  }
}

module firewall 'firewall.bicep' = if (enableFirewall) {
  name: '${prefix}-firewall-deployment'
  params: {
    location: location
    prefix: prefix
    subnetId: '${hub.id}/subnets/AzureFirewallSubnet'
  }
}

resource routeTable 'Microsoft.Network/routeTables@2024-05-01' = {
  name: '${prefix}-workload-rt'
  location: location
  tags: tags
  properties: {
    disableBgpRoutePropagation: false
    // The firewall's private IP is only dereferenced when the module is deployed.
    routes: enableFirewall ? [
      {
        name: 'DefaultViaFirewall'
        properties: {
          addressPrefix: '0.0.0.0/0'
          nextHopType: 'VirtualAppliance'
          nextHopIpAddress: firewall!.outputs.privateIp
        }
      }
    ] : []
  }
}

resource spoke 'Microsoft.Network/virtualNetworks@2024-05-01' = {
  name: '${prefix}-spoke'
  location: location
  tags: tags
  properties: {
    addressSpace: { addressPrefixes: [spokeCidr] }
    subnets: [
      {
        name: 'workload'
        properties: {
          addressPrefix: workloadCidr
          networkSecurityGroup: { id: nsg.id }
          routeTable: { id: routeTable.id }
          defaultOutboundAccess: false
        }
      }
    ]
  }
}

resource hubToSpoke 'Microsoft.Network/virtualNetworks/virtualNetworkPeerings@2024-05-01' = {
  parent: hub
  name: 'hub-to-spoke'
  properties: {
    remoteVirtualNetwork: { id: spoke.id }
    allowVirtualNetworkAccess: true
    allowForwardedTraffic: true
    allowGatewayTransit: enableVpnGateway
    useRemoteGateways: false
  }
  dependsOn: [gateway]
}
resource spokeToHub 'Microsoft.Network/virtualNetworks/virtualNetworkPeerings@2024-05-01' = {
  parent: spoke
  name: 'spoke-to-hub'
  properties: {
    remoteVirtualNetwork: { id: hub.id }
    allowVirtualNetworkAccess: true
    allowForwardedTraffic: true
    allowGatewayTransit: false
    useRemoteGateways: enableVpnGateway
  }
  dependsOn: [hubToSpoke]
}
output hubId string = hub.id
output spokeId string = spoke.id
output workloadSubnetId string = '${spoke.id}/subnets/workload'
output nsgName string = nsg.name
output routeTableName string = routeTable.name
