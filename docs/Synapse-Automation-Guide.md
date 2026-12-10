# Azure Synapse Dedicated SQL Pool Backup Automation Guide

**Document ID:** `GUIDE-SYNAPSE-AUTO-001`  
**Target Environment:** Azure Automation Account (PowerShell 7.2)  
**Workload:** Synapse Dedicated SQL Pool DR Backup & Restore Point SLA Auditor  
**Schedule Cadence:** Every 8 Hours (`0 0,8,16 * * *`)  
**Status:** Prepared & Validated (Recurring Schedule: **INACTIVE**)  

---

## 1. Overview & Architecture

This guide details the deployment, configuration, and operation of the automated backup validation runbook for Azure Synapse Analytics Dedicated SQL Pools.

The automation runs inside an **Azure Automation Account** using **PowerShell 7.2** and authenticates against the Azure Resource Manager and Synapse REST APIs using a **System-Assigned Managed Identity**. This eliminates the need for hardcoded service principal credentials, secrets, or certificates.

```mermaid
flowchart TD
    A["Azure Automation Account<br/>(aa-dataplatform-dr-eastus-01)"] -->|"Runs on 8-Hour Schedule<br/>(sched-synapse-backup-audit-8h)"| B["PowerShell 7.2 Runbook<br/>(Validate-Synapse-DedicatedSqlPool-Backups)"]
    B -->|"System-Assigned<br/>Managed Identity"| C["Microsoft Entra ID / ARM"]
    C -->|"Queries Restore Points"| D["Primary Synapse Workspace<br/>(syn-prod-eastus-01)"]
    D -->|"Discovers Pools"| E["Dedicated SQL Pool<br/>(sqldw_prod, sqldw_datamart)"]
    B -->|"On SLA Breach (>10h lag)"| F["Microsoft Teams Incoming Webhook<br/>(Card Notification)"]
    B -->|"Diagnostics Stream"| G["Log Analytics Workspace<br/>(law-dataplatform-prod-eastus)"]
```

---

## 2. Prerequisites & Resource Allocation

| Resource | Value / Recommendation | Purpose |
| :--- | :--- | :--- |
| **Automation Account** | `aa-dataplatform-dr-eastus-01` | Hosts runbook execution and schedules. |
| **Resource Group** | `rg-dataplatform-prod-eastus` | Primary management group in East US. |
| **SKU** | `Basic` (Free tier includes 500 job runtime minutes/month) | Zero idle compute cost. |
| **Runbook Engine** | `PowerShell 7.2` | Native cross-platform Azure cmdlets. |
| **Log Analytics** | `law-dataplatform-prod-eastus` | Diagnostic audit logging and alert rule integration. |
| **Key Vault** | `kv-dataplatform-prod-eastus` | Secure storage for `TeamsWebhookUrl`. |

---

## 3. Step-by-Step Deployment Procedure

### Step 3.1: Deploy Automation Account via Bicep / Azure CLI
To deploy the Automation Account and Runbook without activating the recurring schedule:

```powershell
az deployment group create `
  --resource-group rg-dataplatform-prod-eastus `
  --template-file infrastructure/automation/automation.bicep `
  --parameters infrastructure/automation/automation.parameters.json
```

Or execute directly via Azure CLI:

```powershell
# 1. Create Automation Account
az automation account create `
  --name aa-dataplatform-dr-eastus-01 `
  --resource-group rg-dataplatform-prod-eastus `
  --location eastus `
  --sku Basic `
  --assign-identity `
  --tags Environment=Production Workload=DisasterRecovery ManagedBy=DevOps
```

### Step 3.2: Configure System-Assigned Managed Identity RBAC
Retrieve the Object ID of the Automation Account's Managed Identity and grant minimum required permissions:

```powershell
# Retrieve Principal (Object) ID
$principalId = $(az automation account show `
  --name aa-dataplatform-dr-eastus-01 `
  --resource-group rg-dataplatform-prod-eastus `
  --query identity.principalId -o tsv)

Write-Host "Automation Managed Identity Principal ID: $principalId"

# Grant 'Reader' on Resource Group (to discover Synapse workspaces)
az role assignment create `
  --assignee $principalId `
  --role "Reader" `
  --scope "/subscriptions/634797e9-e825-4199-b9c1-40fc24dc3400/resourceGroups/rg-dataplatform-prod-eastus"

# Grant 'Synapse Viewer' on Synapse Workspace (to query restore points & SQL pools)
az role assignment create `
  --assignee $principalId `
  --role "Synapse Viewer" `
  --scope "/subscriptions/634797e9-e825-4199-b9c1-40fc24dc3400/resourceGroups/rg-dataplatform-prod-eastus/providers/Microsoft.Synapse/workspaces/syn-prod-eastus-01"
```

### Step 3.3: Publish the Runbook
Import and publish the production PowerShell runbook:

```powershell
# Create Runbook
az automation runbook create `
  --name "Validate-Synapse-DedicatedSqlPool-Backups" `
  --automation-account-name "aa-dataplatform-dr-eastus-01" `
  --resource-group "rg-dataplatform-prod-eastus" `
  --type "PowerShell72" `
  --description "Audits Synapse Dedicated SQL Pool restore points every 8 hours."

# Upload script content
az automation runbook replace-content `
  --name "Validate-Synapse-DedicatedSqlPool-Backups" `
  --automation-account-name "aa-dataplatform-dr-eastus-01" `
  --resource-group "rg-dataplatform-prod-eastus" `
  --content @infrastructure/automation/Synapse-Backup-Validation-Runbook.ps1

# Publish Runbook
az automation runbook publish `
  --name "Validate-Synapse-DedicatedSqlPool-Backups" `
  --automation-account-name "aa-dataplatform-dr-eastus-01" `
  --resource-group "rg-dataplatform-prod-eastus"
```

### Step 3.4: Configure the 8-Hour Schedule (Kept Inactive)
Create the 8-hour recurrence schedule (`00:00, 08:00, 16:00 UTC`):

```powershell
# Create 8-hour schedule
az automation schedule create `
  --name "sched-synapse-backup-audit-8h" `
  --automation-account-name "aa-dataplatform-dr-eastus-01" `
  --resource-group "rg-dataplatform-prod-eastus" `
  --frequency "Hour" `
  --interval 8 `
  --start-time "2026-11-25T00:00:00Z" `
  --description "Synapse backup SLA validation schedule (every 8 hours)"
```

> [!IMPORTANT]
> **Cost Control Constraint:** Do NOT link the schedule to the runbook until production go-live is approved. The schedule status must remain **INACTIVE** during pre-production POC stages.

---

## 4. Diagnostic Logging & Azure Monitor Integration

Connect the Automation Account execution logs to Azure Log Analytics:

```powershell
# Retrieve Log Analytics Workspace Resource ID
$lawId = $(az monitor log-analytics workspace show `
  --workspace-name law-dataplatform-prod-eastus `
  --resource-group rg-dataplatform-prod-eastus `
  --query id -o tsv)

# Create Diagnostic Settings
az monitor diagnostic-settings create `
  --name "diag-automation-to-law" `
  --resource "/subscriptions/634797e9-e825-4199-b9c1-40fc24dc3400/resourceGroups/rg-dataplatform-prod-eastus/providers/Microsoft.Automation/automationAccounts/aa-dataplatform-dr-eastus-01" `
  --workspace $lawId `
  --logs '[{"category": "JobLogs", "enabled": true}, {"category": "JobStreams", "enabled": true}]' `
  --metrics '[{"category": "AllMetrics", "enabled": true}]'
```

### KQL Query to Monitor Runbook SLA Results
To query validation outcomes in Log Analytics:

```kusto
AzureDiagnostics
| where ResourceProvider == "MICROSOFT.AUTOMATION"
| where Category == "JobStreams"
| where ResultDescription has "SLA" or ResultDescription has "Overall Result"
| project TimeGenerated, JobId_g, ResultDescription, Level = tostring(parse_json(Properties_s).streamType)
| order by TimeGenerated desc
```

---

## 5. Testing & Operational Verification

### Execute Controlled Test Run (Mock Mode)
Run a single controlled execution to verify pipeline wiring without incurring compute charges:

```powershell
az automation runbook start `
  --name "Validate-Synapse-DedicatedSqlPool-Backups" `
  --automation-account-name "aa-dataplatform-dr-eastus-01" `
  --resource-group "rg-dataplatform-prod-eastus" `
  --parameters '{"MockMode": true, "MockScenario": "Healthy"}'
```

### Verify Job Stream Output
```powershell
# Retrieve latest job ID
$jobId = $(az automation job list `
  --automation-account-name aa-dataplatform-dr-eastus-01 `
  --resource-group rg-dataplatform-prod-eastus `
  --runbook-name Validate-Synapse-DedicatedSqlPool-Backups `
  --query "[0].id" -o tsv)

# Fetch Job Output
az automation job get-output `
  --id $jobId `
  --automation-account-name aa-dataplatform-dr-eastus-01 `
  --resource-group rg-dataplatform-prod-eastus
```

---

## 6. Microsoft Teams Alert Webhook Configuration

When an SLA breach is detected (> 10h lag or missing snapshots), the runbook dispatches an actionable Microsoft Teams card:

### Card Schema Fields
- **Title:** `🚨 SYNAPSE BACKUP SLA VIOLATION`
- **Environment:** `Azure Synapse DR (Primary: East US, Secondary: West US)`
- **Breach Details:** Pool name, current age in hours, SLA threshold (10h), reason.
- **Action Links:** Direct URL to Azure Portal Synapse Restore Point blade.

### Security Best Practices
- Never commit the incoming webhook URL to source control.
- Store the webhook in Azure Key Vault: `az keyvault secret set --vault-name kv-dataplatform-prod-eastus --name TeamsWebhookUrl --value "<WEBHOOK_URL>"`
- The runbook automatically masks webhook tokens in all diagnostic output.
