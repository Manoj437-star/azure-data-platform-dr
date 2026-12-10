# Azure Monitor Alerts, Diagnostics & Log Analytics DR Guide

**Document ID:** `MON-AZURE-DR-001`  
**Classification:** Disaster Recovery Monitoring & Operational Telemetry  
**Target Systems:** Azure Synapse Analytics, ADLS Gen2, Azure Databricks, Azure Automation, Log Analytics  
**Last Updated:** `2026-11-24`  

---

## 1. Executive Summary

This operational guide provides the comprehensive specification, validation, and KQL query catalog for the **Azure Monitor Disaster Recovery Framework**.

The monitoring architecture guarantees real-time observability across the modern data platform, automatically detecting compute saturation, cross-region storage replication lag, workflow failures, and backup SLA breaches before they impact business RTO and RPO objectives.

```mermaid
flowchart TD
    subgraph DataPlatformResources["Monitored Azure Resources"]
        Syn["Azure Synapse Dedicated SQL Pool<br/>(sqldw_prod)"]
        ADLS["ADLS Gen2 Storage Account<br/>(stgdataplatformeastus)"]
        ADB["Azure Databricks Workspace<br/>(adb-prod-eastus-01)"]
        Auto["Azure Automation Account<br/>(aa-dataplatform-dr-eastus-01)"]
    end

    subgraph TelemetryStream["Azure Monitor & Log Analytics"]
        LAW["Log Analytics Workspace<br/>(law-dataplatform-prod-eastus)"]
        Metrics["Azure Monitor Platform Metrics<br/>(dwu_consumption_percent)"]
    end

    subgraph AlertRules["Alert Rules & Scheduled Queries"]
        Alert1["Metric Alert: alert-synapse-dwu-high<br/>(DWU > 90% for 15m - Sev 2)"]
        Alert2["Log Alert: alert-adls-georeplication-lag<br/>(Replication Failures > 5 in 15m - Sev 1)"]
        Alert3["Log Alert: alert-databricks-job-failure<br/>(Job Failures > 0 in 10m - Sev 1)"]
        Alert4["Log Alert: alert-synapse-backup-sla-breach<br/>(Runbook SLA Breach > 0 - Sev 1)"]
    end

    subgraph NotificationHub["Action Group: ag-dataplatform-dr-ops"]
        Email["DataOps On-Call Email<br/>(dataops-oncall@enterprise.com)"]
        Teams["Microsoft Teams War Room Webhook<br/>(#disaster-recovery-alerts)"]
    end

    Syn --> Metrics
    ADLS --> LAW
    ADB --> LAW
    Auto --> LAW

    Metrics --> Alert1
    LAW --> Alert2
    LAW --> Alert3
    LAW --> Alert4

    Alert1 --> NotificationHub
    Alert2 --> NotificationHub
    Alert3 --> NotificationHub
    Alert4 --> NotificationHub

    NotificationHub --> Email
    NotificationHub --> Teams
```

---

## 2. Infrastructure as Code Manifest

All monitoring resources are defined in Infrastructure as Code (IaC) and pre-compiled into ARM templates:

| Resource Type | Resource Name | Template Path | Parameters Path |
| :--- | :--- | :--- | :--- |
| **Action Group** | `ag-dataplatform-dr-ops` | [`infrastructure/monitoring/alerts.bicep`](file:///d:/DevOps/azure-data-platform-dr/infrastructure/monitoring/alerts.bicep) | [`infrastructure/monitoring/alerts.parameters.json`](file:///d:/DevOps/azure-data-platform-dr/infrastructure/monitoring/alerts.parameters.json) |
| **Metric Alert** | `alert-synapse-dwu-high` | [`infrastructure/monitoring/alerts.bicep`](file:///d:/DevOps/azure-data-platform-dr/infrastructure/monitoring/alerts.bicep) | [`infrastructure/monitoring/alerts.parameters.json`](file:///d:/DevOps/azure-data-platform-dr/infrastructure/monitoring/alerts.parameters.json) |
| **Log Alert** | `alert-adls-georeplication-lag` | [`infrastructure/monitoring/alerts.bicep`](file:///d:/DevOps/azure-data-platform-dr/infrastructure/monitoring/alerts.bicep) | [`infrastructure/monitoring/alerts.parameters.json`](file:///d:/DevOps/azure-data-platform-dr/infrastructure/monitoring/alerts.parameters.json) |
| **Log Alert** | `alert-databricks-job-failure` | [`infrastructure/monitoring/alerts.bicep`](file:///d:/DevOps/azure-data-platform-dr/infrastructure/monitoring/alerts.bicep) | [`infrastructure/monitoring/alerts.parameters.json`](file:///d:/DevOps/azure-data-platform-dr/infrastructure/monitoring/alerts.parameters.json) |
| **ARM Template** | Compiled Alerts Deployment | [`infrastructure/monitoring/alerts-template.json`](file:///d:/DevOps/azure-data-platform-dr/infrastructure/monitoring/alerts-template.json) | [`infrastructure/monitoring/alerts.parameters.json`](file:///d:/DevOps/azure-data-platform-dr/infrastructure/monitoring/alerts.parameters.json) |

---

## 3. Alert Rule Specifications & KQL Queries

### 3.1 Alert 1: Synapse DWU Utilization Saturation (`alert-synapse-dwu-high`)
- **Target Resource:** Dedicated SQL Pool (`sqldw_prod`)
- **Metric Namespace:** `Microsoft.Synapse/workspaces/sqlPools`
- **Metric Name:** `dwu_consumption_percent`
- **Threshold:** `> 90%`
- **Time Aggregation:** `Average`
- **Window Size:** `15 Minutes` (`PT15M`)
- **Evaluation Frequency:** `5 Minutes` (`PT5M`)
- **Severity:** `Sev 2` (Warning)
- **Operational Impact:** Extended high DWU utilization delays snapshot creation and may cause backup lock timeouts.

### 3.2 Alert 2: ADLS Gen2 Geo-Replication Lag (`alert-adls-georeplication-lag`)
- **Target Resource:** Log Analytics Workspace scoping `StorageBlobLogs`
- **Threshold:** `> 5` failures within evaluation window
- **Window Size:** `15 Minutes`
- **Severity:** `Sev 1` (Critical)
- **Validated KQL Query:**
  ```kusto
  StorageBlobLogs
  | where TimeGenerated > ago(15m)
  | where AccountName =~ 'stgdataplatformeastus'
  | where StatusCode >= 500 or ResponseMd5Checksum != RequestMd5Checksum
  | summarize FailureCount = count() by AccountName
  | where FailureCount > 5
  ```
- **Diagnostic Source:** Diagnostic settings on `stgdataplatformeastus` sending `StorageRead`, `StorageWrite`, `StorageDelete` to Log Analytics.

### 3.3 Alert 3: Databricks Production Job Failures (`alert-databricks-job-failure`)
- **Target Resource:** Log Analytics Workspace scoping `DatabricksJobs`
- **Threshold:** `> 0` failed runs within evaluation window
- **Window Size:** `10 Minutes`
- **Severity:** `Sev 1` (Critical)
- **Validated KQL Query:**
  ```kusto
  DatabricksJobs
  | where TimeGenerated > ago(10m)
  | where ActionName in ('runFailed', 'runTimedOut')
  | extend JobName = tostring(parse_json(RequestParams).job_name)
  | summarize FailedRuns = count() by JobName, ActionName
  | where FailedRuns > 0
  ```

### 3.4 Alert 4: Synapse Dedicated SQL Pool Backup SLA Breach
- **Target Resource:** Log Analytics Workspace scoping `AzureDiagnostics`
- **Threshold:** `> 0` breach logs in the last evaluation window
- **Window Size:** `15 Minutes`
- **Severity:** `Sev 1` (Critical)
- **Validated KQL Query:**
  ```kusto
  AzureDiagnostics
  | where ResourceProvider == "MICROSOFT.AUTOMATION"
  | where Category == "JobStreams"
  | where ResultDescription has "SLA BREACH DETECTED" or ResultDescription has "Status: FAIL"
  | project TimeGenerated, JobId_g, ResultDescription, StreamType = tostring(parse_json(Properties_s).streamType)
  | summarize BreachEvents = count() by bin(TimeGenerated, 15m), ResultDescription
  | where BreachEvents > 0
  ```

---

## 4. Action Group & Microsoft Teams Integration

- **Action Group Name:** `ag-dataplatform-dr-ops`
- **Short Name:** `DROpsAlerts`
- **Email Notification:** `dataops-oncall@enterprise.com`
- **Teams Webhook:** Configured with `useCommonAlertSchema: true`
- **Common Alert Schema Benefits:**
  - Standardized JSON payload across all Azure Monitor alert types (Metric, Log, Activity Log).
  - Consistent parsing in Microsoft Teams, PagerDuty, and ServiceNow.
  - Automatic extraction of `essentials.alertRule`, `essentials.severity`, and `essentials.alertTargetIDs`.

---

## 5. Deployment Commands

To deploy the monitoring infrastructure without paid compute dependencies:
```bash
az deployment group create \
  --resource-group rg-dataplatform-prod-eastus \
  --template-file infrastructure/monitoring/alerts.bicep \
  --parameters infrastructure/monitoring/alerts.parameters.json
```
