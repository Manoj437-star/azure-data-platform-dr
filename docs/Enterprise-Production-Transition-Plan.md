# Enterprise Production Transition Plan: Azure Synapse & Databricks BCDR

**Document ID:** `PLAN-ENT-TRANSITION-01`  
**Classification:** Confidential &mdash; Enterprise Operations & Architecture  
**Target Architecture:** Multi-Region Disaster Recovery for Azure Synapse Analytics and Azure Databricks  
**Primary Region:** East US (`rg-dataplatform-prod-eastus`)  
**Secondary Region:** West US (`rg-dataplatform-dr-westus`)  
**Alternative Failover Pairing:** East US 2 (`rg-dataplatform-prod-eastus2`) & Central US (`rg-dataplatform-dr-centralus`)  
**Active Subscription ID:** `634797e9-e825-4199-b9c1-40fc24dc3400`  
**Active Tenant ID:** `d3f87a68-ff3f-4f68-8aef-07a43059fc04`  

---

## 1. Executive Summary & Transition Governance

This document establishes the formal, multi-workstream roadmap for transitioning the validated Azure Synapse Analytics and Azure Databricks Disaster Recovery (DR) Proof-of-Concept (POC) into a production-grade, 24x7 enterprise operational posture.

During the POC phase, all core architectural pillars were comprehensively proven:
- **ADLS Gen2 Storage:** 4 production containers (`raw`, `curated`, `workspace`, `dr-metadata-backups`), Read-Access Geo-Redundant Storage (RA-GRS), and hierarchical namespace (HNS).
- **Databricks Metadata Backup:** Live metadata bundle export and ADLS upload verified across 6 audit domains with 48 passing unit tests.
- **Synapse Analytics:** Backup validation engine verified across 6 realistic failure and restore point scenarios.
- **Cost Discipline:** Strict zero-unapproved-spend governance maintained; Dedicated SQL Pools unprovisioned during validation to prevent unbudgeted DWU burn.

This plan details the exact procedural gates required to activate production features, resolve regional capacity constraints, initialize Databricks workspace SSO, activate scheduled backup automation, and establish operational monitoring.

---

## 2. Transition Workstreams & Implementation Architecture

```mermaid
flowchart TD
    subgraph WS1[Workstream 1: Regional Quota & Infrastructure]
        Q1[Evaluate East US vs East US 2] --> Q2[Submit Azure Support Quota Ticket]
        Q2 --> Q3[Validate Bicep IaC Deployment]
    end

    subgraph WS2[Workstream 2: Dedicated SQL Pool & FinOps]
        C1[Budget Approval Gate] --> C2[Provision DW1000c Pool]
        C2 --> C3[Enforce Auto-Pause Runbook 70% Savings]
    end

    subgraph WS3[Workstream 3: Databricks Admin SSO & IAM]
        S1[First-Time Admin Browser SSO] --> S2[Control Plane Org ID Binding]
        S2 --> S3[Unity Catalog Metastore Assignment]
    end

    subgraph WS4[Workstream 4: Databricks Backup Automation]
        B1[Inspect Job 671183375806660] --> B2[Verify Ephemeral Compute]
        B2 --> B3[Activate 6-Hour Cron Schedule]
    end

    subgraph WS5[Workstream 5: Synapse Validation Automation]
        A1[Deploy Managed Identity Runbook] --> A2[Verify RBAC Permissions]
        A2 --> A3[Activate 8-Hour Schedule]
    end

    subgraph WS6[Workstream 6: Enterprise Azure Monitor]
        M1[Deploy Action Groups Teams + PagerDuty] --> M2[Deploy Metric & Log Alert Rules]
        M2 --> M3[Verify End-to-End Paging]
    end

    WS1 --> WS2
    WS3 --> WS4
    WS2 --> WS5
    WS4 --> WS6
    WS5 --> WS6
```

---

## 3. Workstream 3: Databricks Workspace Administrator SSO & Identity Setup

### 3.1 Background & Root Cause
When an Azure Databricks workspace is created programmatically via ARM, Bicep, or Terraform, the workspace exists in the Azure Resource Manager plane, but its internal control-plane organization record (Databricks Org ID) is uninitialized. Until an authorized Azure Active Directory (AAD) administrator opens the workspace in a web browser, the control plane cannot establish single sign-on (SSO) session tokens, and automated API tokens or service principal job executions may encounter intermittent authentication hurdles.

### 3.2 Workspace Administrator SSO Onboarding Checklist

```
+---------------------------------------------------------------------------------------+
|                 DATABRICKS WORKSPACE ADMINISTRATOR SSO CHECKLIST                      |
+----+---------------------------------------------------------------+------------------+
| #  | Operational Task                                              | Status           |
+----+---------------------------------------------------------------+------------------+
| 01 | Verify User Azure RBAC: Confirm target administrator has       | [ ] READY        |
|    | 'Contributor' or 'Owner' on rg-dataplatform-prod-eastus.      |                  |
| 02 | Browser Launch: Navigate to Azure Portal and locate           | [ ] READY        |
|    | Databricks workspace adb-prod-eastus-01.                       |                  |
| 03 | Launch Workspace: Click 'Launch Workspace' to initiate        | [ ] READY        |
|    | Azure Active Directory OpenID Connect handshake.              |                  |
| 04 | Accept Enterprise Consent: Accept multi-tenant identity       | [ ] READY        |
|    | delegation prompt if displayed by enterprise Azure AD.        |                  |
| 05 | Admin Console Verification: Navigate to Admin Settings > Users| [ ] READY        |
|    | and confirm primary identity is listed as workspace admin.    |                  |
| 06 | Service Principal Assignment: Grant SP 'sp-dataplatform-dr'   | [ ] READY        |
|    | workspace access and add to the 'admins' group.               |                  |
| 07 | Repeat for Secondary Workspace: Execute steps 01-06 for       | [ ] READY        |
|    | adb-dr-westus-01 (or Central US secondary).                   |                  |
+----+---------------------------------------------------------------+------------------+
```

### 3.3 Unity Catalog Metastore Assignment
For enterprise Unity Catalog (UC) deployments:
1. **Metastore Linkage:** Link both primary and secondary workspaces to the regional Unity Catalog metastore:
   ```bash
   databricks unity-catalog metastores assign \
     --metastore-id <metastore-id> \
     --workspace-id 7405607615321980
   ```
2. **External Data Access:** Configure Storage Credentials referencing the user-assigned Managed Identity for `stgdataplatformeastus`.
3. **External Locations:** Define external locations for `abfss://raw@stgdataplatformeastus.dfs.core.windows.net/` and `abfss://curated@...`.

---

## 4. Workstream 4: Databricks Backup Automation Activation

### 4.1 Job Configuration Audit
The metadata backup job is currently created and configured in the primary Databricks workspace:
- **Workspace URL:** `https://adb-7405607615321980.0.azuredatabricks.net`
- **Job Name:** `Databricks-Metadata-Backup-6hr`
- **Job ID:** `671183375806660`
- **Current Schedule State:** `PAUSED` (Cron: `0 0 */6 * * ?`)
- **Compute Architecture:** Ephemeral Job Cluster (`Standard_D4ds_v5`, 1 worker, Auto-terminate upon completion, Spark 13.3 LTS). Ephemeral compute incurs zero idle costs when tasks are not executing.
- **Backup Destination:** `abfss://dr-metadata-backups@stgdataplatformeastus.dfs.core.windows.net/backups/`

### 4.2 Step-by-Step Production Activation Procedure

```mermaid
sequenceDiagram
    autonumber
    participant Lead as DevOps / FinOps Lead
    participant CLI as Databricks CLI / REST API
    participant WS as Databricks Workspace
    participant ADLS as ADLS Gen2 Storage

    Lead->>CLI: databricks jobs get --job-id 671183375806660
    CLI-->>Lead: Confirm Job JSON & Ephemeral Cluster Config
    Lead->>CLI: databricks jobs update (Set pause_status = "UNPAUSED")
    CLI->>WS: Apply Schedule Activation
    WS-->>CLI: HTTP 200 OK
    Note over WS,ADLS: Every 6 hours: Spin up ephemeral node, export JSON, stream to ADLS, terminate node
```

#### Exact Command Line Activation:
```bash
# 1. Authenticate with Azure CLI / Databricks CLI
az account set --subscription "634797e9-e825-4199-b9c1-40fc24dc3400"

# 2. Verify current job status
databricks jobs get --job-id 671183375806660

# 3. Activate recurring 6-hour schedule
cat << 'EOF' > /tmp/unpause_schedule.json
{
  "job_id": 671183375806660,
  "new_settings": {
    "schedule": {
      "quartz_cron_expression": "0 0 */6 * * ?",
      "timezone_id": "UTC",
      "pause_status": "UNPAUSED"
    }
  }
}
EOF

databricks jobs update --json @/tmp/unpause_schedule.json

# 4. Verify schedule is active
databricks jobs get --job-id 671183375806660 | grep -A 5 "schedule"
```

### 4.3 Backup Retention & Concurrency Management
- **Timestamped Paths:** Every run produces a unique timestamped path: `backups/databricks_backup_YYYYMMDD_HHMMSS/`.
- **Atomic Manifests:** A consolidated manifest `consolidated_metadata_bundle.json` is generated with MD5 integrity checksums.
- **ADLS Lifecycle Policy:** Configure an ADLS Gen2 lifecycle management rule to transition backup blobs older than 30 days to Cool tier, and expire blobs older than 90 days.

---

## 5. Workstream 5: Synapse Validation Automation Activation

### 5.1 Architecture & Security Posture
- **Azure Automation Account:** `aa-dataplatform-dr-eastus-01`
- **Managed Identity:** System-Assigned Managed Identity enabled on the Automation Account.
- **RBAC Role Assignment:** `Reader` on `rg-dataplatform-prod-eastus` and `rg-dataplatform-dr-westus`, and `Synapse Contributor` on `syn-prod-eastus-01`.
- **Runbook Script:** `scripts/synapse/Synapse-Backup-Validation-Runbook.ps1`
- **Schedule:** Recurring every 8 hours (`00:00`, `08:00`, `16:00` UTC). Currently inactive.

### 5.2 Step-by-Step Schedule Activation Procedure

```powershell
# 1. Connect to Azure Subscription
Connect-AzAccount -SubscriptionId "634797e9-e825-4199-b9c1-40fc24dc3400"

# 2. Verify Automation Account Managed Identity RBAC
$aa = Get-AzAutomationAccount -ResourceGroupName "rg-dataplatform-prod-eastus" -Name "aa-dataplatform-dr-eastus-01"
Write-Host "Managed Identity Principal ID: $($aa.Identity.PrincipalId)"

# 3. Verify Runbook Publish State
$runbook = Get-AzAutomationRunbook -ResourceGroupName "rg-dataplatform-prod-eastus" `
    -AutomationAccountName "aa-dataplatform-dr-eastus-01" -Name "Synapse-Backup-Validation-Runbook"
Write-Host "Runbook State: $($runbook.State)"

# 4. Activate 8-Hour Production Schedule
$scheduleParams = @{
    ResourceGroupName      = "rg-dataplatform-prod-eastus"
    AutomationAccountName  = "aa-dataplatform-dr-eastus-01"
    Name                   = "Schedule-Synapse-Backup-8hr"
    IsEnabled              = $true
}
Set-AzAutomationSchedule @scheduleParams

# 5. Link Runbook to Active Schedule with Production Parameters
Register-AzAutomationScheduledRunbook -ResourceGroupName "rg-dataplatform-prod-eastus" `
    -AutomationAccountName "aa-dataplatform-dr-eastus-01" `
    -RunbookName "Synapse-Backup-Validation-Runbook" `
    -ScheduleName "Schedule-Synapse-Backup-8hr" `
    -Parameters @{
        ResourceGroupName = "rg-dataplatform-prod-eastus"
        WorkspaceName     = "syn-prod-eastus-01"
        MockMode          = $false
        MaxRpoHours       = 8
        TeamsWebhookUrl   = "https://enterprise.webhook.office.com/webhookb2/teams-dr-alerts"
    }
```

---

## 6. Workstream 6: Enterprise Azure Monitor & Action Groups

### 6.1 Multi-Channel Action Group Architecture
Production alerting utilizes a dual-channel notification strategy:
1. **PagerDuty Incident Bridge (`PagerDutyIncidentBridge`):** High-severity Sev 0/1 alerts automatically page the on-call Site Reliability Engineer (SRE).
2. **Microsoft Teams Webhook (`TeamsDrChannel`):** Real-time Adaptive Cards posted to `#data-platform-dr-warroom`.
3. **Email Notification:** Direct escalation to Cloud Operations Distribution List.

```mermaid
flowchart LR
    A[Azure Monitor Alert Rules] --> B[Action Group: ag-dataplatform-dr-critical]
    B --> C[PagerDuty Webhook<br/>Incident Auto-Creation]
    B --> D[Teams Webhook<br/>Adaptive Card in War Room]
    B --> E[Email: ops-team@enterprise.com]
```

### 6.2 Metric & Log Alert Specifications

| Alert Name | Target Resource | Signal Type / Metric | Threshold / Logic | Sev | Action Group |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `Alert-Synapse-DWU-Critical` | `syn-prod-eastus-01` | Metric: `SqlPoolDataWarehouseUnitsPercentage` | $> 90\%$ sustained for 15 min | Sev 1 | `ag-dataplatform-dr-critical` |
| `Alert-ADLS-ReplicationLag-EastUS` | `stgdataplatformeastus` | Metric: `GeoReplicationLag` (LST delta) | $> 360\text{ minutes}$ (6 hours) | Sev 1 | `ag-dataplatform-dr-critical` |
| `Alert-Databricks-BackupJob-Failed` | Primary Databricks Workspace | Log Analytics: `DatabricksJobs` | Failed run or status != SUCCESS | Sev 2 | `ag-dataplatform-dr-critical` |
| `Alert-Synapse-BackupBreach` | Log Analytics Workspace | Custom Log: `SynapseBackupStatus_CL` | `status == "FAIL"` or `rpoBreached == true` | Sev 1 | `ag-dataplatform-dr-critical` |

### 6.3 Deployment Commands for Alerts IaC
The infrastructure template has been verified and updated with PagerDuty webhook support:
- Bicep: [`infrastructure/monitoring/alerts.bicep`](file:///d:/DevOps/azure-data-platform-dr/infrastructure/monitoring/alerts.bicep)
- ARM: [`infrastructure/monitoring/alerts-template.json`](file:///d:/DevOps/azure-data-platform-dr/infrastructure/monitoring/alerts-template.json)
- Parameters: [`infrastructure/monitoring/alerts.parameters.json`](file:///d:/DevOps/azure-data-platform-dr/infrastructure/monitoring/alerts.parameters.json)

```bash
az deployment group create \
  --resource-group "rg-dataplatform-prod-eastus" \
  --template-file "infrastructure/monitoring/alerts.bicep" \
  --parameters "infrastructure/monitoring/alerts.parameters.json"
```

---

## 7. Workstream 7: Quarterly DR Drill Rollout & Schedule

### 7.1 Annual Drill Calendar

| Quarter | Drill Name | Drill Format | Scope | Target Window |
| :--- | :--- | :--- | :--- | :--- |
| **Q1** | Tabletop Simulation | Tabletop Exercise | Regional Outage & Failover Decision Tree | 3rd Week of January |
| **Q2** | Controlled Synthetic Restore | Sandbox Live Restore | Databricks Metadata Restore & Synapse Geo-Backup | 3rd Week of April |
| **Q3** | Storage Failover Drill | Non-Prod Live Cutover | ADLS Gen2 Account Failover & DNS Cutover | 3rd Week of July |
| **Q4** | Full BCDR Scenario Simulation | Integrated Tabletop | Full Regional Outage, Key Vault sync, Failback | 3rd Week of October |

Operational procedures for executing drills are codified in [`docs/Quarterly-DR-Tabletop-Execution-Guide.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Quarterly-DR-Tabletop-Execution-Guide.md).

---

## 8. Rollback & Emergency Contingency Procedures

If any operational anomaly occurs during schedule activation or infrastructure deployment:

1. **Databricks Automation Rollback:**
   ```bash
   # Immediately pause the Databricks job
   databricks jobs update --json '{"job_id": 671183375806660, "new_settings": {"schedule": {"pause_status": "PAUSED"}}}'
   ```
2. **Synapse Automation Rollback:**
   ```powershell
   # Disable the Automation Runbook schedule
   Set-AzAutomationSchedule -ResourceGroupName "rg-dataplatform-prod-eastus" `
       -AutomationAccountName "aa-dataplatform-dr-eastus-01" -Name "Schedule-Synapse-Backup-8hr" -IsEnabled $false
   ```
3. **Dedicated SQL Pool Emergency Pause:**
   ```powershell
   # Pause Dedicated SQL Pool to arrest DWU compute costs
   Suspend-AzSynapseSqlPool -ResourceGroupName "rg-dataplatform-prod-eastus" `
       -WorkspaceName "syn-prod-eastus-01" -Name "syndw_prod_eastus"
   ```

---

## 9. Cross-Reference Documentation

- [Production Execution Checklist](file:///d:/DevOps/azure-data-platform-dr/docs/Production-Execution-Checklist.md) &mdash; Detailed gate verification checklist.
- [Production Cost Approval Matrix](file:///d:/DevOps/azure-data-platform-dr/docs/Production-Cost-Approval-Matrix.md) &mdash; FinOps approvals and budget controls.
- [Regional Quota Resolution Guide](file:///d:/DevOps/azure-data-platform-dr/docs/Regional-Quota-Resolution-Guide.md) &mdash; Azure Support quota ticket instructions.
- [Quarterly DR Tabletop Guide](file:///d:/DevOps/azure-data-platform-dr/docs/Quarterly-DR-Tabletop-Execution-Guide.md) &mdash; Exercise execution guide and scorecards.
- [Failback Runbook](file:///d:/DevOps/azure-data-platform-dr/docs/Failback-Runbook.md) &mdash; Failback operations and reverse data replication.
