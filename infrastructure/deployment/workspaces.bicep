// =============================================================================
// Primary & Secondary Workspaces Deployment (Synapse & Databricks)
// =============================================================================

@description('Primary region')
param primaryLocation string = 'eastus'

@description('Secondary region')
param secondaryLocation string = 'westus'

@description('Primary Synapse Workspace Name')
param primarySynapseName string = 'syn-prod-eastus-01'

@description('Secondary Synapse Workspace Name')
param secondarySynapseName string = 'syn-dr-westus-01'

@description('Primary Databricks Workspace Name')
param primaryDatabricksName string = 'adb-prod-eastus-01'

@description('Secondary Databricks Workspace Name')
param secondaryDatabricksName string = 'adb-dr-westus-01'

@description('Default ADLS Gen2 filesystem ID for Synapse')
param defaultDataLakeStorageAccountUrl string = 'https://stgdataplatformeastus.dfs.core.windows.net'

@description('SQL Administrator Login for Synapse Workspaces')
param sqlAdministratorLogin string = 'sqladminuser'

@description('SQL Administrator Login Password for Synapse Workspaces')
@secure()
param sqlAdministratorLoginPassword string = 'P@ssw0rd12345!'

@description('Whether to provision Dedicated SQL Pool (DW1000c). Set to false for base workspace deployment to prevent compute charges.')
param deployDedicatedSqlPool bool = false

// -----------------------------------------------------------------------------
// 1. Primary Synapse Workspace (East US)
// -----------------------------------------------------------------------------
resource primarySynapse 'Microsoft.Synapse/workspaces@2021-06-01' = {
  name: primarySynapseName
  location: primaryLocation
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    defaultDataLakeStorage: {
      accountUrl: defaultDataLakeStorageAccountUrl
      filesystem: 'curated-silver'
    }
    sqlAdministratorLogin: sqlAdministratorLogin
    sqlAdministratorLoginPassword: sqlAdministratorLoginPassword
  }
}

// Dedicated SQL Pool (Active Primary - Gated behind deployDedicatedSqlPool parameter)
resource primarySqlPool 'Microsoft.Synapse/workspaces/sqlPools@2021-06-01' = if (deployDedicatedSqlPool) {
  parent: primarySynapse
  name: 'sqldw_prod'
  location: primaryLocation
  sku: {
    name: 'DW1000c'
  }
  properties: {
    collation: 'SQL_Latin1_General_CP1_CI_AS'
    createMode: 'Default'
  }
}

// Spark Pool (Primary)
resource primarySparkPool 'Microsoft.Synapse/workspaces/bigDataPools@2021-06-01' = {
  parent: primarySynapse
  name: 'spark_analytics'
  location: primaryLocation
  properties: {
    nodeSize: 'Medium'
    nodeSizeFamily: 'MemoryOptimized'
    autoScale: {
      enabled: true
      minNodeCount: 3
      maxNodeCount: 10
    }
    autoPause: {
      enabled: true
      delayInMinutes: 15
    }
    sparkVersion: '3.4'
  }
}

// -----------------------------------------------------------------------------
// 2. Secondary Standby Synapse Workspace (West US - DR Standby)
// -----------------------------------------------------------------------------
resource secondarySynapse 'Microsoft.Synapse/workspaces@2021-06-01' = {
  name: secondarySynapseName
  location: secondaryLocation
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    defaultDataLakeStorage: {
      accountUrl: 'https://stgdataplatformwestus.dfs.core.windows.net'
      filesystem: 'curated-silver'
    }
    sqlAdministratorLogin: sqlAdministratorLogin
    sqlAdministratorLoginPassword: sqlAdministratorLoginPassword
  }
}

// Warm Spark Pool (Pre-provisioned, auto-paused)
resource secondarySparkPool 'Microsoft.Synapse/workspaces/bigDataPools@2021-06-01' = {
  parent: secondarySynapse
  name: 'spark_analytics'
  location: secondaryLocation
  properties: {
    nodeSize: 'Medium'
    nodeSizeFamily: 'MemoryOptimized'
    autoScale: {
      enabled: true
      minNodeCount: 3
      maxNodeCount: 10
    }
    autoPause: {
      enabled: true
      delayInMinutes: 15
    }
    sparkVersion: '3.4'
  }
}

// -----------------------------------------------------------------------------
// 3. Azure Databricks Workspaces (Primary & Secondary)
// -----------------------------------------------------------------------------
resource primaryDatabricks 'Microsoft.Databricks/workspaces@2023-02-01' = {
  name: primaryDatabricksName
  location: primaryLocation
  sku: {
    name: 'premium'
  }
  properties: {
    managedResourceGroupId: subscriptionResourceId('Microsoft.Resources/resourceGroups', 'rg-adb-managed-eastus')
  }
}

resource secondaryDatabricks 'Microsoft.Databricks/workspaces@2023-02-01' = {
  name: secondaryDatabricksName
  location: secondaryLocation
  sku: {
    name: 'premium'
  }
  properties: {
    managedResourceGroupId: subscriptionResourceId('Microsoft.Resources/resourceGroups', 'rg-adb-managed-westus')
  }
}

output primarySynapseId string = primarySynapse.id
output secondarySynapseId string = secondarySynapse.id
output primaryDatabricksId string = primaryDatabricks.id
output secondaryDatabricksId string = secondaryDatabricks.id
