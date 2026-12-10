// =============================================================================
// Azure Key Vault Infrastructure-as-Code for Disaster Recovery (RBAC Enabled)
// =============================================================================

@description('Azure region for the Key Vault deployment.')
param location string = resourceGroup().location

@description('The name of the Key Vault (must be globally unique, 3-24 alphanumerics and hyphens).')
param vaultName string = 'kv-prod-eastus-01'

@description('SKU tier for Key Vault.')
@allowed([
  'standard'
  'premium'
])
param skuName string = 'standard'

@description('Enable Azure Role-Based Access Control (RBAC) authorization.')
param enableRbacAuthorization bool = true

@description('Retention period in days for soft-deleted vaults and vault objects.')
@minValue(7)
@maxValue(90)
param softDeleteRetentionInDays int = 90

@description('Enable purge protection to enforce mandatory retention (recommended for production DR).')
param enablePurgeProtection bool = true

@description('Resource tags applied to Key Vault.')
param tags object = {
  Environment: 'Production'
  Workload: 'DisasterRecovery'
  ManagedBy: 'DevOps'
  CostCenter: 'DataPlatform'
}

resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: vaultName
  location: location
  tags: tags
  properties: {
    sku: {
      family: 'A'
      name: skuName
    }
    tenantId: subscription().tenantId
    enableRbacAuthorization: enableRbacAuthorization
    enableSoftDelete: true
    softDeleteRetentionInDays: softDeleteRetentionInDays
    enablePurgeProtection: enablePurgeProtection ? true : null
    publicNetworkAccess: 'Enabled'
    networkAcls: {
      bypass: 'AzureServices'
      defaultAction: 'Allow'
      ipRules: []
      virtualNetworkRules: []
    }
  }
}

output keyVaultId string = keyVault.id
output keyVaultUri string = keyVault.properties.vaultUri
output keyVaultName string = keyVault.name
