# Enterprise Disaster Recovery Failback Runbook
## Azure Data Platform: Returning Operations from West US to East US

**Document ID:** `RBK-DATA-FAILBACK-001`  
**Classification:** Enterprise Confidential / Operational Runbook  
**Primary Region (Restored):** Azure East US  
**Secondary Region (Active DR):** Azure West US  
**Target Failback Maintenance Window:** $\le$ 2.0 Hours  
**Authorized Roles:** Incident Commander, Lead Cloud Architect, DataOps Lead, DBA Lead  

---

## 1. Executive Summary & Failback Principles

A failback is a planned, controlled operation executed after the primary Azure region (**East US**) has fully recovered from a disaster, stabilized, and been certified for production workloads.

Unlike an emergency failover (which prioritizes rapid service restoration), **failback prioritizes zero data loss and transactional data reconciliation**.

```mermaid
flowchart TD
    A["East US Outage Resolved &<br/>Stable for >= 24 Hours"] --> B["Convene Incident Team &<br/>Authorize Planned Maintenance Window"]
    B --> C["Step 1: Quiesce Ingestion Pipelines<br/>(Pause Synapse & Databricks in West US)"]
    C --> D["Step 2: Storage Data Reconciliation<br/>(AzCopy / Delta DEEP CLONE West -> East)"]
    D --> E["Step 3: Synapse Dedicated SQL Pool Sync<br/>(Replay / Seed Database in East US)"]
    E --> F["Step 4: Execute DR Validation Suite<br/>(run_dr_validation.py on East US)"]
    F --> G["Step 5: DNS & APIM Traffic Cutover<br/>(Switch Ingestion Endpoints to East US)"]
    G --> H["Step 6: Resume Orchestration Pipelines<br/>(Activate Triggers in East US)"]
    H --> I["Step 7: Re-establish DR Standby<br/>(Reconfigure West US as Secondary LRS)"]
```

---

## 2. Pre-Requisites & Go/No-Go Decision Gates

Before commencing failback, all four **Failback Decision Gates** must be signed off by the Incident Commander:

| Gate ID | Verification Criterion | Validation Command / Evidence | Sign-Off Role |
| :---: | :--- | :--- | :--- |
| **GATE-01** | **Primary Region Soak Period:** East US has had zero platform incidents for &ge; 24 consecutive hours. | `az health event list --query "[?impactedServices[?service=='Azure Synapse Analytics'] && status=='Active']"` | Lead Cloud Architect |
| **GATE-02** | **Secondary Storage Integrity:** West US ADLS Gen2 storage accounts and delta tables are healthy. | `az storage blob list --container-name business-gold --account-name stgdataplatformwestus` | Storage Admin |
| **GATE-03** | **Business Maintenance Window Approved:** 2-hour low-traffic maintenance window scheduled and broadcast to stakeholders. | Change Management Ticket (CAB Approved) | Operations Lead |
| **GATE-04** | **Rollback Strategy Ready:** Clear abort criteria and rollback commands prepared in case failback stalls. | Operational Runbook Section 6 | Incident Commander |

---

## 3. Step-by-Step Failback Execution Procedure

### Phase 1: Quiesce Workloads in Secondary Region (West US)
**Goal:** Prevent in-flight transactional writes from occurring during data reconciliation.

1. **Pause Synapse Orchestration Triggers in West US:**
   ```powershell
   $triggers = az synapse trigger list --workspace-name syn-dr-westus-01 -o json | ConvertFrom-Json
   foreach ($t in $triggers) {
       Write-Host "Stopping trigger: $($t.name)..."
       az synapse trigger stop --workspace-name syn-dr-westus-01 --name $t.name
   }
   ```
2. **Pause Databricks Production Workflows:**
   ```bash
   python scripts/databricks/deploy_backup_job.py --workspace "https://adb-dr-westus-01.azuredatabricks.net" --pause-all
   ```
3. **Quiesce Dedicated SQL Pool (`sqldw_dr`):**
   Ensure all active transactions have committed:
   ```sql
   SELECT request_id, session_id, status, command 
   FROM sys.dm_pdw_exec_requests 
   WHERE status = 'Running';
   ```

---

### Phase 2: Data Reconciliation (Delta Lake & ADLS Gen2)
**Goal:** Synchronize data written to West US during the outage back to East US.

1. **Delta Lake Table Deep Clone (West US &rarr; East US):**
   Execute incremental clone in Databricks to replicate delta commits:
   ```sql
   CREATE OR REPLACE TABLE corporate_dw.gold.dim_customer
   DEEP CLONE delta.`abfss://business-gold@stgdataplatformwestus.dfs.core.windows.net/dim_customer`;

   CREATE OR REPLACE TABLE corporate_dw.gold.fact_daily_orders
   DEEP CLONE delta.`abfss://business-gold@stgdataplatformwestus.dfs.core.windows.net/fact_daily_orders`;
   ```
2. **Synchronize Metadata and Unstructured Files via AzCopy:**
   ```bash
   azcopy sync \
     "https://stgdataplatformwestus.blob.core.windows.net/dr-metadata-backups?<SAS_TOKEN>" \
     "https://stgdataplatformeastus.blob.core.windows.net/dr-metadata-backups?<SAS_TOKEN>" \
     --recursive
   ```

---

### Phase 3: Synapse Dedicated SQL Pool Restoration in East US
**Goal:** Re-establish the primary analytical warehouse in East US with latest reconciled data.

1. **Create / Restore Dedicated SQL Pool in `syn-prod-eastus-01`:**
   ```powershell
   az synapse sql pool create `
     --workspace-name syn-prod-eastus-01 `
     --name sqldw_prod `
     --resource-group rg-dataplatform-prod-eastus `
     --sku DW1000c
   ```
2. **Replay Delta Lake Gold Marts into SQL Pool:**
   Execute Synapse pipeline `PL_Load_Gold_Marts_to_Synapse` in `syn-prod-eastus-01` to ingest reconciled Delta tables.

---

### Phase 4: Automated DR Testing & Pre-Cutover Validation
**Goal:** Formally verify schema, row counts, and financial canary metrics before directing traffic.

Execute the automated DR validator against East US:
```bash
python scripts/dr-tests/run_dr_validation.py \
  --target-pool sqldw_prod \
  --report-path reports/failback_validation_report.json
```
**Decision Check:** All validation steps must report **PASS**. If discrepancies exist, halt cutover immediately.

---

### Phase 5: Traffic Cutover (APIM & DNS Re-routing)
**Goal:** Direct application ingestion and BI reporting traffic back to East US endpoints.

1. **Update Azure API Management / Application Endpoints:**
   Switch backend target from `syn-dr-westus-01` back to `syn-prod-eastus-01`.
2. **Re-activate Synapse Orchestration Triggers in East US:**
   ```powershell
   $triggers = az synapse trigger list --workspace-name syn-prod-eastus-01 -o json | ConvertFrom-Json
   foreach ($t in $triggers) {
       Write-Host "Starting trigger: $($t.name)..."
       az synapse trigger start --workspace-name syn-prod-eastus-01 --name $t.name
   }
   ```
3. **Resume Databricks Production Workflows in East US:**
   Unpause production schedules in `adb-prod-eastus-01`.

---

### Phase 6: Post-Failback Standby Restoration
**Goal:** Return West US to warm standby status for future disaster recovery readiness.

1. **Pause or Delete Temporary Dedicated SQL Pool in West US:**
   ```powershell
   az synapse sql pool pause `
     --workspace-name syn-dr-westus-01 `
     --name sqldw_prod `
     --resource-group rg-dataplatform-dr-westus
   ```
2. **Re-establish Storage Geo-Replication (RA-GRS):**
   Reconfigure `stgdataplatformeastus` to replicate asynchronously back to West US.
3. **Run 8-Hour Backup Validation:**
   ```powershell
   powershell -File scripts/synapse/Validate-SynapseBackups.ps1
   ```

---

## 4. Rollback Plan (Aborting Failback)

If data reconciliation fails, validation errors occur, or East US shows renewed instability during the maintenance window:
1. **Immediately Halt Failback:** Do NOT switch DNS or API Management back to East US.
2. **Resume West US Triggers:** Re-start all paused triggers in `syn-dr-westus-01` and `adb-dr-westus-01`.
3. **Broadcast Abort Notification:** Notify the War Room via Teams:
   > **War Room Broadcast:** Planned failback to East US has been aborted due to validation discrepancy. Operations remain active and healthy in West US (DR). Next review in 24 hours.
4. **Log Incident RCA Ticket:** Capture logs in `law-dataplatform-prod-eastus` for root cause investigation.
