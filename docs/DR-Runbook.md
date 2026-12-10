# Enterprise Disaster Recovery (DR) Runbook
## Azure Synapse Analytics & Azure Databricks Multi-Region Failover

- **Primary Region:** Azure East US
- **Secondary (DR) Region:** Azure West US
- **Document Version:** 1.0.0
- **Classification:** Enterprise Confidential / Operational Runbook
- **Estimated RTO:** 4.0 Hours (240 Minutes)
- **Target RPO:** Delta Lake $\le$ 15m; Synapse Dedicated SQL $\le$ 8 - 24h; Unity Catalog $\le$ 6h

---

## 1. DR Activation Criteria & Incident Assessment

Disaster Recovery activation is a significant operational decision. The primary region outage must be triaged against clear severity thresholds.

### 1.1 Activation Criteria (When to Declare DR)
DR failover to West US must be declared when **any** of the following conditions are met:
1. **Azure Regional Outage:** Microsoft Azure Service Health declares a major outage in East US affecting Storage, Synapse, or Databricks with estimated time to resolution (ETR) $> 2$ hours.
2. **Unrecoverable Infrastructure Corruption:** Catastrophic corruption, ransomware, or regional network isolation exceeding 2 hours.
3. **Executive Mandate:** Chief Information Security Officer (CISO) or Head of Enterprise Architecture issues an emergency cutover order.

### 1.2 Incident Assessment Checklist
- [ ] Verify Azure Service Health Status via Azure Portal or Azure CLI:
  ```bash
  az rest --method get --uri "https://management.azure.com/subscriptions/{subId}/providers/Microsoft.ResourceHealth/events?api-version=2022-10-01"
  ```
- [ ] Confirm outage scope across East US services (ADLS Gen2, Synapse, Databricks).
- [ ] Evaluate latest backup timestamp via `Validate-SynapseBackups.ps1` to calculate actual data loss exposure (RPO gap).
- [ ] Convene Emergency Incident Response Team (Incident Commander, Lead Architect, DataOps Lead, Storage Admin, Network Lead).

---

## 2. Stakeholder Communication & War Room Protocol

1. **War Room Activation:** Launch dedicated Microsoft Teams Incident Bridge (`#bridge-dataplatform-dr`).
2. **Initial Alert Broadcast:** Trigger automated webhook to Teams operations channel:
   ```powershell
   .\scripts\synapse\Validate-SynapseBackups.ps1 -TeamsWebhookUrl $env:TEAMS_WEBHOOK_URL
   ```
3. **Executive Status Communication Template:**
   > **Incident Status:** P1 Critical - Azure East US Regional Outage  
   > **Action:** DR Failover to West US Initiated  
   > **Estimated RTO:** 4 Hours  
   > **Business Impact:** Primary analytics pipelines paused; data warehouse being restored in West US. Next update in 30 minutes.

---

## 3. Step-by-Step Failover Procedure (RTO Timeline: 240 Minutes)

### Phase 1: Storage Account Failover (Minutes 00:00 - 00:30)
Because ADLS Gen2 is configured as `Standard_RAGRS`, failover must be initiated to convert the secondary replica in West US to primary read-write storage.

1. Verify last sync time of secondary storage account:
   ```bash
   az storage account show \
     --name stgdataplatformeastus \
     --resource-group rg-dataplatform-prod-eastus \
     --query "geoReplicationStats"
   ```
2. Initiate customer-managed storage account failover to West US:
   ```bash
   az storage account failover \
     --name stgdataplatformeastus \
     --resource-group rg-dataplatform-prod-eastus \
     --yes
   ```
   *Note: After failover, the West US endpoint becomes read-write primary. Post-failover replication mode automatically changes to LRS.*

---

### Phase 2: Azure Synapse Dedicated SQL Pool Geo-Restore (Minutes 00:30 - 02:00)
Restore the latest geo-replicated recovery point of `sqldw_prod` into the secondary Synapse workspace `syn-dr-westus-01`.

1. Discover available recoverable databases and recovery points:
   ```bash
   az synapse sql pool list-deleted \
     --workspace-name syn-prod-eastus-01 \
     --resource-group rg-dataplatform-prod-eastus
   ```
2. Execute Geo-Restore into secondary workspace:
   ```bash
   az synapse sql pool create \
     --workspace-name syn-dr-westus-01 \
     --name sqldw_prod \
     --resource-group rg-dataplatform-dr-westus \
     --performance-level DW1000c \
     --as-sub-resource \
     --source-database-id "/subscriptions/{subId}/resourceGroups/rg-dataplatform-prod-eastus/providers/Microsoft.Synapse/workspaces/syn-prod-eastus-01/sqlPools/sqldw_prod"
   ```
3. Monitor restore completion:
   ```bash
   az synapse sql pool show \
     --workspace-name syn-dr-westus-01 \
     --name sqldw_prod \
     --resource-group rg-dataplatform-dr-westus \
     --query "status"
   ```
   *Target state: `Online`.*

---

### Phase 3: Databricks Unity Catalog Metadata & Compute Failover (Minutes 00:45 - 02:15)
Replay Unity Catalog governance structures, permissions, cluster policies, and multi-task jobs into the West US Databricks workspace.

1. Fetch latest metadata export bundle from secondary storage:
   ```bash
   az storage blob download \
     --account-name stgdataplatformwestus \
     --container-name dr-metadata-backups \
     --name databricks/unity-catalog/databricks_metadata_export_latest.json \
     --file /tmp/databricks_metadata_export_latest.json \
     --auth-mode login
   ```
2. Replay cluster policies into West US workspace:
   ```python
   # Script reads policies from JSON and executes Databricks REST API POST /api/2.0/policies/clusters/create
   ```
3. Re-create Unity Catalog external catalog and schema definitions pointing to West US storage:
   ```sql
   CREATE CATALOG IF NOT EXISTS corporate_dw;
   CREATE SCHEMA IF NOT EXISTS corporate_dw.gold;
   CREATE TABLE IF NOT EXISTS corporate_dw.gold.fact_daily_orders
   USING DELTA
   LOCATION 'abfss://business-gold@stgdataplatformwestus.dfs.core.windows.net/corporate_dw/gold/fact_daily_orders';
   ```
4. Re-apply permission grants:
   ```sql
   GRANT SELECT, USE_CATALOG, USE_SCHEMA ON TABLE corporate_dw.gold.fact_daily_orders TO `aad-group-bi-analysts`;
   GRANT ALL PRIVILEGES ON CATALOG corporate_dw TO `aad-group-data-platform-admins`;
   ```

---

### Phase 4: Synapse Pipelines & Triggers Activation (Minutes 02:00 - 02:30)
Trigger Azure DevOps Release Pipeline `synapse-pipeline-deploy.yml`:
1. Navigate to Azure DevOps Pipelines -> `synapse-pipeline-deploy`.
2. Click **Run Pipeline** with parameters:
   - `targetWorkspaceName`: `syn-dr-westus-01`
   - `targetResourceGroup`: `rg-dataplatform-dr-westus`
   - `deploymentReason`: `Actual-Disaster-Declaration`
   - `pauseTriggersInStandby`: `false` (Activates triggers in West US)
3. Pipeline automatically re-parameterizes linked services to point to `stgdataplatformwestus` and `kv-dr-westus-01`.

---

### Phase 5: Automated DR Testing & Data Integrity Validation (Minutes 02:30 - 03:15)
Run the automated DR validation test suite to confirm operational readiness:
```bash
python scripts/dr-tests/run_dr_validation.py \
  --target-pool sqldw_prod \
  --report-path reports/dr_cutover_validation_report.json
```
**Acceptance Criteria for Go-Live:**
- Restore Phase: `Succeeded`
- Schema Validation: `PASS` (100% column and index match)
- Data Integrity: `PASS` (Row variance $\le 0.05\%$, financial checksum match)
- Unity Catalog Readiness: `PASS`
- Exit Code: `0`

---

### Phase 6: Traffic Rerouting & DNS Cutover (Minutes 03:15 - 03:45)
Reroute enterprise consumption layers to West US:
1. **Azure API Management (APIM):**
   Update backend service URL from `syn-prod-eastus-01.sql.azuresynapse.net` to `syn-dr-westus-01.sql.azuresynapse.net`.
2. **Private Endpoint DNS:**
   Update Private DNS Zone `privatelink.sql.azuresynapse.net` CNAME / A records to resolve to West US private IP.
3. **Power BI Gateways:**
   Switch Power BI semantic model data source connection strings to the secondary workspace endpoint.

---

### Phase 7: Production Release & Notification (Minutes 03:45 - 04:00)
1. Incident Commander confirms all smoke tests pass.
2. Release announcement sent to stakeholders:
   > **Data Platform DR Failover Completed.** West US region is active and healthy. Total elapsed time: 3 hours 45 minutes. System is fully operational.

---

## 4. Failback Procedure (Restoring Primary Region East US)

Once Microsoft confirms East US is stable and healthy for at least 24 hours:

```mermaid
flowchart TD
    E1["East US Region Declared Stable (24h soak)"] --> E2["Schedule Planned Maintenance Window"]
    E2 --> E3["Pause Ingestion Pipelines in West US"]
    E3 --> E4["Reverse Storage Replication (West US -> East US)"]
    E4 --> E5["Re-sync Delta Lake Tables via Deep Clone"]
    E5 --> E6["Create Synapse Dedicated SQL Pool in East US"]
    E6 --> E7["Run Automated DR Validation in East US"]
    E7 --> E8["Reroute APIM / DNS Traffic Back to East US"]
    E8 --> E9["Resume Active Triggers in East US"]
    E9 --> E10["Return West US to Standby / Warm DR State"]
```

### Detailed Failback Steps:
1. **Planned Maintenance Window:** Announce a 2-hour maintenance window during off-peak hours.
2. **Quiesce Ingestion:** Stop active triggers in `syn-dr-westus-01` to prevent in-flight writes.
3. **Storage Account Re-sync:** Configure replication back from West US to East US using AzCopy or Azure Storage Data Movement:
   ```bash
   azcopy sync "https://stgdataplatformwestus.blob.core.windows.net/business-gold?<SAS>" "https://stgdataplatformeastus.blob.core.windows.net/business-gold?<SAS>" --recursive
   ```
4. **Delta Lake Sync:** Run Delta `DEEP CLONE` to reconcile transaction log state.
5. **Redeploy to East US:** Trigger CI/CD release to `syn-prod-eastus-01`.
6. **DNS Cutover:** Revert APIM backend endpoints and DNS entries to East US.

---

## 5. Rollback Steps (Aborting an In-Progress Failover)

If the failover process encounters an unresolvable blocker before DNS cutover:
1. **Cease Execution:** Terminate running restore jobs in West US.
2. **Re-evaluate East US:** If East US recovered during the triage, verify data state in primary pool.
3. **Delete Test Artifacts:** Tear down temporary restored pools in West US to avoid unnecessary DWU costs:
   ```bash
   az synapse sql pool delete --workspace-name syn-dr-westus-01 --name sqldw_prod --yes
   ```
4. **Notify War Room:** Broadcast abort notification and resume primary monitoring.

---

## 6. Troubleshooting Guide

| Issue | Root Cause | Remediation Step |
| :--- | :--- | :--- |
| **Geo-restore fails with `ResourceNotFound`** | Geo-backup snapshot not yet replicated or older than retention. | Query `az synapse sql pool list-deleted` to retrieve exact recovery point resource ID. |
| **ADLS Gen2 Storage failover rejected** | Account replication is currently active or account is locked. | Check replication health via Azure CLI. Remove resource locks before re-attempting. |
| **Unity Catalog schema query returns 403 Forbidden** | Entra ID group permissions not mapped in secondary metastore. | Execute Databricks SCIM sync to ensure user and group identities exist in target metastore. |
| **Synapse Pipeline fails with `LinkedServiceError`** | Key Vault secret names or URLs still point to East US. | Ensure `synapse-pipeline-deploy.yml` parameterization step ran and secondary Key Vault is populated. |
| **Row count mismatch in validation framework** | Incomplete transactional sync during crash cutover. | Run Delta `VACUUM` check and query Delta time-travel `AS OF` the last verified transaction timestamp. |
