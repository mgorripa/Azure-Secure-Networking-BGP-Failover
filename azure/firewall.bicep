// OPTIONAL: billable Azure Firewall. Default deny, with limited outbound HTTPS.
param location string
param prefix string
param subnetId string
resource pip 'Microsoft.Network/publicIPAddresses@2024-05-01' = {
  name: '${prefix}-fw-pip'
  location: location
  sku: { name: 'Standard' }
  properties: { publicIPAllocationMethod: 'Static' }
}
resource fw 'Microsoft.Network/azureFirewalls@2024-05-01' = {
  name: '${prefix}-fw'
  location: location
  properties: {
    sku: { name: 'AZFW_VNet', tier: 'Standard' }
    threatIntelMode: 'Deny'
    ipConfigurations: [
      {
        name: 'fw-ipconfig'
        properties: {
          subnet: { id: subnetId }
          publicIPAddress: { id: pip.id }
        }
      }
    ]
    // Deliberately no broad network rules; only this sample application allowlist.
    applicationRuleCollections: [
      {
        name: 'AllowApprovedHttps'
        properties: {
          priority: 100
          action: { type: 'Allow' }
          rules: [
            {
              name: 'MicrosoftLearn'
              sourceAddresses: ['10.50.0.0/24']
              protocols: [{ protocolType: 'Https', port: 443 }]
              targetFqdns: ['learn.microsoft.com']
            }
          ]
        }
      }
    ]
  }
}
output privateIp string = fw.properties.ipConfigurations[0].properties.privateIPAddress
