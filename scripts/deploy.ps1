# Requires Azure CLI, PowerShell 7, and a dedicated sandbox resource group.
param(
  [Parameter(Mandatory=$true)][string]$ResourceGroup,
  [string]$Location = 'westus2',
  [switch]$Apply,
  [switch]$EnableVpnGateway,
  [switch]$EnableFirewall
)
$ErrorActionPreference = 'Stop'
function Invoke-AzCli {
  & az @args
  if ($LASTEXITCODE -ne 0) { throw "Azure CLI exited with $LASTEXITCODE" }
}
if (($EnableVpnGateway -or $EnableFirewall) -and $Apply) {
  throw 'Paid modules must be deployed explicitly with the Azure CLI after reviewing costs and what-if.'
}
$Template = Join-Path $PSScriptRoot '../azure/main.bicep'
$Vpn = $EnableVpnGateway.ToString().ToLowerInvariant()
$Fw = $EnableFirewall.ToString().ToLowerInvariant()
Invoke-AzCli account show --output table
Invoke-AzCli bicep build --file $Template --stdout | Out-Null
# Require an existing sandbox group; what-if does not create infrastructure.
Invoke-AzCli group show --name $ResourceGroup --output none
Invoke-AzCli deployment group what-if --resource-group $ResourceGroup --template-file $Template --parameters "location=$Location" "enableVpnGateway=$Vpn" "enableFirewall=$Fw"
if ($Apply) {
  Invoke-AzCli deployment group create --resource-group $ResourceGroup --template-file $Template --parameters "location=$Location" "enableVpnGateway=$Vpn" "enableFirewall=$Fw"
}
