// OPTIONAL: billable active-active BGP-enabled VPN gateway. No tunnels are created.
param location string
param prefix string
param subnetId string
resource pips 'Microsoft.Network/publicIPAddresses@2024-05-01' = [for i in range(0, 2): {
  name: '${prefix}-vpn-pip-${i}'
  location: location
  sku: { name: 'Standard' }
  properties: { publicIPAllocationMethod: 'Static' }
}]
resource vpn 'Microsoft.Network/virtualNetworkGateways@2024-05-01' = {
  name: '${prefix}-vpn'
  location: location
  properties: {
    gatewayType: 'Vpn'
    vpnType: 'RouteBased'
    activeActive: true
    enableBgp: true
    bgpSettings: { asn: 65515 }
    sku: { name: 'VpnGw2AZ', tier: 'VpnGw2AZ' }
    ipConfigurations: [for i in range(0, 2): {
      name: 'ipconfig${i}'
      properties: {
        privateIPAllocationMethod: 'Dynamic'
        subnet: { id: subnetId }
        publicIPAddress: { id: pips[i].id }
      }
    }]
  }
}
output gatewayId string = vpn.id
