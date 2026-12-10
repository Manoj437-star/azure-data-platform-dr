# Azure Monitor Alerts & Action Groups for Data Platform DR

This directory contains Infrastructure-as-Code definitions for Azure Monitor alerts and notification action groups ensuring Disaster Recovery readiness.

## Alert Rules Specification

| Alert Name | Target Resource | Metric / Query | Threshold & Window | Severity |
| :--- | :--- | :--- | :--- | :--- |
| **alert-synapse-dwu-high** | Synapse Dedicated SQL Pool (`sqldw_prod`) | `dwu_consumption_percent` | > 90% for 15 minutes (Avg) | Sev 2 (Warning) |
| **alert-adls-georeplication-lag** | Storage Account (`stgdataplatformeastus`) | `StorageBlobLogs` replication failures / lag | > 5 failures in 15 minutes | Sev 1 (Critical) |
| **alert-databricks-job-failure** | Databricks Workspace | `DatabricksJobs` log events (`runFailed`, `runTimedOut`) | > 0 failed runs in 10 minutes | Sev 1 (Critical) |

## Action Group Configuration

- **Name:** `ag-dataplatform-dr-ops`
- **Short Name:** `DROpsAlerts`
- **Receivers:**
  - Email: `dataops-oncall@enterprise.com`
  - Webhook: Microsoft Teams incoming webhook channel for real-time War Room dispatch.

## Deployment via Azure CLI

### Option A: Using Bicep
```bash
az deployment group create \
  --resource-group rg-dataplatform-prod-eastus \
  --template-file infrastructure/monitoring/alerts.bicep \
  --parameters \
    synapseWorkspaceName="syn-prod-eastus-01" \
    sqlPoolName="sqldw_prod" \
    storageAccountName="stgdataplatformeastus" \
    logAnalyticsWorkspaceId="/subscriptions/<sub-id>/resourceGroups/rg-dataplatform-prod-eastus/providers/Microsoft.OperationalInsights/workspaces/law-dataplatform-prod" \
    teamsWebhookUrl="https://outlook.office.com/webhook/..."
```

### Option B: Using ARM Template (JSON)
```bash
az deployment group create \
  --resource-group rg-dataplatform-prod-eastus \
  --template-file infrastructure/monitoring/alerts-template.json \
  --parameters \
    synapseWorkspaceName="syn-prod-eastus-01" \
    sqlPoolName="sqldw_prod" \
    storageAccountName="stgdataplatformeastus" \
    teamsWebhookUrl="https://outlook.office.com/webhook/..."
```
