# Azure Data Platform DR — APPR-03 Final Pre-Deployment Review

- **Solution Target:** Multi-Region Disaster Recovery for Azure Synapse Analytics & Azure Databricks
- **Deployment Scope:** ADLS Gen2 Storage Infrastructure & Base Synapse/Databricks Workspaces
- **Primary Region:** Azure East US (`eastus`) | **Secondary (DR) Region:** Azure West US (`westus`)
- **Review Date:** November 2026
- **Status:** **PREPARED FOR APPROVAL — NO RESOURCES CREATED**
- **Author:** Senior Azure DevOps Engineer & Cloud Architect

---

## 1. Executive Summary & Gating Status

This document provides a comprehensive technical, architectural, and financial review of **APPR-03** prior to any resource creation. In strict compliance with safety rules:
- **Zero resources have been created.**
- **Zero billable compute is enabled.**
- **Dedicated SQL Pools (`DW1000c`) are completely disabled and omitted via parameter guardrail (`deployDedicatedSqlPool: false`).**
- **Both ARM templates (`storage-template.json` and `workspaces-template.json`) have been validated against Azure Resource Manager in `rg-dataplatform-prod-eastus` with `error: null`.**

---

## 2. Storage Account Configuration Review

Both storage accounts have been verified for syntax, naming availability, and architectural compliance.

### 2.1 Configuration Comparison Table

| Attribute | Primary Storage Account | Secondary (Standby) Storage Account | Architectural Compliance |
| :--- | :--- | :--- | :---: |
| **Account Name** | `stgdataplatformeastus` | `stgdataplatformwestus` | **VERIFIED AVAILABLE** globally in Azure. |
| **Azure Region** | `eastus` (East US) | `westus` (West US) | Regional disaster recovery pairing. |
| **Resource Group** | `rg-dataplatform-prod-eastus` | `rg-dataplatform-dr-westus` | Pre-created in APPR-02. |
| **Account Kind** | `StorageV2` (General Purpose v2) | `StorageV2` (General Purpose v2) | Required for ADLS Gen2 capabilities. |
| **Replication / SKU** | `Standard_RAGRS` (Read-Access Geo-Redundant) | `Standard_LRS` (Locally Redundant) | Asymmetric DR: RA-GRS in Primary; LRS in Standby (*Pilot Light*). |
| **Access Tier** | `Hot` | `Hot` | Optimized for low read/write latency. |
| **Hierarchical Namespace** | **`isHnsEnabled: true`** | **`isHnsEnabled: true`** | Native POSIX directory ACLs & atomic operations. |
| **HTTPS Only** | `supportsHttpsTrafficOnly: true` | `supportsHttpsTrafficOnly: true` | Mandatory TLS enforcement. |
| **Minimum TLS Version** | `TLS1_2` | `TLS1_2` | Compliant with enterprise security baseline. |
| **Public Blob Access** | `allowBlobPublicAccess: false` | `allowBlobPublicAccess: false` | Anonymous public internet access blocked. |
| **Network ACLs** | Bypass: `AzureServices`; Default: `Allow` | Bypass: `AzureServices`; Default: `Allow` | Ready for private endpoint / service integration. |
| **Data Encryption** | Microsoft-Managed Keys (256-bit AES) | Microsoft-Managed Keys (256-bit AES) | Double infrastructure encryption ready. |
| **Soft Delete Retention** | 14 days (Blobs) & 14 days (Containers) | 14 days (Blobs) & 14 days (Containers) | Data protection against accidental deletion. |

### 2.2 Container Topology

Both primary and secondary accounts will be initialized with the exact 4 required data lake containers:

1. **`raw-bronze`:** Landing zone for raw ingestion feeds and uncurated telemetry.
2. **`curated-silver`:** Primary analytics lake used as the default filesystem for Synapse workspace.
3. **`business-gold`:** Aggregated business metrics, reporting marts, and canary validation tables.
4. **`dr-metadata-backups`:** Dedicated backup vault for Databricks Unity Catalog JSON metadata bundles.

---

## 3. Workspaces Deployment Requirements Review

### 3.1 Azure Synapse Analytics Workspaces
- **Primary Workspace:** `syn-prod-eastus-01` in `eastus`.
- **Secondary (DR) Workspace:** `syn-dr-westus-01` in `westus`.
- **Identity Type:** `SystemAssigned` Managed Identity (enables passwordless lake authentication).
- **Default Data Lake Integration:**
  - Primary references: `https://stgdataplatformeastus.dfs.core.windows.net` / `curated-silver`.
  - Secondary references: `https://stgdataplatformwestus.dfs.core.windows.net` / `curated-silver`.
- **SQL Administrator Credentials:** Parameterized (`sqlAdministratorLogin`, `@secure() sqlAdministratorLoginPassword`).
- **Dedicated SQL Pool Safeguard:**
  > [!IMPORTANT]
  > Parameter `deployDedicatedSqlPool` defaults to **`false`**. Both `workspaces.bicep` and `workspaces-template.json` wrap the Dedicated SQL Pool resource inside `if (deployDedicatedSqlPool)`. This technically guarantees that **no Dedicated SQL Pool (`DW1000c`) will be created during APPR-03**.
- **Apache Spark Pools (`spark_analytics`):**
  - Node Size: `Medium` (8 vCPUs / 64 GB RAM).
  - Auto-scale: Enabled (3 to 10 nodes).
  - Auto-pause: **Enabled with 15-minute delay**.
  - **Idle Cost:** **$0.00**. No compute charges accrue when notebooks/jobs are not actively executing.

### 3.2 Azure Databricks Workspaces
- **Primary Workspace:** `adb-prod-eastus-01` in `eastus`.
- **Secondary (DR) Workspace:** `adb-dr-westus-01` in `westus`.
- **Pricing Tier:** `premium` (Required for Unity Catalog, role-based access control, and SCIM token automation).
- **Managed Resource Group Requirement:**
  - Primary: `rg-adb-managed-eastus` (East US).
  - Secondary: `rg-adb-managed-westus` (West US).
  - *Constraint Verified:* Both managed resource group names are confirmed to not exist. The Databricks Resource Provider creates and locks them automatically.
- **Compute Sizing:** Zero clusters are pre-created. Workspaces are deployed empty ($0.00 idle charge).

---

## 4. Dependent Resources & Deployment Sequence DAG

ARM deployments fail if resources are submitted out of topological order. The exact sequence for APPR-03 is:

```mermaid
flowchart TD
    subgraph Step1["Step 1: ADLS Gen2 Storage Deployment"]
        S1["stgdataplatformeastus (RA-GRS)"]
        S2["stgdataplatformwestus (LRS)"]
        C1["Primary Containers (curated-silver)"]
        C2["Secondary Containers (curated-silver)"]
        S1 --> C1
        S2 --> C2
    end

    subgraph Step2["Step 2: RBAC Role Propagation"]
        RBAC1["Deployer -> Storage Blob Data Contributor"]
        C1 --> RBAC1
        C2 --> RBAC1
    end

    subgraph Step3["Step 3: Base Workspaces Deployment"]
        SYN1["syn-prod-eastus-01 (Primary Synapse)"]
        SYN2["syn-dr-westus-01 (Standby Synapse)"]
        ADB1["adb-prod-eastus-01 (Primary Databricks)"]
        ADB2["adb-dr-westus-01 (Standby Databricks)"]
        SPK1["spark_analytics (East Auto-Pause)"]
        SPK2["spark_analytics (West Auto-Pause)"]
        
        RBAC1 --> SYN1
        RBAC1 --> SYN2
        SYN1 --> SPK1
        SYN2 --> SPK2
        RBAC1 --> ADB1
        RBAC1 --> ADB2
    end

    subgraph Step4["Step 4: Synapse Managed Identity RBAC"]
        RBAC2["Synapse MI -> Storage Blob Data Contributor"]
        SYN1 --> RBAC2
        SYN2 --> RBAC2
    end
```

### Critical Dependency Rules:
1. **Container Prerequisite:** Synapse workspace creation requires `curated-silver` to exist on the default storage account. Deploying storage first resolves this.
2. **RBAC Propagation:** The deploying principal must hold `Storage Blob Data Contributor` before Synapse workspace initializes its filesystem linkage.
3. **Managed RG Cleanliness:** `rg-adb-managed-eastus` and `rg-adb-managed-westus` must not pre-exist. Confirmed clean.

---

## 5. Comprehensive Resource-by-Resource FinOps Cost Analysis

Below is the exhaustive, transparent monthly cost model for all APPR-03 resources, including data at rest, transaction operations, and idle overhead:

```
+-----------------------------------------------------------------------------------------------+
|                                APPR-03 DETAILED MONTHLY COST BREAKDOWN                         |
+------------------------------------+--------------------------+-------------------------------+
| Azure Resource                     | Cost Component / Metric  | Estimated Monthly Run (POC)   |
+------------------------------------+--------------------------+-------------------------------+
| stgdataplatformeastus (RA-GRS)     | 10 GB Data at Rest       | $0.46 / month                 |
|                                    | Geo-replication Egress   | $0.20 / month                 |
|                                    | Read/Write Transactions  | $0.05 / month                 |
| stgdataplatformwestus (LRS)        | 10 GB Standby Data       | $0.18 / month                 |
|                                    | Local Transactions       | $0.02 / month                 |
| syn-prod-eastus-01 (Base)          | Workspace Base Fee       | $0.00 (Free)                  |
|                                    | Serverless SQL Queries   | < $0.01 (< 100 MB queried)    |
| syn-dr-westus-01 (Base)            | Workspace Base Fee       | $0.00 (Free)                  |
| spark_analytics (East US)          | 15-Min Auto-Pause Compute| $0.00 (Idle)                  |
| spark_analytics (West US)          | 15-Min Auto-Pause Compute| $0.00 (Idle)                  |
| adb-prod-eastus-01 (Premium)       | Workspace Base Fee       | $0.00 (Free)                  |
| adb-dr-westus-01 (Premium)         | Workspace Base Fee       | $0.00 (Free)                  |
| rg-adb-managed-eastus (Managed)    | DBFS Root Storage (1 GB) | $0.02 / month                 |
| rg-adb-managed-westus (Managed)    | DBFS Root Storage (1 GB) | $0.02 / month                 |
+------------------------------------+--------------------------+-------------------------------+
| TOTAL ESTIMATED MONTHLY INVOICE    | APPR-03 BASE PLATFORM    | ~$0.96 / month                |
+------------------------------------+--------------------------+-------------------------------+
```

### Paid Compute Audit
- **Dedicated SQL Pool:** **0.00 DWU provisioned ($0.00)**. Gated strictly under APPR-04.
- **Databricks Compute:** **0 clusters running ($0.00)**. No compute is launched during workspace deployment.
- **Spark Compute:** **0 active nodes ($0.00)**. Auto-pause ensures no idle costs accrue.

---

## 6. Existing Resource Reuse Assessment

- **Discovery Result:** A query across subscription `Azure subscription 1` (`634797e9-e825-4199-b9c1-40fc24dc3400`) identified only one pre-existing resource group: `VisualStudioOnline-8224D39A05CD4D0484F2A58A704EA9C4` located in `southindia`.
- **Reuse Conclusion:** There are **zero existing ADLS Gen2 storage accounts, Synapse workspaces, or Databricks workspaces** in either East US or West US. Greenfield provisioning inside the dedicated `rg-dataplatform-prod-eastus` and `rg-dataplatform-dr-westus` is clean and non-conflicting.

---

## 7. Exact APPR-03 Execution Commands (Ready to Run Upon Approval)

When approved, execute these exact commands in order:

```bash
# -----------------------------------------------------------------------------
# 1. Environment Context Variables
# -----------------------------------------------------------------------------
export AZURE_SUBSCRIPTION_ID=$(az account show --query id -o tsv)
export DEPLOYER_PRINCIPAL_ID=$(az ad signed-in-user show --query id -o tsv)
export PRIMARY_RG="rg-dataplatform-prod-eastus"
export SECONDARY_RG="rg-dataplatform-dr-westus"

# -----------------------------------------------------------------------------
# 2. Step 1: Deploy ADLS Gen2 Storage Infrastructure (~$0.66/month)
# -----------------------------------------------------------------------------
az deployment group create \
  --resource-group "$PRIMARY_RG" \
  --name "deploy-adls-storage" \
  --template-file infrastructure/storage/storage-template.json \
  --parameters infrastructure/storage/storage.parameters.json

# -----------------------------------------------------------------------------
# 3. Step 2: Assign Storage Blob Data Contributor to Deployer ($0.00)
# -----------------------------------------------------------------------------
az role assignment create \
  --assignee "$DEPLOYER_PRINCIPAL_ID" \
  --role "Storage Blob Data Contributor" \
  --scope "/subscriptions/${AZURE_SUBSCRIPTION_ID}/resourceGroups/${PRIMARY_RG}/providers/Microsoft.Storage/storageAccounts/stgdataplatformeastus"

az role assignment create \
  --assignee "$DEPLOYER_PRINCIPAL_ID" \
  --role "Storage Blob Data Contributor" \
  --scope "/subscriptions/${AZURE_SUBSCRIPTION_ID}/resourceGroups/${SECONDARY_RG}/providers/Microsoft.Storage/storageAccounts/stgdataplatformwestus"

# -----------------------------------------------------------------------------
# 4. Step 3: Deploy Base Synapse & Databricks Workspaces ($0.00 Idle Base)
# (deployDedicatedSqlPool is strictly false - DW1000c is NOT created)
# -----------------------------------------------------------------------------
az deployment group create \
  --resource-group "$PRIMARY_RG" \
  --name "deploy-base-workspaces" \
  --template-file infrastructure/deployment/workspaces-template.json \
  --parameters infrastructure/deployment/workspaces.parameters.json

# -----------------------------------------------------------------------------
# 5. Step 4: Assign Storage Blob Data Contributor to Synapse Managed Identities ($0.00)
# -----------------------------------------------------------------------------
export SYN_EAST_MI=$(az synapse workspace show -g "$PRIMARY_RG" -n syn-prod-eastus-01 --query "identity.principalId" -o tsv)
export SYN_WEST_MI=$(az synapse workspace show -g "$SECONDARY_RG" -n syn-dr-westus-01 --query "identity.principalId" -o tsv)

az role assignment create --assignee "$SYN_EAST_MI" --role "Storage Blob Data Contributor" \
  --scope "/subscriptions/${AZURE_SUBSCRIPTION_ID}/resourceGroups/${PRIMARY_RG}/providers/Microsoft.Storage/storageAccounts/stgdataplatformeastus"

az role assignment create --assignee "$SYN_WEST_MI" --role "Storage Blob Data Contributor" \
  --scope "/subscriptions/${AZURE_SUBSCRIPTION_ID}/resourceGroups/${SECONDARY_RG}/providers/Microsoft.Storage/storageAccounts/stgdataplatformwestus"
```

---

## 8. Final Approval Checklist for Stakeholders

Please review and confirm each prerequisite before providing final authorization:

- [ ] **1. Regional Strategy:** Primary in East US (`rg-dataplatform-prod-eastus`), Standby in West US (`rg-dataplatform-dr-westus`).
- [ ] **2. ADLS Gen2 Hierarchical Namespace:** Confirmed `isHnsEnabled: true` on both storage accounts.
- [ ] **3. Security & Containers:** HTTPS only, TLS 1.2 minimum, public blob access blocked, all 4 containers created.
- [ ] **4. Dedicated SQL Pool Exclusion:** Confirmed that `deployDedicatedSqlPool: false` is active, guaranteeing **zero $15.10/hr SQL compute charges**.
- [ ] **5. Databricks Premium Tier:** Confirmed Premium tier for Unity Catalog, with zero running clusters ($0.00 idle compute).
- [ ] **6. FinOps Budget Sign-Off:** Total estimated ongoing storage/base cost for APPR-03 is capped at **~$0.96/month**.
