# Azure Synapse Dedicated SQL Pool DR Troubleshooting Guide

**Document ID:** `TSG-SYNAPSE-DR-001`  
**Classification:** Enterprise Disaster Recovery Operational Runbook  
**Target Systems:** Azure Synapse Analytics, Dedicated SQL Pools, Azure Automation, Azure Storage (ADLS Gen2)  
**Last Updated:** `2026-11-24`  

---

## 1. Operational Triage Quick-Reference

When an alert fires or a validation failure occurs in the Synapse DR pipeline, consult the triage matrix below:

| Alert / Error Symptom | Severity | Probable Root Cause | Immediate Action |
| :--- | :---: | :--- | :--- |
| **`SqlServerRegionDoesNotAllowProvisioning`** | High | Regional subscription quota restriction in East US. | Request Azure Quota exemption or deploy to alternate region. |
| **`Latest restore point age exceeds 10h`** | Critical | Dedicated SQL pool was paused or long ETL transaction blocked snapshot. | Resume pool, check active transactions, create manual restore point. |
| **`Retention buffer depleted (<3 points)`** | Medium | Newly created pool (<16h old) or manual purge. | Verify pool creation age; trigger manual restore point. |
| **`Geo-backup age exceeds 26h`** | High | GRS storage replication lag between East US & West US. | Check Azure Service Health; inspect `geoReplicationStats`. |
| **`AADSTS700016 / Managed Identity Error`** | High | Automation Account identity missing RBAC or token failure. | Verify `Reader` and `Synapse Viewer` role assignments. |
| **`Teams Webhook Delivery Failure (HTTP 500)`** | Low | Webhook URL rotated or Microsoft 365 connector retired. | Verify webhook endpoint in Key Vault; migrate to Workflows. |

---

## 2. Issue 1: Regional SQL Quota Constraint (`SqlServerRegionDoesNotAllowProvisioning`)

### Symptoms
When running Bicep/ARM deployment or `az synapse sql pool create`, the deployment fails with:
```text
ErrorCode: SqlServerRegionDoesNotAllowProvisioning
Message: Location 'eastus' is not accepting creation of new Windows Azure SQL Database servers for the subscription at this time.
```

### Root Cause
Certain Azure subscriptions have default regional quotas that restrict the creation of new logical SQL database servers in saturated regions (such as `eastus`) without explicit quota approval from Microsoft Azure Support.

### Resolution Workflow
1. **For CI/CD and Testing Pipelines:** Use `-MockMode $true` in [`scripts/synapse/Validate-SynapseBackups.ps1`](file:///d:/DevOps/azure-data-platform-dr/scripts/synapse/Validate-SynapseBackups.ps1) to validate all SLA rules, history retention, and alerting without provisioning billable compute.
2. **For Production Deployment:** Submit an Azure Support Ticket via Azure Portal:
   - **Issue type:** `Service and subscription limits (quotas)`
   - **Quota type:** `SQL Database / Synapse Dedicated SQL Pools`
   - **Resource:** `Dedicated SQL Pools (DW1000c)`
   - **Location:** `East US`
3. **Alternative Regional Pairing:** If quota expansion is unavailable in East US, update parameters to deploy the primary in `East US 2` paired with `Central US`.

---

## 3. Issue 2: Restore Point Lag Exceeds SLA Threshold (> 10 Hours)

### Symptoms
- The 8-hour validation runbook exits with code `1` (Status: `FAIL`).
- Teams alert received: `🚨 SYNAPSE BACKUP SLA VIOLATION: Latest restore point age (26.5h) exceeds maximum allowed delay (10h)`.

### Root Cause
1. **Dedicated SQL Pool Paused:** Azure Synapse automatic restore points **pause** while the Dedicated SQL Pool is in the `Paused` state to prevent billing. If the pool is paused for > 10 hours, the latest restore point will age beyond SLA.
2. **Long-Running Open Transaction:** A long-running transactional pipeline (e.g., massive uncommitted `INSERT` or `COPY INTO`) prevented the engine from quiescing the database snapshot.
3. **Azure Infrastructure Delay:** Azure platform backup service experienced transient snapshot queuing.

### Resolution Steps
1. **Inspect Pool State:**
   ```powershell
   az synapse sql pool show `
     --name sqldw_prod `
     --workspace-name syn-prod-eastus-01 `
     --resource-group rg-dataplatform-prod-eastus `
     --query "{Status:status, Sku:sku.name}" -o table
   ```
2. **If Pool is Paused:**
   If the pool was intentionally paused for cost savings outside business hours, document the pause window in the operational exception register. If unpaused, resume the pool:
   ```powershell
   az synapse sql pool resume `
     --name sqldw_prod `
     --workspace-name syn-prod-eastus-01 `
     --resource-group rg-dataplatform-prod-eastus
   ```
3. **Check for Blocking Transactions:**
   Connect via SSMS or Azure Data Studio and query:
   ```sql
   SELECT request_id, session_id, status, submit_time, command
   FROM sys.dm_pdw_exec_requests
   WHERE status IN ('Running', 'Suspended')
   ORDER BY submit_time ASC;
   ```
4. **Trigger an Immediate Manual Restore Point:**
   ```powershell
   $rpName = "Manual-Recovery-Point-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
   az synapse sql pool restore-point create `
     --name $rpName `
     --sql-pool-name sqldw_prod `
     --workspace-name syn-prod-eastus-01 `
     --resource-group rg-dataplatform-prod-eastus
   ```
5. **Re-run Backup Validation:**
   ```powershell
   powershell -File scripts/synapse/Validate-SynapseBackups.ps1
   ```

---

## 4. Issue 3: Missing Restore Points (< 3 Retained)

### Symptoms
- Script outputs: `[WARN] Fewer than 3 restore points retained (1). Warning on retention buffer.`
- Status flags `FAIL` due to depleted rollback buffer.

### Root Cause
- The Dedicated SQL Pool was provisioned less than 16 hours ago, so only 1 or 2 automatic snapshots have been taken so far.
- Alternatively, the pool was dropped and restored from backup.

### Resolution Steps
1. **Check Pool Age:**
   ```powershell
   $createTime = az synapse sql pool show `
     --name sqldw_prod `
     --workspace-name syn-prod-eastus-01 `
     --resource-group rg-dataplatform-prod-eastus `
     --query creationDate -o tsv
   Write-Host "Pool was created at: $createTime"
   ```
2. **Seed Additional Restore Points:**
   If the pool is newly created, manually create 2 user restore points to populate the retention buffer:
   ```powershell
   az synapse sql pool restore-point create --name "Baseline-RP-01" --sql-pool-name sqldw_prod --workspace-name syn-prod-eastus-01 --resource-group rg-dataplatform-prod-eastus
   az synapse sql pool restore-point create --name "Baseline-RP-02" --sql-pool-name sqldw_prod --workspace-name syn-prod-eastus-01 --resource-group rg-dataplatform-prod-eastus
   ```

---

## 5. Issue 4: Geo-Backup Replication Delay (> 26 Hours)

### Symptoms
- Script outputs: `Geo-backup snapshot age (28.4h) exceeds paired-region replication SLA (26h)`.

### Root Cause
Azure Synapse automatically takes a geo-replicated backup of each Dedicated SQL Pool once every 24 hours to the paired secondary region (`westus`). If cross-region replication bandwidth or storage backpressure delays the sync, the age will exceed the 26-hour threshold (24h + 2h grace buffer).

### Resolution Steps
1. **Check Azure Service Health for Cross-Region Connectivity:**
   ```powershell
   az health event list --query "[?impactedServices[?service=='Azure Synapse Analytics']]" -o table
   ```
2. **Check ADLS Gen2 Geo-Replication Stats:**
   ```powershell
   az storage account show `
     --name stgdataplatformeastus `
     --resource-group rg-dataplatform-prod-eastus `
     --query "geoReplicationStats" -o json
   ```
   Verify that `status` is `Live` and `lastSyncTime` is within SLA.

---

## 6. Issue 5: Managed Identity & Authentication Failures

### Symptoms
- Runbook fails with: `Connect-AzAccount -Identity : Managed Identity authentication failed.`
- Or Azure CLI returns: `AuthorizationFailed: The client does not have authorization to perform action 'Microsoft.Synapse/workspaces/sqlPools/read'`.

### Resolution Steps
1. **Confirm System-Assigned Managed Identity is Enabled:**
   ```powershell
   az automation account show `
     --name aa-dataplatform-dr-eastus-01 `
     --resource-group rg-dataplatform-prod-eastus `
     --query "identity" -o json
   ```
2. **Verify Required RBAC Role Assignments:**
   ```powershell
   $principalId = $(az automation account show --name aa-dataplatform-dr-eastus-01 --resource-group rg-dataplatform-prod-eastus --query identity.principalId -o tsv)
   az role assignment list --assignee $principalId --all -o table
   ```
   Ensure both **`Reader`** on `rg-dataplatform-prod-eastus` and **`Synapse Viewer`** on `syn-prod-eastus-01` are present.

---

## 7. Issue 6: Teams Webhook Delivery Failure (HTTP 500)

### Symptoms
- Script outputs: `[ERROR] Failed to dispatch Teams webhook: The remote server returned an error: (500) Internal Server Error.`

### Root Cause
- Incoming Webhook connector was disabled or migrated in the Microsoft Teams channel.
- Microsoft is retiring legacy Office 365 Connectors in favor of Power Automate "Workflows" webhook URLs.

### Resolution Steps
1. Open Microsoft Teams &rarr; Target Channel (`Disaster-Recovery-Alerts`).
2. Add App &rarr; Search **Workflows** &rarr; Select "Post to a channel when a webhook request is received".
3. Copy the new workflow URL.
4. Update the Azure Key Vault secret:
   ```powershell
   az keyvault secret set `
     --vault-name kv-dataplatform-prod-eastus `
     --name TeamsWebhookUrl `
     --value "<NEW_WORKFLOW_URL>"
   ```

---

## 8. Summary of Disaster Recovery Key Contacts

| Role | Responsibility | Contact Channel |
| :--- | :--- | :--- |
| **Lead Cloud Architect** | Architectural authority and SLA approvals | Teams: `#dr-architecture` |
| **Data Platform On-Call** | SQL Pool pause/resume & snapshot execution | PagerDuty / Teams: `#dataplatform-oncall` |
| **Azure DevOps Lead** | Automation Runbook & CI/CD pipeline management | Teams: `#devops-dr` |
| **Database Administrator** | SSMS session kill & ETL transaction triage | Teams: `#dba-support` |
