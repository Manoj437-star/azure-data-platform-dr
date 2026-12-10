# Databricks Metadata Backup Automation & Operational Scheduling Guide

**Document ID:** `DOC-DATABRICKS-AUTO-001`  
**Schedule Frequency:** Every 6 Hours (`0 0 */6 * * ?` UTC)  
**Target RPO:** 6 Hours (Max metadata loss in catastrophic outage)  
**Target RTO:** 1 Hour (Automated replay of metadata into Secondary Region)  
**Configuration File:** [`config/databricks-metadata-backup-job.json`](file:///d:/DevOps/azure-data-platform-dr/config/databricks-metadata-backup-job.json)  
**Azure DevOps Pipeline:** `pipelines/databricks-metadata-sync.yml` (YAML definition documented in Section 4.2)  

---

## 1. Automation Architecture Overview

To ensure continuous Disaster Recovery readiness, Databricks metadata—including Unity Catalog schemas, Delta Lake table definitions, cluster policies, and workflow DAGs—must be backed up automatically every 6 hours and synchronized to geo-redundant ADLS Gen2 storage.

The automation architecture supports two enterprise execution models:

```mermaid
flowchart TD
    subgraph Trigger ["Automation Triggers"]
        A["Databricks Quartz Cron (0 0 */6 * * ?)"]
        B["Azure DevOps Pipeline Schedule (0 */6 * * *)"]
    end

    subgraph JobDAG ["Multi-Task Workflow DAG"]
        C["Task 1: export_databricks_metadata"]
        D["Task 2: validate_restore_readiness"]
        E["Task 3: dispatch_dr_telemetry"]
        C --> D
        D --> E
    end

    subgraph Storage ["Cloud DR Persistence"]
        F["ADLS Gen2 Primary: stgdataplatformeastus"]
        G["ADLS Gen2 Secondary: stgdataplatformwestus (RA-GRS)"]
        H["Azure Log Analytics: AzureDataPlatformDR_CL"]
        I["Microsoft Teams Webhook / Email Alerts"]
    end

    A --> C
    B --> C
    C --> F
    F -.->|Azure Geo-Replication| G
    D --> H
    E --> H
    C -.->|On Failure| I
    D -.->|On Failure| I
```

---

## 2. Databricks Multi-Task Job Specification

The native Databricks workflow is defined in [`config/databricks-metadata-backup-job.json`](file:///d:/DevOps/azure-data-platform-dr/config/databricks-metadata-backup-job.json). It executes as a 3-stage directed acyclic graph (DAG):

### 2.1 Task Breakdown

1. **Task 1: `export_databricks_metadata`**
   - **Script:** [`scripts/databricks/export_metadata.py`](file:///d:/DevOps/azure-data-platform-dr/scripts/databricks/export_metadata.py)
   - **Action:** Connects to Databricks REST API, extracts Unity Catalog catalogs, schemas, tables, permissions, cluster policies, and jobs. Generates local JSON artifacts and uploads to `stgdataplatformeastus/dr-metadata-backups`.
   - **Timeout:** 1,800 seconds (30 mins).
   - **Retry Policy:** 2 retries with 60-second backoff.

2. **Task 2: `validate_restore_readiness`**
   - **Script:** [`scripts/databricks/validate_restore_readiness.py`](file:///d:/DevOps/azure-data-platform-dr/scripts/databricks/validate_restore_readiness.py)
   - **Action:** Performs schema, key, and URI remapping validation on the freshly generated backup package. Ensures the backup can be successfully restored into `westus` before promoting it as latest.
   - **Timeout:** 600 seconds (10 mins).
   - **Retry Policy:** 1 retry.

3. **Task 3: `dispatch_dr_telemetry`**
   - **Script:** `scripts/monitoring/emit_log_analytics_heartbeat.py`
   - **Action:** Emits structured JSON execution telemetry to Azure Log Analytics table `AzureDataPlatformDR_CL` for compliance tracking and alerting.
   - **Timeout:** 300 seconds (5 mins).

### 2.2 Cost-Optimized Ephemeral Compute Specification
To minimize Azure compute charges, the workflow uses an ephemeral single-node job cluster:
- **Node Type:** `Standard_D4ds_v5` (4 vCPUs, 16 GB RAM).
- **Cluster Mode:** `singleNode` (`spark.master: local[*]`).
- **Autotermination:** 10 minutes (terminates immediately upon task completion).
- **Workers:** 0 (Driver-only execution; zero worker node charges).

---

## 3. Security, Authentication & Key Vault Integration

The automation executes under least-privilege service principal authentication:

### 3.1 Microsoft Entra ID Service Principal Configuration
- **Application Name:** `sp-dataplatform-dr-automation`
- **Assigned Roles:**
  - `Storage Blob Data Contributor` on `stgdataplatformeastus` and `stgdataplatformwestus`.
  - `Databricks Admin` or scoped `Workspace Access` on `adb-prod-eastus-01`.

### 3.2 Databricks Secret Scope Integration
Store credentials securely in Azure Key Vault (`kv-dataplatform-prod-01`) and mount via an Azure Databricks Secret Scope:
```bash
# Create Key Vault-backed secret scope
databricks secrets create-scope \
  --scope db-secret-scope \
  --scope-backend-type AZURE_KEYVAULT \
  --resource-id "/subscriptions/634797e9-e825-4199-b9c1-40fc24dc3400/resourceGroups/rg-dataplatform-prod-eastus/providers/Microsoft.KeyVault/vaults/kv-dataplatform-prod-01" \
  --dns-name "https://kv-dataplatform-prod-01.vault.azure.net/"
```

In the export script, credentials are read seamlessly via environment variables or secret scope resolution (`dbutils.secrets.get()`).

---

## 4. Deployment Instructions (When Approved)

> [!NOTE]
> Do NOT create or execute this job until the workspace initial administrator Single Sign-On (SSO) login has been performed in the Azure Portal.

### Option A: Deploy via Databricks CLI
```bash
# Verify authentication
databricks auth describe --host https://adb-7405607615321980.0.azuredatabricks.net

# Deploy the 6-hour recurring workflow
databricks jobs create --json-file config/databricks-metadata-backup-job.json
```

### Option B: Deploy via Azure DevOps CI/CD
The production transition architecture defines the pipeline specification `pipelines/databricks-metadata-sync.yml` with scheduled cron triggers:
```yaml
schedules:
  - cron: "0 */6 * * *"
    displayName: "Every 6 Hours DR Metadata Sync"
    branches:
      include:
        - main
    always: true
```

---

## 5. Cost Estimation for 6-Hour Automation

| Resource / Activity | Units / Consumption | Unit Rate | Monthly Cost (USD) |
| :--- | :--- | :--- | :--- |
| **VM Compute (`Standard_D4ds_v5`)** | 122 runs &times; 3 mins = 6.1 hours/month | $0.196 / hour | **$1.20** |
| **Databricks DBUs (Jobs Compute)** | 6.1 hours &times; 0.75 DBU/hr = 4.58 DBUs | $0.40 / DBU | **$1.83** |
| **Storage API Transactions** | ~1,000 write operations / month | $0.05 / 10K writes | **$0.01** |
| **ADLS Gen2 Storage Consumption** | ~50 MB compressed metadata / month | $0.02 / GB | **<$0.01** |
| **Total Estimated Monthly Cost** | | | **~$3.04 / month** |

> [!TIP]
> Executing metadata extraction via ephemeral single-node job clusters costs less than \$3.50 per month, delivering enterprise-grade DR compliance with minimal cloud spend.

---

## 6. Operational Monitoring & Runbooks

### 6.1 Health Monitoring
- **Log Analytics Query:** Monitor heartbeat freshness in Log Analytics:
  ```kusto
  AzureDataPlatformDR_CL
  | where Component_s == "DatabricksMetadataSync"
  | where TimeGenerated > ago(12h)
  | order by TimeGenerated desc
  ```
- **SLA Breach Alert:** Triggers if no successful metadata backup has occurred within the past 8 hours.

### 6.2 Operational Troubleshooting Runbook
1. **Error: `Did not find workspace with specified org ID`:**
   - *Cause:* Workspace was deployed via ARM but has not completed initial admin SSO setup.
   - *Fix:* Click "Launch Workspace" in Azure Portal and authenticate once.
2. **Error: `Storage Account Access Denied`:**
   - *Cause:* Service principal lacks `Storage Blob Data Contributor` on target ADLS Gen2 account.
   - *Fix:* Assign role at the storage account or container scope in IAM.
3. **Error: `METASTORE_DOES_NOT_EXIST`:**
   - *Cause:* Unity Catalog metastore is not linked to the workspace.
   - *Fix:* Workspace operates in standard Hive metastore mode; export script captures workspace baseline and proceeds.
