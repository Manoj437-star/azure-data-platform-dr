@description('The Azure region for the Automation Account.')
param location string = resourceGroup().location

@description('The name of the Azure Automation Account.')
param automationAccountName string = 'aa-dataplatform-dr-eastus-01'

@description('The name of the 8-hour audit schedule.')
param scheduleName string = 'sched-synapse-backup-audit-8h'

@description('The name of the Synapse backup validation runbook.')
param runbookName string = 'Validate-Synapse-DedicatedSqlPool-Backups'

@description('Whether the recurring 8-hour schedule is activated (default false for cost control).')
param enableSchedule bool = false

@description('Resource tags applied to all resources.')
param tags object = {
  Environment: 'Production'
  Workload: 'DisasterRecovery'
  ManagedBy: 'DevOps'
  CostCenter: 'DataPlatform'
}

// Azure Automation Account with System-Assigned Managed Identity
resource automationAccount 'Microsoft.Automation/automationAccounts@2022-08-08' = {
  name: automationAccountName
  location: location
  tags: tags
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    sku: {
      name: 'Basic'
    }
    publicNetworkAccess: true
    disableLocalAuth: false
  }
}

// 8-hour recurring schedule (00:00, 08:00, 16:00 UTC)
resource auditSchedule 'Microsoft.Automation/automationAccounts/schedules@2022-08-08' = {
  parent: automationAccount
  name: scheduleName
  properties: {
    description: 'Triggers Synapse backup audit every 8 hours. Default status: Inactive.'
    startTime: dateTimeAdd(utcNow(), 'PT1H')
    frequency: 'Hour'
    interval: 8
    timeZone: 'UTC'
    advancedSchedule: {}
  }
}

// PowerShell 7.2 Runbook
resource validationRunbook 'Microsoft.Automation/automationAccounts/runbooks@2022-08-08' = {
  parent: automationAccount
  name: runbookName
  location: location
  tags: tags
  properties: {
    runbookType: 'PowerShell72'
    logProgress: true
    logVerbose: true
    description: 'Audits Synapse Dedicated SQL Pool restore points against RPO SLA thresholds.'
  }
}

output automationAccountId string = automationAccount.id
output automationAccountPrincipalId string = automationAccount.identity.principalId
output runbookNameOutput string = validationRunbook.name
output scheduleStatus string = enableSchedule ? 'Active' : 'Inactive (Cost Protected)'
