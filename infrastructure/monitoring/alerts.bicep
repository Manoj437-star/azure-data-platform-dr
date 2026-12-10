// =============================================================================
// Azure Monitor Alert Rules & Action Groups for Data Platform DR
// =============================================================================

@description('Location for all monitoring resources.')
param location string = 'eastus'

@description('Action Group Name for DR Operations')
param actionGroupName string = 'ag-dataplatform-dr-ops'

@description('Short name for Action Group (max 12 characters for SMS/Voice)')
param actionGroupShortName string = 'DROpsAlerts'

@description('Email address for DataOps on-call notification')
param alertEmailAddress string = 'dataops-oncall@enterprise.com'

@description('Microsoft Teams Incoming Webhook URL')
param teamsWebhookUrl string = 'https://outlook.office.com/webhook/placeholder-teams-webhook-url'

@description('PagerDuty Incident Webhook URL for on-call paging')
param pagerdutyWebhookUrl string = 'https://events.pagerduty.com/integration/placeholder-integration-key/enqueue'

@description('Synapse Workspace Name')
param synapseWorkspaceName string = 'syn-prod-eastus-01'

@description('Synapse Dedicated SQL Pool Name')
param sqlPoolName string = 'sqldw_prod'

@description('ADLS Gen2 Primary Storage Account Name')
param storageAccountName string = 'stgdataplatformeastus'

@description('Log Analytics Workspace Resource ID for diagnostic logs')
param logAnalyticsWorkspaceId string

// -----------------------------------------------------------------------------
// 1. Action Group: Operations & Teams Webhook
// -----------------------------------------------------------------------------
resource actionGroup 'Microsoft.Insights/actionGroups@2023-01-01' = {
  name: actionGroupName
  location: 'Global'
  properties: {
    groupShortName: actionGroupShortName
    enabled: true
    emailReceivers: [
      {
        name: 'DataOpsOnCall'
        emailAddress: alertEmailAddress
        useCommonAlertSchema: true
      }
    ]
    webhookReceivers: [
      {
        name: 'TeamsDRAlertChannel'
        serviceUri: teamsWebhookUrl
        useCommonAlertSchema: true
      }
      {
        name: 'PagerDutyIncidentBridge'
        serviceUri: pagerdutyWebhookUrl
        useCommonAlertSchema: true
      }
    ]
  }
}

// -----------------------------------------------------------------------------
// 2. Alert 1: Synapse Dedicated SQL Pool DWU Consumption > 90%
// -----------------------------------------------------------------------------
resource synapseSqlPool 'Microsoft.Synapse/workspaces/sqlPools@2021-06-01' existing = {
  name: '${synapseWorkspaceName}/${sqlPoolName}'
}

resource alertSynapseDwuHigh 'Microsoft.Insights/metricAlerts@2018-03-01' = {
  name: 'alert-synapse-dwu-high'
  location: 'Global'
  properties: {
    description: 'Fires when Dedicated SQL Pool DWU consumption exceeds 90% for 15 minutes.'
    severity: 2
    enabled: true
    scopes: [
      synapseSqlPool.id
    ]
    evaluationFrequency: 'PT5M'
    windowSize: 'PT15M'
    criteria: {
      'odata.type': 'Microsoft.Azure.Monitor.SingleResourceMultipleMetricCriteria'
      allOf: [
        {
          name: 'HighDwuMetric'
          metricNamespace: 'Microsoft.Synapse/workspaces/sqlPools'
          metricName: 'dwu_consumption_percent'
          operator: 'GreaterThan'
          threshold: 90
          timeAggregation: 'Average'
          criterionType: 'StaticThresholdCriterion'
        }
      ]
    }
    actions: [
      {
        actionGroupId: actionGroup.id
      }
    ]
  }
}

// -----------------------------------------------------------------------------
// 3. Alert 2: ADLS Gen2 Geo-Replication Lag Alert (Scheduled Query Rule)
// -----------------------------------------------------------------------------
resource alertStorageGeoLag 'Microsoft.Insights/scheduledQueryRules@2023-03-15-preview' = {
  name: 'alert-adls-georeplication-lag'
  location: location
  properties: {
    description: 'Fires when ADLS Gen2 RA-GRS geo-replication exhibits errors or lag.'
    severity: 1
    enabled: true
    evaluationFrequency: 'PT5M'
    windowSize: 'PT15M'
    scopes: [
      logAnalyticsWorkspaceId
    ]
    criteria: {
      allOf: [
        {
          query: '''
            StorageBlobLogs
            | where TimeGenerated > ago(15m)
            | where AccountName =~ '${storageAccountName}'
            | where StatusCode >= 500 or ResponseMd5Checksum != RequestMd5Checksum
            | summarize FailureCount = count() by AccountName
            | where FailureCount > 5
          '''
          timeAggregation: 'Count'
          operator: 'GreaterThan'
          threshold: 5
          failingPeriods: {
            numberOfEvaluationPeriods: 1
            minFailingPeriodsToAlert: 1
          }
        }
      ]
    }
    actions: {
      actionGroups: [
        actionGroup.id
      ]
    }
  }
}

// -----------------------------------------------------------------------------
// 4. Alert 3: Databricks Production Job Failures (Scheduled Query Rule)
// -----------------------------------------------------------------------------
resource alertDatabricksJobFailure 'Microsoft.Insights/scheduledQueryRules@2023-03-15-preview' = {
  name: 'alert-databricks-job-failure'
  location: location
  properties: {
    description: 'Fires immediately when an Azure Databricks production workflow terminates with failure.'
    severity: 1
    enabled: true
    evaluationFrequency: 'PT5M'
    windowSize: 'PT10M'
    scopes: [
      logAnalyticsWorkspaceId
    ]
    criteria: {
      allOf: [
        {
          query: '''
            DatabricksJobs
            | where TimeGenerated > ago(10m)
            | where ActionName in ('runFailed', 'runTimedOut')
            | extend JobName = tostring(parse_json(RequestParams).job_name)
            | summarize FailedRuns = count() by JobName, ActionName
            | where FailedRuns > 0
          '''
          timeAggregation: 'Count'
          operator: 'GreaterThan'
          threshold: 0
          failingPeriods: {
            numberOfEvaluationPeriods: 1
            minFailingPeriodsToAlert: 1
          }
        }
      ]
    }
    actions: {
      actionGroups: [
        actionGroup.id
      ]
    }
  }
}

output actionGroupId string = actionGroup.id
output synapseAlertId string = alertSynapseDwuHigh.id
output storageAlertId string = alertStorageGeoLag.id
output databricksAlertId string = alertDatabricksJobFailure.id
