# Enterprise Production Cost Approval & FinOps Matrix
## Azure Data Platform Disaster Recovery Architecture

**Document ID:** `FIN-DATA-COST-001`  
**Classification:** Financial Governance & Infrastructure Budgeting  
**Target Environments:** Primary (`eastus`) & Secondary Standby (`westus`)  
**Scope:** Synapse Dedicated SQL Pool (DW1000c), Databricks Compute, ADLS Gen2, Key Vault, Azure Monitor  
**Target Monthly POC Budget:** &le; \$500.00 / Month  
**Target Production Monthly Operating Budget:** \$1,500.00 &ndash; \$2,200.00 / Month  
**Status:** Financial Governance Specification & Formal Approval Gates  

---

## 1. Executive Summary & Cost Philosophy

The Azure Data Platform Disaster Recovery architecture is engineered on **FinOps "Active/Standby Pilot-Light" principles**:
1. **Zero Idle DR Compute:** The secondary region (`westus`) runs zero persistent compute clusters or dedicated database engines during steady state.
2. **Gated Production Provisioning:** Dedicated SQL Pools (`DW1000c`) are strictly gated behind parameter `deployDedicatedSqlPool: false` until explicit budget approval.
3. **Automated Auto-Pause & Auto-Termination:** Ephemeral compute shuts down automatically when idle.
4. **Transparent Approval Gates:** No billable infrastructure may be unlocked without formal sign-off from designated budget owners.

---

## 2. Comprehensive Resource-by-Resource Financial Model

```
+---------------------------------------------------------------------------------------------------------+
|                                    MONTHLY FINANCIAL MODEL SUMMARY                                      |
+------------------------------------+--------------------------+--------------------+--------------------+
| Resource Component                 | Provisioning State       | Steady-State (POC) | Production Active  |
+------------------------------------+--------------------------+--------------------+--------------------+
| Synapse Dedicated SQL Pool DW1000c | Gated / Unprovisioned    | $0.00              | $325.08 - $1,088.64|
| Synapse Spark Pool (3-10 Nodes)    | Auto-Pause (15 min idle) | $0.00              | $45.00 - $120.00   |
| Databricks Workspace (Premium)     | Workspace Only           | $0.00              | $0.00              |
| Databricks 6h Ephemeral Backup Job | Configured (PAUSED)      | $0.00              | $1.20              |
| Primary ADLS Gen2 (100 GB RA-GRS)  | Provisioned (Online)     | $3.60              | $18.00 (500 GB)    |
| Secondary ADLS Gen2 (100 GB LRS)   | Provisioned (Online)     | $1.80              | $9.00 (500 GB)     |
| Azure Key Vault (Dual Region)      | IaC Ready                | $0.00              | $1.00              |
| Azure Automation (8-Hour Runbook)  | Basic (500 min free)     | $0.00              | $0.00 (Free Tier)  |
| Azure Monitor & Log Analytics      | Diagnostics Ingestion    | $0.00              | $15.00             |
+------------------------------------+--------------------------+--------------------+--------------------+
| TOTAL ESTIMATED MONTHLY SPEND      |                          | $5.40 / Month      | $414.28 - $1,252.84|
+------------------------------------+--------------------------+--------------------+--------------------+
```

---

## 3. Deep-Dive Financial Analysis by Component

### 3.1 Azure Synapse Dedicated SQL Pool (`DW1000c`)
- **Unit Rate:** **\$1.512 per hour** (Standard Pay-As-You-Go in East US).
- **Cost Scenario A: Continuous Running (24x7x365):**
  $$720\text{ hours} \times \$1.512 = \mathbf{\$1,088.64\text{ / month}}$$
- **Cost Scenario B: Optimized Business Hours with Auto-Pause (Recommended):**
  - Monday &ndash; Friday, 08:00 &ndash; 18:00 UTC (10 hours/day = ~215 hours/month).
  - Automatically paused on nights and weekends:
    $$215\text{ hours} \times \$1.512 = \mathbf{\$325.08\text{ / month (70\% Savings)}}$$
- **Cost Scenario C: Secondary Region Standby (`westus`):**
  - Unprovisioned or Paused: **\$0.00 compute spend**. Storage retention costs only (~$0.17/GB/month).

### 3.2 Azure Synapse Spark Pool (`spark_analytics`)
- **Node Size:** `Medium` (8 vCores, 64 GB RAM per node).
- **Unit Rate:** **\$0.32 per vCore-hour**.
- **Auto-Pause:** Enforced at **15 minutes** idle time (`autoPause.delayInMinutes: 15`).
- **Cost when Idle:** **\$0.00**.

### 3.3 Azure Databricks Automation Backup Compute
- **Compute Architecture:** Single-Node Ephemeral Job Compute (`Standard_D4ds_v5`: 4 vCores, 16 GB RAM).
- **Cost Rate:** ~\$0.30 per hour (VM + Databricks DBU).
- **6-Hour Backup Job Duration:** ~2 minutes per run = 4 runs/day = 8 minutes/day.
- **Monthly Run Cost:**
  $$\frac{8\text{ minutes}}{60} \times 30\text{ days} \times \$0.30 = \mathbf{\$1.20\text{ / month}}$$

### 3.4 Azure Data Lake Storage Gen2 (ADLS Gen2)
- **Primary Storage (`stgdataplatformeastus`):**
  - Redundancy: `Standard_RAGRS` (Read-Access Geo-Redundant Storage).
  - Rate: ~\$0.036 / GB / month. 100 GB baseline = **\$3.60 / month**.
- **Secondary Storage (`stgdataplatformwestus`):**
  - Redundancy: `Standard_LRS` (Locally Redundant Storage target).
  - Rate: ~\$0.018 / GB / month. 100 GB baseline = **\$1.80 / month**.

### 3.5 Azure Automation Account
- **SKU:** `Basic`.
- **Free Allowance:** First **500 job runtime minutes per month are free**.
- **8-Hour Backup Validation Runbook:** Runs for ~45 seconds = 3 runs/day = ~68 minutes/month.
- **Total Spend:** **\$0.00 / month (Fully covered by free allowance)**.

---

## 4. Formal Cost Approval Gates

Before any component transition from POC/Gated state to Active Production state, the corresponding approval gate must be signed off:

| Gate Identifier | Description of Activity | Budget Impact | Mandatory Sign-Off Role | Sign-Off Status |
| :---: | :--- | :--- | :--- | :---: |
| **GATE-COST-01** | **Deploy Base Workspaces:** Synapse & Databricks Workspaces deployed with `deployDedicatedSqlPool: false`. | **\$0.00 / Month** | Lead Cloud Architect | **APPROVED & COMPLETED** |
| **GATE-COST-02** | **Deploy ADLS Gen2 Storage:** Provision `stgdataplatformeastus` (RA-GRS) and `stgdataplatformwestus` (LRS). | **\$5.40 / Month** | Data Platform Lead | **APPROVED & COMPLETED** |
| **GATE-COST-03** | **Unpause 6-Hour Databricks Backup:** Activate automated ephemeral metadata backup job. | **\$1.20 / Month** | DataOps Lead | **READY FOR APPROVAL** |
| **GATE-COST-04** | **Deploy Dedicated SQL Pool (DW1000c):** Execute `workspaces.prod.parameters.json` with `deployDedicatedSqlPool: true`. | **\$325.08 &ndash; \$1,088.64 / Mo** | FinOps Lead & VP of Data | **APPROVAL REQUIRED** |
| **GATE-COST-05** | **Activate Synapse 8-Hour Runbook:** Set `enableSchedule: true` in `automation.parameters.json`. | **\$0.00 / Month** | DevOps Lead | **READY FOR APPROVAL** |
| **GATE-COST-06** | **Deploy Azure Monitor Alert Rules:** Deploy `alerts.bicep` with Teams and PagerDuty Action Groups. | **\$15.00 / Month** | Operations Lead | **READY FOR APPROVAL** |

---

## 5. Automated Pause/Resume Cost Control Script

To enforce the optimized 70% cost savings for the Dedicated SQL Pool, the following PowerShell automation runs on an Azure Automation schedule:

```powershell
<#
.SYNOPSIS
    Cost Optimization: Automatically pauses Synapse Dedicated SQL Pool outside business hours.
#>
param (
    [string]$WorkspaceName = "syn-prod-eastus-01",
    [string]$ResourceGroupName = "rg-dataplatform-prod-eastus",
    [string]$SqlPoolName = "sqldw_prod",
    [ValidateSet("Pause", "Resume")]
    [string]$Action = "Pause"
)

Connect-AzAccount -Identity | Out-Null

$pool = Get-AzSynapseSqlPool -WorkspaceName $WorkspaceName -ResourceGroupName $ResourceGroupName -Name $SqlPoolName
if ($Action -eq "Pause" -and $pool.Status -eq "Online") {
    Write-Host "Pausing Dedicated SQL Pool $SqlPoolName to halt billable DW1000c compute..."
    Suspend-AzSynapseSqlPool -WorkspaceName $WorkspaceName -ResourceGroupName $ResourceGroupName -Name $SqlPoolName
    Write-Host "Pool paused. Compute billing stopped."
} elseif ($Action -eq "Resume" -and $pool.Status -eq "Paused") {
    Write-Host "Resuming Dedicated SQL Pool $SqlPoolName for business hours..."
    Resume-AzSynapseSqlPool -WorkspaceName $WorkspaceName -ResourceGroupName $ResourceGroupName -Name $SqlPoolName
    Write-Host "Pool resumed and online."
}
```

---

## 6. Budget Alerts & Automated Cost Anomaly Thresholds

Azure Cost Management budget alerts must be configured on subscription `634797e9-e825-4199-b9c1-40fc24dc3400`:
- **Monthly Budget Threshold:** **\$500.00** during pre-production; **\$1,500.00** for production.
- **Alert Tiers:**
  - **50% of Budget (\$250.00):** Informational notification to FinOps team.
  - **80% of Budget (\$400.00):** Warning notification to Data Platform Lead.
  - **100% of Budget (\$500.00):** Critical alert triggering emergency review and automated pause of non-essential compute.
