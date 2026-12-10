# Production Execution Checklist: Azure Synapse & Databricks BCDR

**Document ID:** `CHK-PROD-EXEC-01`  
**Classification:** Confidential &mdash; Enterprise Operations  
**Target Environment:** Microsoft Azure Commercial Cloud  
**Active Subscription ID:** `634797e9-e825-4199-b9c1-40fc24dc3400` (`Azure subscription 1`)  
**Active Tenant ID:** `d3f87a68-ff3f-4f68-8aef-07a43059fc04` (`devopsmaster1outlook.onmicrosoft.com`)  
**Primary Region:** East US (`rg-dataplatform-prod-eastus`)  
**Secondary Region:** West US (`rg-dataplatform-dr-westus`)  
**Secondary Alternative:** East US 2 (`rg-dataplatform-prod-eastus2`) & Central US (`rg-dataplatform-dr-centralus`)  

---

## 1. Executive Summary & Readiness Status

This checklist provides the authoritative operational inventory of all engineering tasks required to move the Azure Synapse Analytics and Azure Databricks Business Continuity & Disaster Recovery (BCDR) platform from POC validation into 24x7 enterprise production.

### Operational State Summary

```mermaid
pie title Production Task Readiness Distribution
    "COMPLETED (Validated & Tested)" : 32
    "READY (Pre-Staged for Execution)" : 14
    "APPROVAL REQUIRED (FinOps / Security Gate)" : 6
    "BLOCKED (Awaiting Microsoft Quota Approval)" : 2
```

- **COMPLETED (32 Tasks):** Infrastructure code (Bicep/ARM), storage configuration, live metadata backup, mock validation suites, test harnesses, documentation, and failback runbooks.
- **READY (14 Tasks):** Staged parameter files, restore scripts, runbooks, Action Group definitions, and tabletop exercise guides.
- **APPROVAL REQUIRED (6 Tasks):** FinOps budget allocation for Dedicated SQL Pools, 6-hour job schedule unpausing, 8-hour runbook schedule activation, PagerDuty live credential injection.
- **BLOCKED (2 Tasks):** Synapse logical server provisioning in East US pending Microsoft Azure Regional Quota approval (`SqlServerRegionDoesNotAllowProvisioning`). Alternative parameters ready.

---

## 2. Master Activity Classification Matrix

| Activity ID | Workstream | Task Description | Current Status | Blocker / Approval Gate | Execution Prerequisite |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `ACT-01-01` | WS1: Quota | Root Cause Analysis of East US quota restriction | **COMPLETED** | None | Verified in `Regional-Quota-Resolution-Guide.md` |
| `ACT-01-02` | WS1: Quota | Submit Azure Support ticket for East US / West US quota | **READY** | Support Ticket Submission | Requires human portal action |
| `ACT-01-03` | WS1: Quota | Pre-stage East US 2 / Central US alternative parameters | **COMPLETED** | None | Verified in `test_bicep_arm_validation.py` |
| `ACT-02-01` | WS2: Synapse | Dedicated SQL Pool DW1000c Bicep template validation | **COMPLETED** | None | IaC verified with `deployDedicatedSqlPool: true` |
| `ACT-02-02` | WS2: Synapse | FinOps Budget Approval ($325.08 - $1,088.64/mo) | **APPROVAL REQ** | `GATE-COST-01` | Formal business sign-off |
| `ACT-02-03` | WS2: Synapse | Provision Dedicated SQL Pool in Primary Workspace | **BLOCKED** | East US Quota Approval | Blocked by `SqlServerRegionDoesNotAllowProvisioning` |
| `ACT-02-04` | WS2: Synapse | Configure Automated Pause/Resume Runbook | **READY** | SQL Pool Provisioning | Automation script ready in `Production-Cost-Approval-Matrix.md` |
| `ACT-03-01` | WS3: SSO | Workspace Administrator First-Time Browser SSO | **APPROVAL REQ** | Admin Portal Login | Requires interactive AAD admin login |
| `ACT-03-02` | WS3: SSO | Databricks Control Plane Org ID Binding Verification | **READY** | `ACT-03-01` | Verified via Databricks Account Console |
| `ACT-03-03` | WS3: SSO | Service Principal Workspace Admin Role Assignment | **READY** | `ACT-03-02` | SCIM / Groups API assignment |
| `ACT-04-01` | WS4: Databricks| Live Metadata Backup POC & Verification (6 categories) | **COMPLETED** | None | Verified in `reports/databricks_backup_*` |
| `ACT-04-02` | WS4: Databricks| ADLS Gen2 Metadata Bundle Upload Verification | **COMPLETED** | None | Verified in `dr-metadata-backups/` container |
| `ACT-04-03` | WS4: Databricks| Ephemeral Cluster Configuration (Standard_D4ds_v5) | **COMPLETED** | None | Validated in Job ID `671183375806660` |
| `ACT-04-04` | WS4: Databricks| Unpause 6-Hour Recurring Backup Schedule | **APPROVAL REQ** | `GATE-COST-04` | Execute `databricks jobs update` |
| `ACT-05-01` | WS5: Synapse | Validate-SynapseBackups.ps1 Multi-Scenario Testing | **COMPLETED** | None | 6 realistic mock scenarios verified PASS |
| `ACT-05-02` | WS5: Synapse | Azure Automation Runbook Managed Identity Configuration | **COMPLETED** | None | System-assigned identity RBAC verified |
| `ACT-05-03` | WS5: Synapse | Activate 8-Hour Synapse Backup Validation Schedule | **APPROVAL REQ** | `GATE-COST-05` | Execute `Set-AzAutomationSchedule -IsEnabled $true` |
| `ACT-06-01` | WS6: Monitor | Azure Monitor Action Groups (Teams + PagerDuty) IaC | **COMPLETED** | None | Verified in `infrastructure/monitoring/alerts.bicep` |
| `ACT-06-02` | WS6: Monitor | KQL Alert Rules & Metric Alert Rules Implementation | **COMPLETED** | None | Verified in `Azure-Monitor-DR-Guide.md` |
| `ACT-06-03` | WS6: Monitor | Deploy Action Groups & Alert Rules to East US RG | **READY** | `GATE-COST-06` | Run `az deployment group create` |
| `ACT-07-01` | WS7: Drill | Quarterly Tabletop Exercise Framework Codification | **COMPLETED** | None | Complete guide in `Quarterly-DR-Tabletop-Execution-Guide.md` |
| `ACT-07-02` | WS7: Drill | Schedule Q1 Tabletop Simulation with ICS Stakeholders | **READY** | Leadership Calendar | Operational calendar booking |

---

## 3. Step-by-Step Production Execution Runbook

### Phase 1: Regional Quota Resolution (Workstream 1)

#### Option 1: Microsoft Support Quota Request (East US / West US)
If continuing with the primary East US and West US architecture:
1. Open the Azure Portal: [Azure Support Center](https://portal.azure.com/#blade/Microsoft_Azure_Support/HelpAndSupportBlade/newsupportrequest).
2. Follow the exact copy-paste template provided in [Regional Quota Resolution Guide](file:///d:/DevOps/azure-data-platform-dr/docs/Regional-Quota-Resolution-Guide.md#4-azure-support-ticket-submission-guide).
3. Track ticket SLA (typical turnaround: 24 to 48 business hours).

#### Option 2: Zero-Block Fallback Deployment (East US 2 / Central US)
If Microsoft Support cannot grant quota immediately, deploy the pre-staged parameter files:
```powershell
# 1. Deploy Storage Accounts in East US 2 and Central US
New-AzResourceGroupDeployment `
  -ResourceGroupName "rg-dataplatform-prod-eastus2" `
  -TemplateFile "infrastructure/storage/storage.bicep" `
  -TemplateParameterFile "infrastructure/storage/storage.eastus2-centralus.parameters.json"

# 2. Deploy Synapse & Databricks Workspaces with Dedicated SQL Pool
New-AzResourceGroupDeployment `
  -ResourceGroupName "rg-dataplatform-prod-eastus2" `
  -TemplateFile "infrastructure/deployment/workspaces.bicep" `
  -TemplateParameterFile "infrastructure/deployment/workspaces.eastus2-centralus.parameters.json"
```

---

### Phase 2: Dedicated SQL Pool & FinOps Governance (Workstream 2)

#### 1. Confirm FinOps Approvals:
Verify that approvals `GATE-COST-01` through `GATE-COST-03` are logged in the enterprise change management system (ServiceNow / Jira).

#### 2. Provision Dedicated SQL Pool (Post Quota Resolution):
```powershell
New-AzResourceGroupDeployment `
  -ResourceGroupName "rg-dataplatform-prod-eastus" `
  -TemplateFile "infrastructure/deployment/workspaces.bicep" `
  -TemplateParameterFile "infrastructure/deployment/workspaces.prod.parameters.json"
```

#### 3. Enforce Auto-Pause Runbook:
Deploy the automated pause/resume runbook to enforce business-hours execution ($325.08/mo vs. $1,088.64/mo):
```powershell
# Verify pool status
$pool = Get-AzSynapseSqlPool -ResourceGroupName "rg-dataplatform-prod-eastus" `
    -WorkspaceName "syn-prod-eastus-01" -Name "syndw_prod_eastus"
Write-Host "Current Status: $($pool.Status)"

# Manually test pause
Suspend-AzSynapseSqlPool -ResourceGroupName "rg-dataplatform-prod-eastus" `
    -WorkspaceName "syn-prod-eastus-01" -Name "syndw_prod_eastus"
```

---

### Phase 3: Databricks Workspace Administrator SSO (Workstream 3)

1. **Launch Workspace via Browser:**
   - URL: `https://portal.azure.com/#@devopsmaster1outlook.onmicrosoft.com/resource/subscriptions/634797e9-e825-4199-b9c1-40fc24dc3400/resourceGroups/rg-dataplatform-prod-eastus/providers/Microsoft.Databricks/workspaces/adb-prod-eastus-01/overview`
   - Click **"Launch Workspace"**.
2. **Verify User Roles:**
   - In Databricks Workspace, open **Admin Settings** &rarr; **Identity and Access**.
   - Verify that your corporate Azure AD identity is listed with the `Admin` entitlement.
3. **Register Service Principal for Automated Automation:**
   - Add Service Principal `sp-dataplatform-dr` to the workspace admins.

---

### Phase 4: Databricks Backup Automation Activation (Workstream 4)

1. **Inspect Job Settings:**
   ```bash
   databricks jobs get --job-id 671183375806660
   ```
2. **Activate Recurring 6-Hour Schedule:**
   ```bash
   databricks jobs update --job-id 671183375806660 --json '{
     "new_settings": {
       "schedule": {
         "quartz_cron_expression": "0 0 */6 * * ?",
         "timezone_id": "UTC",
         "pause_status": "UNPAUSED"
       }
     }
   }'
   ```
3. **Verify Active Schedule:**
   ```bash
   databricks jobs get --job-id 671183375806660 | grep pause_status
   # Expected output: "pause_status": "UNPAUSED"
   ```

---

### Phase 5: Synapse Validation Automation Activation (Workstream 5)

1. **Verify Managed Identity Role Assignment:**
   ```powershell
   Get-AzRoleAssignment -ObjectId "68310ba0-25fc-4b47-ba24-00100d024647" `
       -ResourceGroupName "rg-dataplatform-prod-eastus"
   ```
2. **Enable 8-Hour Schedule:**
   ```powershell
   Set-AzAutomationSchedule `
       -ResourceGroupName "rg-dataplatform-prod-eastus" `
       -AutomationAccountName "aa-dataplatform-dr-eastus-01" `
       -Name "Schedule-Synapse-Backup-8hr" `
       -IsEnabled $true
   ```

---

### Phase 6: Azure Monitor Action Groups & Alerts (Workstream 6)

1. **Deploy Alerting Infrastructure:**
   ```bash
   az deployment group create \
     --resource-group "rg-dataplatform-prod-eastus" \
     --template-file "infrastructure/monitoring/alerts.bicep" \
     --parameters "infrastructure/monitoring/alerts.parameters.json"
   ```
2. **Send Synthetic Test Alert to Action Group:**
   ```bash
   az monitor action-group test-notifications create \
     --action-group "ag-dataplatform-dr-critical" \
     --resource-group "rg-dataplatform-prod-eastus" \
     --notification-type "Email"
   ```

---

### Phase 7: Quarterly DR Drill Scheduling (Workstream 7)

1. Convene the quarterly disaster recovery review team.
2. Distribute the [Quarterly DR Tabletop Execution Guide](file:///d:/DevOps/azure-data-platform-dr/docs/Quarterly-DR-Tabletop-Execution-Guide.md) to all participants.
3. Review the scenario timeline and assign primary and secondary Incident Command roles.

---

## 4. Verification & Validation Sign-Off

```
========================================================================================
                      PRODUCTION TRANSITION VERIFICATION SIGN-OFF
========================================================================================
Project Name:        Azure Synapse & Databricks Enterprise DR
Target Deployment:   East US (Primary) / West US (Secondary)
Active Subscription: 634797e9-e825-4199-b9c1-40fc24dc3400
========================================================================================

APPROVAL GATES CHECKLIST:
[ ] GATE-01: Azure Quota Approved (East US / West US or East US 2 / Central US)
[ ] GATE-02: FinOps Cost Model Approved ($325.08 - $1,088.64/mo with Auto-Pause)
[ ] GATE-03: Databricks Workspace Administrator SSO Initialized
[ ] GATE-04: Databricks 6-Hour Backup Job Unpaused & Verified
[ ] GATE-05: Synapse 8-Hour Validation Schedule Enabled & Verified
[ ] GATE-06: Azure Monitor Action Groups (Teams + PagerDuty) Deployed
[ ] GATE-07: Q1 Tabletop Drill Scheduled with Incident Command Team

SIGN-OFF APPROVALS:
----------------------------------------------------------------------------------------
Lead Cloud Architect:       ___________________________   Date: ________________________
Head of DevOps / SRE:       ___________________________   Date: ________________________
Enterprise FinOps Manager:  ___________________________   Date: ________________________
Chief Information Security: ___________________________   Date: ________________________
========================================================================================
```
