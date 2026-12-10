# Azure Data Platform DR — FinOps & Azure Cost Estimation Guide

- **Solution Target:** Multi-Region Disaster Recovery for Azure Synapse Analytics & Azure Databricks
- **Primary Region:** Azure East US (`eastus`) | **Secondary (DR) Region:** Azure West US (`westus`)
- **Cost Engineering Philosophy:** Minimum Cost Fast-Track POC via *Pilot Light* Architecture & Automated Auto-Pause Controls
- **Author:** Senior Azure DevOps Engineer & Cloud Architect

---

## 1. Executive Cost Summary

An enterprise multi-region data platform with Dedicated SQL Pools (`DW1000c`) and Databricks clusters can easily incur over **$23,000 per month** if deployed naively without FinOps controls. 

By applying our **Fast-Track POC Guardrails**:
1. **The Standby Pilot Light Pattern:** Omitting Dedicated SQL compute from the standby West US region entirely (saves **~$11,023/month**).
2. **Immediate Automated Pause for Primary SQL Compute:** Keeping `sqldw_prod` running only during the active 1-hour validation window, then pausing it (reduces compute cost from **$11,023/month** to **~$15.10 total**).
3. **Auto-Pausing Spark Pools:** Enabling a 15-minute auto-pause window ($0.00 idle cost).
4. **Auto-Terminating Databricks Clusters:** Enabling a 20-minute auto-termination window ($0.00 idle cost).

### POC Cost Comparison

```
+-----------------------------------------------------------------------------------------+
|                                    POC COST COMPARISON                                  |
+----------------------------------------+-----------------------+------------------------+
| Architecture Model                     | Monthly Unmanaged     | Managed POC Execution  |
+----------------------------------------+-----------------------+------------------------+
| Primary Dedicated SQL (DW1000c)        | $11,023.00 / month    | $15.10 (1-hr test run) |
| Standby Dedicated SQL (DW1000c)        | $11,023.00 / month    | $0.00 (Pilot Light)    |
| Primary Databricks Premium Compute     | $850.00 / month       | $1.10 (2 DBUs test)    |
| Standby Databricks Premium Compute     | $0.00 (idle base)     | $0.00 (idle standby)   |
| Primary Synapse Spark (Medium nodes)   | $480.00 / month       | $3.24 (3 nodes x 1 hr) |
| Standby Synapse Spark (Medium nodes)   | $0.00 (auto-paused)   | $0.00 (auto-paused)    |
| Primary ADLS Gen2 Storage (10 GB POC)  | $0.46 / month         | $0.46 / month          |
| Standby ADLS Gen2 Storage (10 GB POC)  | $0.18 / month         | $0.18 / month          |
| Azure Key Vault (Primary + Standby)    | $0.20 / month         | $0.20 / month          |
| Log Analytics Ingestion (< 1 GB)       | $2.30 / month         | $2.30 / month          |
| Azure Monitor Alerts & Action Groups   | $3.20 / month         | $3.20 / month          |
+----------------------------------------+-----------------------+------------------------+
| TOTAL ESTIMATED POC BUDGET             | $23,382.34 / month    | $25.78 (POC Full Test) |
+----------------------------------------+-----------------------+------------------------+
```

---

## 2. Component-by-Component Cost Breakdown

### 2.1 Dedicated SQL Pool (`sqldw_prod` — `DW1000c`)
- **Hourly Rate:** $15.10 per hour (East US).
- **Daily Rate (Unpaused):** $362.40 per day.
- **Monthly Rate (730 Hours):** $11,023.00 per month.
- **Paused Rate:** **$0.00 per hour for compute**. Only underlying storage ($0.023/GB/month) is charged while paused.
- **FinOps Rule:** Must be paused immediately after schema validation and row-count reconciliation.

### 2.2 Synapse Apache Spark Pool (`spark_analytics`)
- **Node Size:** Medium (8 vCPU / 64 GB RAM).
- **Hourly Node Rate:** ~$1.08 per node/hour.
- **Cluster Sizing:** 3 to 10 nodes (Auto-scale enabled). Minimum cluster: 3 nodes = $3.24/hour.
- **Idle Cost:** **$0.00**. Configured with `autoPause: enabled: true, delayInMinutes: 15`. Clusters terminate after 15 minutes of inactivity.

### 2.3 Azure Databricks Premium Workspace & Compute
- **Base Workspace Fee:** **$0.00**. No charge for idle workspaces without running clusters.
- **Compute DBU Rate:** $0.55 per DBU (Databricks Premium Jobs compute).
- **Metadata Exporter Script:** Runs on an automated single-node job cluster (`Standard_D4s_v5`, 1 DBU) for ~3 minutes = ~$0.03 per export run.

### 2.4 ADLS Gen2 Storage & Geo-Replication
- **Primary Storage (`stgdataplatformeastus`):** `Standard_RAGRS` (Read-Access Geo-Redundant Storage).
  - Storage cost: $0.046 per GB/month.
  - Geo-replication data transfer egress: $0.02 per GB.
  - For a 10 GB POC dataset: **~$0.66 / month**.
- **Secondary Storage (`stgdataplatformwestus`):** `Standard_LRS` (Locally Redundant Storage).
  - Storage cost: $0.018 per GB/month.
  - For a 10 GB POC dataset: **~$0.18 / month**.

### 2.5 Observability & Security (Log Analytics, Alerts, Key Vault)
- **Log Analytics Workspace (`law-dataplatform-prod`):** Ingestion is $2.30 per GB. POC validation logs generate < 100 MB = **~$0.23**.
- **Action Group (`ag-dataplatform-dr-ops`):** Free for emails and webhooks.
- **Metric Alerts (`alert-synapse-dwu-high`):** $0.10 per metric alert / month.
- **Scheduled Query Rules:** $1.50 per query rule / month $\times$ 2 rules = **$3.00 / month**.
- **Azure Key Vaults (`kv-prod-eastus-01`, `kv-dr-westus-01`):** $0.03 per 10,000 transactions. Negligible (< $0.20 / month).

---

## 3. Mandatory Cost Control Automation Commands

To enforce the $25 POC budget, execute the following commands immediately after provisioning or validation testing.

### 3.1 Pause Dedicated SQL Pool (Immediate Cost Freeze)
```bash
# Pause sqldw_prod compute immediately
az synapse sql pool pause \
  --workspace-name syn-prod-eastus-01 \
  --name sqldw_prod \
  --resource-group rg-dataplatform-prod-eastus

# Verify pool reports 'Paused'
az synapse sql pool show \
  --workspace-name syn-prod-eastus-01 \
  --name sqldw_prod \
  --resource-group rg-dataplatform-prod-eastus \
  --query "status" -o tsv
```

### 3.2 Resume Dedicated SQL Pool (Only During Testing)
```bash
# Resume sqldw_prod for 30 minutes of testing
az synapse sql pool resume \
  --workspace-name syn-prod-eastus-01 \
  --name sqldw_prod \
  --resource-group rg-dataplatform-prod-eastus
```

### 3.3 Verify Spark Pool Auto-Pause Configuration
```bash
az synapse spark pool show \
  --workspace-name syn-prod-eastus-01 \
  --name spark_analytics \
  --resource-group rg-dataplatform-prod-eastus \
  --query "autoPause" -o json
```
Expected output:
```json
{
  "delayInMinutes": 15,
  "enabled": true
}
```

---

## 4. Teardown / Complete Decommissioning (Post-POC)

When the POC demonstration and audit sign-off are complete, delete the two resource groups to completely terminate all ongoing costs ($0.00 ongoing):

```bash
# Delete East US and West US Resource Groups
az group delete --name rg-dataplatform-prod-eastus --yes --no-wait
az group delete --name rg-dataplatform-dr-westus --yes --no-wait
```
