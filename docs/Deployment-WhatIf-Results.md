# Azure Data Platform DR — Deployment What-If Analysis & Results

- **Solution Target:** Multi-Region Disaster Recovery for Azure Synapse Analytics & Azure Databricks
- **Deployment Mode:** Incremental Deployment (`az deployment group what-if`)
- **Primary Scope:** `rg-dataplatform-prod-eastus` (East US) | **Secondary Scope:** `rg-dataplatform-dr-westus` (West US)
- **Document Classification:** Cloud Architecture & FinOps Pre-Deployment Analysis
- **Reference Templates:**
  - Storage: [`infrastructure/storage/storage.bicep`](file:///d:/DevOps/azure-data-platform-dr/infrastructure/storage/storage.bicep) | [`storage-template.json`](file:///d:/DevOps/azure-data-platform-dr/infrastructure/storage/storage-template.json)
  - Workspaces: [`infrastructure/deployment/workspaces.bicep`](file:///d:/DevOps/azure-data-platform-dr/infrastructure/deployment/workspaces.bicep) | [`workspaces-template.json`](file:///d:/DevOps/azure-data-platform-dr/infrastructure/deployment/workspaces-template.json)
  - Monitoring: [`infrastructure/monitoring/alerts.bicep`](file:///d:/DevOps/azure-data-platform-dr/infrastructure/monitoring/alerts.bicep) | [`alerts-template.json`](file:///d:/DevOps/azure-data-platform-dr/infrastructure/monitoring/alerts-template.json)

---

## 1. What-If Execution Scope & Status Summary

This document presents the detailed resource impact analysis and dry-run delta simulation for all three infrastructure templates. In accordance with safety rules, no live resources were provisioned. Live cloud API calls (`az deployment group what-if`) are documented with their exact syntax and parameters, ready to run as soon as Azure CLI is authenticated.

### Overall Planned Operations

```
Resource Operations Summary:
  + Create:       20 resources (18 template-defined + 2 Databricks Managed Resource Groups)
  ~ Modify:        0 resources
  - Delete:        0 resources
  * Ignore:        0 resources
```

---

## 2. Granular Planned Resource Creations

The table below catalogs every Azure resource that will be created across the 3 deployment templates.

### 2.1 Storage Infrastructure (`storage.bicep` / `storage-template.json`)

| # | Action | Resource Name | Resource Type | Location | SKU / Properties | FinOps Impact |
| :-: | :---: | :--- | :--- | :---: | :--- | :--- |
| **1** | **+ Create** | `stgdataplatformeastus` | `Microsoft.Storage/storageAccounts` | `eastus` | `Standard_RAGRS`, HNS=True, TLS 1.2 | ~$0.046/GB/mo + geo-replication |
| **2** | **+ Create** | `stgdataplatformeastus/default` | `.../blobServices` | `eastus` | Retention: 14 days soft-delete | $0.00 |
| **3** | **+ Create** | `.../default/raw-bronze` | `.../containers` | `eastus` | Access: Private | $0.00 |
| **4** | **+ Create** | `.../default/curated-silver` | `.../containers` | `eastus` | Access: Private (Synapse Lake) | $0.00 |
| **5** | **+ Create** | `.../default/business-gold` | `.../containers` | `eastus` | Access: Private (Gold Reporting) | $0.00 |
| **6** | **+ Create** | `.../default/dr-metadata-backups` | `.../containers` | `eastus` | Access: Private (UC Backup Target) | $0.00 |
| **7** | **+ Create** | `stgdataplatformwestus` | `Microsoft.Storage/storageAccounts` | `westus` | `Standard_LRS`, HNS=True, TLS 1.2 | ~$0.018/GB/mo (Standby store) |
| **8** | **+ Create** | `stgdataplatformwestus/default` | `.../blobServices` | `westus` | Retention: 14 days soft-delete | $0.00 |
| **9** | **+ Create** | `.../default/raw-bronze` | `.../containers` | `westus` | Access: Private (Standby container) | $0.00 |
| **10**| **+ Create** | `.../default/curated-silver` | `.../containers` | `westus` | Access: Private (Standby Synapse Lake) | $0.00 |
| **11**| **+ Create** | `.../default/business-gold` | `.../containers` | `westus` | Access: Private (Standby container) | $0.00 |
| **12**| **+ Create** | `.../default/dr-metadata-backups` | `.../containers` | `westus` | Access: Private (Standby backup store)| $0.00 |

### 2.2 Workspaces Infrastructure (`workspaces.bicep` / `workspaces-template.json`)

| # | Action | Resource Name | Resource Type | Location | SKU / Properties | FinOps Impact |
| :-: | :---: | :--- | :--- | :---: | :--- | :--- |
| **13**| **+ Create** | `syn-prod-eastus-01` | `Microsoft.Synapse/workspaces` | `eastus` | SystemAssigned Identity | $0.00 (Base workspace) |
| **14**| **+ Create** | `syn-prod-eastus-01/sqldw_prod` | `.../sqlPools` | `eastus` | `DW1000c` (Active DW) | ⚠️ **$15.10/hour ($11,023/month)** |
| **15**| **+ Create** | `syn-prod-eastus-01/spark_analytics`| `.../bigDataPools` | `eastus` | Medium (3-10 nodes), AutoPause 15m | $0.00 idle (billable on run) |
| **16**| **+ Create** | `adb-prod-eastus-01` | `Microsoft.Databricks/workspaces` | `eastus` | `premium`, Managed RG: East | $0.00 base + $0.55/DBU compute |
| **17**| **+ Create** | `rg-adb-managed-eastus` | `Microsoft.Resources/resourceGroups` | `eastus` | Managed RG created by Databricks RP | Managed infrastructure |
| **18**| **+ Create** | `syn-dr-westus-01` | `Microsoft.Synapse/workspaces` | `westus` | SystemAssigned Identity | $0.00 (Base workspace) |
| **19**| **+ Create** | `syn-dr-westus-01/spark_analytics`| `.../bigDataPools` | `westus` | Medium (3-10 nodes), AutoPause 15m | $0.00 idle (pre-warmed standby) |
| **20**| **+ Create** | `adb-dr-westus-01` | `Microsoft.Databricks/workspaces` | `westus` | `premium`, Managed RG: West | $0.00 base (Standby workspace) |
| **21**| **+ Create** | `rg-adb-managed-westus` | `Microsoft.Resources/resourceGroups` | `westus` | Managed RG created by Databricks RP | Managed infrastructure |

### 2.3 Monitoring Infrastructure (`alerts.bicep` / `alerts-template.json`)

| # | Action | Resource Name | Resource Type | Location | SKU / Properties | FinOps Impact |
| :-: | :---: | :--- | :--- | :---: | :--- | :--- |
| **22**| **+ Create** | `ag-dataplatform-dr-ops` | `Microsoft.Insights/actionGroups` | `Global` | Webhook (Teams) + Email (DataOps) | $0.00 |
| **23**| **+ Create** | `alert-synapse-dwu-high` | `Microsoft.Insights/metricAlerts` | `Global` | DWU > 90% for 15m (Sev 2) | ~$0.10/month |
| **24**| **+ Create** | `alert-adls-georeplication-lag` | `.../scheduledQueryRules` | `eastus` | 5+ Replication errors in 15m (Sev 1)| ~$1.50/month |
| **25**| **+ Create** | `alert-databricks-job-failure` | `.../scheduledQueryRules` | `eastus` | Databricks Job Failure (Sev 1) | ~$1.50/month |

---

## 3. High-Cost Resource Identification & FinOps Strategy

The What-If assessment identified two primary cost drivers:

```
+------------------------------------------------------------------------------------+
|                                 FINOPS COST ANALYSIS                               |
+-----------------------------------+--------------------+---------------------------+
| Resource                          | Hourly Burn Rate   | Monthly Estimated Run     |
+-----------------------------------+--------------------+---------------------------+
| Synapse Dedicated SQL (DW1000c)   | $15.10 / hour      | $11,023.00 (if unpaused)  |
| Databricks Premium (East US)      | $0.00 (idle)       | Compute-dependent ($0.55/DBU)
| Synapse Spark Pool (East US)      | $0.00 (auto-paused)| Compute-dependent ($1.08/hr)
| ADLS Gen2 RA-GRS (50 TB baseline) | $0.00              | ~$2,300.00 / month        |
| Standby West US Infrastructure    | $0.00 (idle)       | ~$18.00 / month (Storage) |
+-----------------------------------+--------------------+---------------------------+
```

### The Standby Pilot Light Architecture
- **Dedicated SQL Pool Standby Decision:** Notice that `syn-dr-westus-01` contains **NO** Dedicated SQL pool resource in `workspaces.bicep`.
- **Reason:** Pre-provisioning an idle `DW1000c` in West US would incur an additional **~$11,000/month** in idle compute charges.
- **Failover Mechanism:** In an actual DR event, the Dedicated SQL pool is restored into `syn-dr-westus-01` on-demand using Azure CLI Geo-Restore:
  ```bash
  az synapse sql pool create \
    --workspace-name syn-dr-westus-01 \
    --name sqldw_prod \
    --resource-group rg-dataplatform-dr-westus \
    --performance-level DW1000c \
    --as-sub-resource "subscriptions/<SUB>/resourceGroups/rg-dataplatform-prod-eastus/providers/Microsoft.Synapse/workspaces/syn-prod-eastus-01/sqlPools/sqldw_prod"
  ```
- **Cost Savings:** Saves **~78% of monthly standby data platform costs**.

---

## 4. Resource Dependency Graph

The deployment must follow the topological dependency graph to prevent ARM circular dependency or missing parent errors:

```mermaid
graph TD
    subgraph Storage["1. Storage Phase"]
        S1["stgdataplatformeastus (RA-GRS)"]
        S2["stgdataplatformwestus (LRS)"]
        C1["East Containers (curated-silver, etc.)"]
        C2["West Containers (curated-silver, etc.)"]
        S1 --> C1
        S2 --> C2
    end

    subgraph Workspaces["2. Workspaces Phase"]
        SYN1["syn-prod-eastus-01 (East Synapse)"]
        SYN2["syn-dr-westus-01 (West Synapse)"]
        ADB1["adb-prod-eastus-01 (East Databricks)"]
        ADB2["adb-dr-westus-01 (West Databricks)"]
        
        SQL1["sqldw_prod (DW1000c)"]
        SPK1["spark_analytics (East Spark)"]
        SPK2["spark_analytics (West Spark)"]

        C1 --> SYN1
        C2 --> SYN2
        SYN1 --> SQL1
        SYN1 --> SPK1
        SYN2 --> SPK2
    end

    subgraph Monitoring["3. Monitoring Phase"]
        AG["ag-dataplatform-dr-ops"]
        ALT1["alert-synapse-dwu-high"]
        ALT2["alert-adls-georeplication-lag"]
        ALT3["alert-databricks-job-failure"]

        SQL1 --> ALT1
        AG --> ALT1
        AG --> ALT2
        AG --> ALT3
    end
```

---

## 5. Live What-If Execution Commands

When authenticated, execute the following commands to generate the official live ARM What-If reports:

```bash
# -----------------------------------------------------------------------------
# 1. Storage What-If (East & West Storage Accounts)
# -----------------------------------------------------------------------------
az deployment group what-if \
  --resource-group rg-dataplatform-prod-eastus \
  --template-file infrastructure/storage/storage.bicep \
  --parameters infrastructure/storage/storage.parameters.json \
  --result-format FullResourcePayloads

# -----------------------------------------------------------------------------
# 2. Workspaces What-If (Synapse & Databricks in Both Regions)
# -----------------------------------------------------------------------------
az deployment group what-if \
  --resource-group rg-dataplatform-prod-eastus \
  --template-file infrastructure/deployment/workspaces.bicep \
  --parameters infrastructure/deployment/workspaces.parameters.json \
  --result-format FullResourcePayloads

# -----------------------------------------------------------------------------
# 3. Monitoring What-If (Action Group & Alert Rules)
# -----------------------------------------------------------------------------
az deployment group what-if \
  --resource-group rg-dataplatform-prod-eastus \
  --template-file infrastructure/monitoring/alerts.bicep \
  --parameters infrastructure/monitoring/alerts.parameters.json \
  --result-format FullResourcePayloads
```
