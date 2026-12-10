// =============================================================================
// ADLS Gen2 Geo-Redundant Storage Infrastructure for Disaster Recovery
// =============================================================================

@description('Primary region location')
param primaryLocation string = 'eastus'

@description('Secondary (DR) region location')
param secondaryLocation string = 'westus'

@description('Primary ADLS Gen2 Storage Account Name')
param primaryStorageAccountName string = 'stgdataplatformeastus'

@description('Secondary ADLS Gen2 Storage Account Name')
param secondaryStorageAccountName string = 'stgdataplatformwestus'

@description('SKU name for geo-redundant storage')
@allowed([
  'Standard_RAGRS'
  'Standard_GRS'
  'Standard_LRS'
])
param storageSku string = 'Standard_RAGRS'

// -----------------------------------------------------------------------------
// 1. Primary ADLS Gen2 Storage Account (East US)
// -----------------------------------------------------------------------------
resource primaryStorage 'Microsoft.Storage/storageAccounts@2023-01-01' = {
  name: primaryStorageAccountName
  location: primaryLocation
  sku: {
    name: storageSku
  }
  kind: 'StorageV2'
  properties: {
    isHnsEnabled: true // ADLS Gen2 Hierarchical Namespace
    supportsHttpsTrafficOnly: true
    minimumTlsVersion: 'TLS1_2'
    allowBlobPublicAccess: false
    networkAcls: {
      bypass: 'AzureServices'
      defaultAction: 'Allow'
    }
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-01-01' = {
  parent: primaryStorage
  name: 'default'
  properties: {
    deleteRetentionPolicy: {
      enabled: true
      days: 14
    }
    containerDeleteRetentionPolicy: {
      enabled: true
      days: 14
    }
  }
}

// Data Lake Containers
var containers = [
  'raw-bronze'
  'curated-silver'
  'business-gold'
  'dr-metadata-backups'
]

resource blobContainers 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-01-01' = [for containerName in containers: {
  parent: blobService
  name: containerName
  properties: {
    publicAccess: 'None'
  }
}]

// -----------------------------------------------------------------------------
// 2. Secondary ADLS Gen2 Storage Account (West US - Pilot Light / Failover Target)
// -----------------------------------------------------------------------------
resource secondaryStorage 'Microsoft.Storage/storageAccounts@2023-01-01' = {
  name: secondaryStorageAccountName
  location: secondaryLocation
  sku: {
    name: 'Standard_LRS'
  }
  kind: 'StorageV2'
  properties: {
    isHnsEnabled: true
    supportsHttpsTrafficOnly: true
    minimumTlsVersion: 'TLS1_2'
    allowBlobPublicAccess: false
  }
}

resource secondaryBlobService 'Microsoft.Storage/storageAccounts/blobServices@2023-01-01' = {
  parent: secondaryStorage
  name: 'default'
  properties: {
    deleteRetentionPolicy: {
      enabled: true
      days: 14
    }
  }
}

resource secondaryBlobContainers 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-01-01' = [for containerName in containers: {
  parent: secondaryBlobService
  name: containerName
  properties: {
    publicAccess: 'None'
  }
}]

output primaryStorageAccountId string = primaryStorage.id
output secondaryStorageAccountId string = secondaryStorage.id
output primaryDfsEndpoint string = primaryStorage.properties.primaryEndpoints.dfs
output secondaryDfsEndpoint string = secondaryStorage.properties.primaryEndpoints.dfs
