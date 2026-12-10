# Azure Data Platform DR — Live Azure Deployment Execution Guide

- **Solution Target:** Multi-Region Disaster Recovery for Azure Synapse Analytics & Azure Databricks
- **Primary Region:** Azure East US | **Secondary (DR) Region:** Azure West US
- **Target RTO:** $\le$ 4 Hours (240 Minutes) | **Target RPO:** Delta Lake $\le$ 15m; Synapse SQL $\le$ 8 - 24h; Unity Catalog $\le$ 6h
- **Document Classification:** Engineering Operations & Cloud Deployment Guide
- **Prerequisite Reading:** [`docs/Deployment-Readiness-Report.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Deployment-Readiness-Report.md)

---

## 1. Safety Rules & Operational Principles

> [!CAUTION]
> **READ BEFORE EXECUTING ANY COMMAND:**
> 1. **Do Not Run Commands Blindly:** Review every parameter, especially subscription IDs, resource group names, and globally unique resource names.
> 2. **Validation $\neq$ Successful Deployment:** A passing `az deployment group validate` or Bicep syntax check confirms only JSON/ARM schema compliance. It does **not** guarantee quota availability, storage permission propagation, or runtime service initialization.
> 3. **Billable Resource Awareness:** Dedicated SQL Pools (`DW1000c`) incur significant hourly charges (~$15.10/hour). Follow the cost management instructions to pause compute immediately after validation.
> 4. **No Destructive Overwrites:** Never run commands with `--mode Complete` unless intentionally wiping unmatched resources. Use the default incremental mode.

---

## 2. End-to-End Deployment Dependency Graph

Resources must be provisioned in exact topological order. Deploying compute before storage or alerts before SQL pools will cause immediate ARM runtime deployment failures.

```mermaid
flowchart TD
    P0["Phase 0: Subscription & Resource Providers\n(Microsoft.Storage, Synapse, Databricks, Insights, KeyVault)"]
    P1["Phase 1: Multi-Region Resource Groups\n(rg-dataplatform-prod-eastus & rg-dataplatform-dr-westus)"]
    P2["Phase 2: Observability & Key Vaults\n(Log Analytics Workspace & Primary/Secondary Key Vaults)"]
    P3["Phase 3: ADLS Gen2 Storage & Containers\n(Primary RA-GRS & Secondary LRS + 4 Containers Each)"]
    P4["Phase 4: RBAC Role Assignments\n(Storage Blob Data Contributor on Storage Accounts)"]
    P5["Phase 5: Synapse & Databricks Workspaces\n(Synapse East/West Workspaces & Databricks Premium Workspaces)"]
    P6["Phase 6: Primary Dedicated SQL Pool\n(sqldw_prod DW1000c in syn-prod-eastus-01)"]
    P7["Phase 7: Diagnostic Settings Configuration\n(StorageBlobLogs & DatabricksJobs -> Log Analytics)"]
    P8["Phase 8: Azure Monitor Alerts & Action Groups\n(DWU > 90%, ADLS Lag, Databricks Job Failure)"]
    P9["Phase 9: CI/CD & Verification\n(Azure DevOps Pipelines, Validate-SynapseBackups, export_metadata)"]

    P0 --> P1 --> P2 --> P3 --> P4 --> P5 --> P6 --> P7 --> P8 --> P9
```

---

## 3. Phase-by-Phase Deployment Execution Guide

---

### Phase 0: Azure Subscription Setup & Resource Provider Registration

#### A. Phase Objective & Resources
Ensures the target Azure subscription is active, selected in Azure CLI, and has all necessary Resource Providers registered to accept API calls.
- **Resources Created:** None (Subscription state configuration).
- **Cost Impact:** **$0.00 (Free operation)**.

#### B. Preceding Dependencies
- Active Azure Subscription.
- Azure CLI (`az`) installed and authenticated via `az login`.

#### C. Required Permissions
- `Reader` on Subscription.
- `Microsoft.Features/register/action` and `Microsoft.Operations/register/action` at Subscription scope (typically included in `Contributor` or `Subscription Owner`).

#### D. Safe Validation Commands ($0.00 - Safe)
```bash
# 1. Verify authenticated Azure account and subscription
az account show --output table

# 2. Check registration status of required Resource Providers
az provider show --namespace Microsoft.Storage --query "registrationState" -o tsv
az provider show --namespace Microsoft.Synapse --query "registrationState" -o tsv
az provider show --namespace Microsoft.Databricks --query "registrationState" -o tsv
az provider show --namespace Microsoft.Insights --query "registrationState" -o tsv
az provider show --namespace Microsoft.OperationalInsights --query "registrationState" -o tsv
az provider show --namespace Microsoft.KeyVault --query "registrationState" -o tsv
```

#### E. Execution Commands ($0.00 - Safe)
```bash
# Set active subscription
az account set --subscription "00000000-0000-0000-0000-000000000000"

# Register Resource Providers (asynchronous registration)
az provider register --namespace Microsoft.Storage
az provider register --namespace Microsoft.Synapse
az provider register --namespace Microsoft.Databricks
az provider register --namespace Microsoft.Insights
az provider register --namespace Microsoft.OperationalInsights
az provider register --namespace Microsoft.KeyVault
```

#### F. Deployment Verification
```bash
# Verify all providers report 'Registered'
az provider list --query "[?namespace=='Microsoft.Storage' || namespace=='Microsoft.Synapse' || namespace=='Microsoft.Databricks' || namespace=='Microsoft.Insights' || namespace=='Microsoft.OperationalInsights' || namespace=='Microsoft.KeyVault'].{Namespace:namespace, Status:registrationState}" -o table
```

#### G. Rollback Procedure
No rollback required. Resource Provider registrations are harmless and non-billable.

---

### Phase 1: Multi-Region Resource Groups Provisioning

#### A. Phase Objective & Resources
Creates the two regional resource containers separating Primary production assets from Disaster Recovery standby assets.
- **Resources Created:**
  - `rg-dataplatform-prod-eastus` in Azure `eastus`.
  - `rg-dataplatform-dr-westus` in Azure `westus`.
- **Cost Impact:** **$0.00 (Resource Groups are free organizational boundaries)**.

#### B. Preceding Dependencies
- Phase 0 completed.

#### C. Required Permissions
- `Microsoft.Resources/subscriptions/resourceGroups/write` at Subscription scope.

#### D. Safe Validation Commands ($0.00 - Safe)
```bash
# Check if resource groups already exist
az group exists --name rg-dataplatform-prod-eastus
az group exists --name rg-dataplatform-dr-westus
```

#### E. Execution Commands ($0.00 - Safe)
```bash
# Create Primary Resource Group in East US
az group create \
  --name rg-dataplatform-prod-eastus \
  --location eastus \
  --tags Environment=Production Region=Primary Workload=DataPlatformDR

# Create Secondary Resource Group in West US
az group create \
  --name rg-dataplatform-dr-westus \
  --location westus \
  --tags Environment=DRStandby Region=Secondary Workload=DataPlatformDR
```

#### F. Deployment Verification
```bash
az group list --query "[?name=='rg-dataplatform-prod-eastus' || name=='rg-dataplatform-dr-westus'].{Name:name, Location:location, Status:properties.provisioningState}" -o table
```

#### G. Rollback Procedure
```bash
# Deletes empty resource groups
az group delete --name rg-dataplatform-prod-eastus --yes --no-wait
az group delete --name rg-dataplatform-dr-westus --yes --no-wait
```

---

### Phase 2: Observability & Key Vaults Provisioning

#### A. Phase Objective & Resources
Establishes centralized logging and secure secrets storage before creating data platform resources.
- **Resources Created:**
  - Log Analytics Workspace: `law-dataplatform-prod` (East US, PerGB2018 SKU).
  - Primary Key Vault: `kv-prod-eastus-01` (East US, Standard SKU).
  - Secondary Key Vault: `kv-dr-westus-01` (West US, Standard SKU).
  - Key Vault Secret: `SynapseSqlPassword` (Strong password stored in Key Vault).
- **Cost Impact:** **Low ($5 - $10/month base; $2.30/GB data ingestion beyond 5 GB free tier)**.

#### B. Preceding Dependencies
- Phase 1 completed (Resource groups must exist).

#### C. Required Permissions
- `Contributor` on `rg-dataplatform-prod-eastus` and `rg-dataplatform-dr-westus`.
- `Key Vault Secrets Officer` on Key Vaults to write initial admin credentials.

#### D. Safe Validation Commands ($0.00 - Safe)
```bash
# Check global name availability for Key Vaults (must be globally unique)
az keyvault check-name --name kv-prod-eastus-01 --query "nameAvailable"
az keyvault check-name --name kv-dr-westus-01 --query "nameAvailable"
```

#### E. Execution Commands (Low Billable Impact)
```bash
# 1. Create Log Analytics Workspace in Primary Region
az monitor log-analytics workspace create \
  --resource-group rg-dataplatform-prod-eastus \
  --workspace-name law-dataplatform-prod \
  --location eastus \
  --sku PerGB2018 \
  --retention-time 30

# 2. Create Primary Key Vault in East US
az keyvault create \
  --name kv-prod-eastus-01 \
  --resource-group rg-dataplatform-prod-eastus \
  --location eastus \
  --enable-rbac-authorization true

# 3. Create Secondary Key Vault in West US
az keyvault create \
  --name kv-dr-westus-01 \
  --resource-group rg-dataplatform-dr-westus \
  --location westus \
  --enable-rbac-authorization true

# 4. Store Generated Strong Password for Synapse SQL Administrator
SYNAPSE_PASS="P@ssw0rd_$(cat /proc/sys/kernel/random/uuid | tr -d '-' | cut -c1-12)!"
az keyvault secret set \
  --vault-name kv-prod-eastus-01 \
  --name SynapseSqlPassword \
  --value "$SYNAPSE_PASS"

az keyvault secret set \
  --vault-name kv-dr-westus-01 \
  --name SynapseSqlPassword \
  --value "$SYNAPSE_PASS"
```

#### F. Deployment Verification
```bash
# Verify Log Analytics
az monitor log-analytics workspace show --resource-group rg-dataplatform-prod-eastus --workspace-name law-dataplatform-prod --query "{Name:name, ID:customerId, State:provisioningState}" -o table

# Verify Secrets exist in both vaults
az keyvault secret show --vault-name kv-prod-eastus-01 --name SynapseSqlPassword --query "id" -o tsv
az keyvault secret show --vault-name kv-dr-westus-01 --name SynapseSqlPassword --query "id" -o tsv
```

#### G. Rollback Procedure
```bash
az monitor log-analytics workspace delete --resource-group rg-dataplatform-prod-eastus --workspace-name law-dataplatform-prod --yes
az keyvault delete --name kv-prod-eastus-01 --resource-group rg-dataplatform-prod-eastus
az keyvault delete --name kv-dr-westus-01 --resource-group rg-dataplatform-dr-westus
# Purge if soft-delete was enabled
az keyvault purge --name kv-prod-eastus-01 --location eastus
az keyvault purge --name kv-dr-westus-01 --location westus
```

---

### Phase 3: ADLS Gen2 Geo-Redundant Storage Infrastructure

#### A. Phase Objective & Resources
Deploys primary and secondary Azure Data Lake Storage Gen2 accounts with hierarchical namespace and initializes all four data lake containers.
- **Resources Created:**
  - Primary Storage: `stgdataplatformeastus` (East US, `Standard_RAGRS`, HNS enabled).
  - Secondary Storage: `stgdataplatformwestus` (West US, `Standard_LRS`, HNS enabled).
  - Blob Containers (on both accounts): `raw-bronze`, `curated-silver`, `business-gold`, `dr-metadata-backups`.
- **Cost Impact:** **Low-to-Moderate ($0.036/GB/month for RA-GRS storage + transaction costs)**.

#### B. Preceding Dependencies
- Phase 1 completed (`rg-dataplatform-prod-eastus` exists).

#### C. Required Permissions
- `Contributor` on `rg-dataplatform-prod-eastus`.
- `Storage Blob Data Contributor` to inspect/manage containers.

#### D. Safe Validation Commands ($0.00 - Safe)
```bash
# 1. Validate storage account global name availability (alphanumeric, no hyphens, 3-24 chars)
az storage account check-name --name stgdataplatformeastus --query "nameAvailable"
az storage account check-name --name stgdataplatformwestus --query "nameAvailable"

# 2. Dry-run Bicep syntax and parameter validation
az deployment group validate \
  --resource-group rg-dataplatform-prod-eastus \
  --template-file infrastructure/storage/storage.bicep \
  --parameters \
    primaryLocation="eastus" \
    secondaryLocation="westus" \
    primaryStorageAccountName="stgdataplatformeastus" \
    secondaryStorageAccountName="stgdataplatformwestus" \
    storageSku="Standard_RAGRS"
```

#### E. Execution Commands (Billable Storage Resource Creation)
```bash
# Deploy Primary & Secondary Storage Accounts + Containers via Bicep
az deployment group create \
  --name "deploy-adls-storage-$(date +%Y%m%d%H%M%S)" \
  --resource-group rg-dataplatform-prod-eastus \
  --template-file infrastructure/storage/storage.bicep \
  --parameters \
    primaryLocation="eastus" \
    secondaryLocation="westus" \
    primaryStorageAccountName="stgdataplatformeastus" \
    secondaryStorageAccountName="stgdataplatformwestus" \
    storageSku="Standard_RAGRS"
```

#### F. Deployment Verification
```bash
# 1. Verify storage accounts exist and HNS is enabled
az storage account list --resource-group rg-dataplatform-prod-eastus \
  --query "[].{Name:name, Location:location, Sku:sku.name, HNS:isHnsEnabled, Status:statusOfPrimary}" -o table

# 2. Verify containers exist in primary storage account
az storage container list --account-name stgdataplatformeastus --auth-mode login --query "[].{ContainerName:name}" -o table

# 3. Verify containers exist in secondary storage account
az storage container list --account-name stgdataplatformwestus --auth-mode login --query "[].{ContainerName:name}" -o table
```

#### G. Rollback Procedure
```bash
az storage account delete --name stgdataplatformeastus --resource-group rg-dataplatform-prod-eastus --yes
az storage account delete --name stgdataplatformwestus --resource-group rg-dataplatform-prod-eastus --yes
```

---

### Phase 4: Identity & Storage Role Assignments

#### A. Phase Objective & Resources
Assigns required RBAC permissions on ADLS Gen2 storage accounts. Synapse cannot be deployed without the deploying principal having access to `curated-silver`.
- **Resources Created:** Azure RBAC Role Assignments (`Storage Blob Data Contributor`).
- **Cost Impact:** **$0.00 (RBAC role assignments are free)**.

#### B. Preceding Dependencies
- Phase 3 completed (Storage accounts and containers must exist).

#### C. Required Permissions
- `User Access Administrator` or `Role Based Access Control Administrator` on resource group or storage accounts.

#### D. Safe Validation Commands ($0.00 - Safe)
```bash
# Get the Object ID of the currently logged-in user / deployment service principal
CURRENT_USER_ID=$(az ad signed-in-user show --query id -o tsv)
echo "Current Deployer Identity Object ID: $CURRENT_USER_ID"

# Check existing role assignments on the storage accounts
az role assignment list --assignee "$CURRENT_USER_ID" --scope "/subscriptions/$(az account show --query id -o tsv)/resourceGroups/rg-dataplatform-prod-eastus/providers/Microsoft.Storage/storageAccounts/stgdataplatformeastus" -o table
```

#### E. Execution Commands ($0.00 - Safe)
```bash
# Retrieve Storage Account Resource IDs
PRIMARY_STORAGE_ID=$(az storage account show --name stgdataplatformeastus --resource-group rg-dataplatform-prod-eastus --query id -o tsv)
SECONDARY_STORAGE_ID=$(az storage account show --name stgdataplatformwestus --resource-group rg-dataplatform-prod-eastus --query id -o tsv)

# Grant 'Storage Blob Data Contributor' to the deploying identity on Primary Storage
az role assignment create \
  --role "Storage Blob Data Contributor" \
  --assignee "$CURRENT_USER_ID" \
  --scope "$PRIMARY_STORAGE_ID"

# Grant 'Storage Blob Data Contributor' to the deploying identity on Secondary Storage
az role assignment create \
  --role "Storage Blob Data Contributor" \
  --assignee "$CURRENT_USER_ID" \
  --scope "$SECONDARY_STORAGE_ID"
```

#### F. Deployment Verification
```bash
az role assignment list --assignee "$CURRENT_USER_ID" --query "[?roleDefinitionName=='Storage Blob Data Contributor'].{Role:roleDefinitionName, Scope:scope}" -o table
```

#### G. Rollback Procedure
```bash
az role assignment delete --role "Storage Blob Data Contributor" --assignee "$CURRENT_USER_ID" --scope "$PRIMARY_STORAGE_ID"
az role assignment delete --role "Storage Blob Data Contributor" --assignee "$CURRENT_USER_ID" --scope "$SECONDARY_STORAGE_ID"
```

---

### Phase 5: Synapse Analytics & Azure Databricks Workspaces Provisioning

#### A. Phase Objective & Resources
Provisions the primary and secondary analytics and lakehouse workspaces along with warm auto-pausing Spark compute.
- **Resources Created:**
  - Primary Synapse: `syn-prod-eastus-01` (East US, MSI enabled).
  - Primary Spark Pool: `spark_analytics` (Medium, 3-10 nodes, auto-pause 15m).
  - Secondary Synapse: `syn-dr-westus-01` (West US, MSI enabled).
  - Secondary Warm Spark Pool: `spark_analytics` (Standby warm compute).
  - Primary Databricks: `adb-prod-eastus-01` (East US, Premium).
  - Secondary Databricks: `adb-dr-westus-01` (West US, Premium).
  - Managed Resource Groups: `rg-adb-managed-eastus` and `rg-adb-managed-westus` (automatically provisioned by Databricks).
- **Cost Impact:** **Base workspace deployment is $0/hr. Compute is billed only when active; Spark auto-pauses after 15m idle time ($0 when paused)**.

#### B. Preceding Dependencies
- Phase 2 completed (Key Vault holds SQL admin password).
- Phase 3 completed (ADLS accounts & `curated-silver` containers exist).
- Phase 4 completed (Deployer holds `Storage Blob Data Contributor`).
- Databricks managed resource groups (`rg-adb-managed-eastus` and `rg-adb-managed-westus`) **must NOT exist yet**.

#### C. Required Permissions
- `Contributor` on `rg-dataplatform-prod-eastus`.
- `Microsoft.Resources/subscriptions/resourceGroups/write` at Subscription scope (required by Databricks to create managed resource groups).

#### D. Safe Validation Commands ($0.00 - Safe)
```bash
# 1. Verify Synapse workspace name availability
az synapse workspace check-name --name syn-prod-eastus-01 --query "{Available:nameAvailable, Reason:reason}"
az synapse workspace check-name --name syn-dr-westus-01 --query "{Available:nameAvailable, Reason:reason}"

# 2. Dry-run Bicep template validation
SQL_ADMIN_PW=$(az keyvault secret show --vault-name kv-prod-eastus-01 --name SynapseSqlPassword --query value -o tsv)

az deployment group validate \
  --resource-group rg-dataplatform-prod-eastus \
  --template-file infrastructure/deployment/workspaces.bicep \
  --parameters \
    primaryLocation="eastus" \
    secondaryLocation="westus" \
    primarySynapseName="syn-prod-eastus-01" \
    secondarySynapseName="syn-dr-westus-01" \
    primaryDatabricksName="adb-prod-eastus-01" \
    secondaryDatabricksName="adb-dr-westus-01" \
    sqlAdministratorLogin="sqladminuser" \
    sqlAdministratorLoginPassword="$SQL_ADMIN_PW"
```

#### E. Execution Commands (Provisions Workspaces)
```bash
az deployment group create \
  --name "deploy-workspaces-$(date +%Y%m%d%H%M%S)" \
  --resource-group rg-dataplatform-prod-eastus \
  --template-file infrastructure/deployment/workspaces.bicep \
  --parameters \
    primaryLocation="eastus" \
    secondaryLocation="westus" \
    primarySynapseName="syn-prod-eastus-01" \
    secondarySynapseName="syn-dr-westus-01" \
    primaryDatabricksName="adb-prod-eastus-01" \
    secondaryDatabricksName="adb-dr-westus-01" \
    sqlAdministratorLogin="sqladminuser" \
    sqlAdministratorLoginPassword="$SQL_ADMIN_PW"
```

#### F. Post-Provisioning Role Assignment (Synapse Managed Identity)
```bash
# 1. Retrieve Synapse System-Assigned Managed Identity Principal IDs
SYNAPSE_PRIMARY_MSI=$(az synapse workspace show --name syn-prod-eastus-01 --resource-group rg-dataplatform-prod-eastus --query identity.principalId -o tsv)
SYNAPSE_SECONDARY_MSI=$(az synapse workspace show --name syn-dr-westus-01 --resource-group rg-dataplatform-prod-eastus --query identity.principalId -o tsv)

# 2. Grant Synapse Primary MSI access to Primary Storage
az role assignment create \
  --role "Storage Blob Data Contributor" \
  --assignee "$SYNAPSE_PRIMARY_MSI" \
  --scope "$PRIMARY_STORAGE_ID"

# 3. Grant Synapse Secondary MSI access to Secondary Storage
az role assignment create \
  --role "Storage Blob Data Contributor" \
  --assignee "$SYNAPSE_SECONDARY_MSI" \
  --scope "$SECONDARY_STORAGE_ID"
```

#### G. Deployment Verification
```bash
# Verify Synapse Workspaces status
az synapse workspace list --resource-group rg-dataplatform-prod-eastus --query "[].{Name:name, Location:location, Status:provisioningState}" -o table

# Verify Spark Pools status
az synapse spark pool list --workspace-name syn-prod-eastus-01 --resource-group rg-dataplatform-prod-eastus --query "[].{Name:name, State:provisioningState, AutoPause:autoPause.delayInMinutes}" -o table
az synapse spark pool list --workspace-name syn-dr-westus-01 --resource-group rg-dataplatform-prod-eastus --query "[].{Name:name, State:provisioningState, AutoPause:autoPause.delayInMinutes}" -o table

# Verify Databricks Workspaces status
az databricks workspace list --resource-group rg-dataplatform-prod-eastus --query "[].{Name:name, Location:location, Sku:sku.name, State:provisioningState}" -o table
```

#### H. Rollback Procedure
```bash
az synapse workspace delete --name syn-prod-eastus-01 --resource-group rg-dataplatform-prod-eastus --yes --no-wait
az synapse workspace delete --name syn-dr-westus-01 --resource-group rg-dataplatform-prod-eastus --yes --no-wait
az databricks workspace delete --name adb-prod-eastus-01 --resource-group rg-dataplatform-prod-eastus --yes --no-wait
az databricks workspace delete --name adb-dr-westus-01 --resource-group rg-dataplatform-prod-eastus --yes --no-wait
```

---

### Phase 6: Primary Dedicated SQL Pool Provisioning

#### A. Phase Objective & Resources
Provisions the active primary data warehouse dedicated SQL pool (`sqldw_prod`) in East US.
- **Resources Created:** Dedicated SQL Pool `sqldw_prod` (`DW1000c`) inside `syn-prod-eastus-01`.
- **Cost Impact:** ⚠️ **HIGH BILLABLE IMPACT (~$15.10 / hour unpaused; ~$11,000/month if left running 24/7)**.

#### B. Preceding Dependencies
- Phase 5 completed (`syn-prod-eastus-01` must be `Online`).

#### C. Required Permissions
- `Synapse Administrator` or `Contributor` on `rg-dataplatform-prod-eastus`.

#### D. Safe Validation Commands ($0.00 - Safe)
```bash
# Check if Dedicated SQL pool already exists
az synapse sql pool show \
  --name sqldw_prod \
  --workspace-name syn-prod-eastus-01 \
  --resource-group rg-dataplatform-prod-eastus \
  --query "{Name:name, Status:status, Sku:sku.name}" -o table 2>/dev/null || echo "Pool not yet created (Safe to proceed)"
```

#### E. Execution Commands (⚠️ HIGH BILLABLE COST)
```bash
# Create Dedicated SQL Pool (DW1000c)
az synapse sql pool create \
  --name sqldw_prod \
  --workspace-name syn-prod-eastus-01 \
  --resource-group rg-dataplatform-prod-eastus \
  --performance-level "DW1000c" \
  --collation "SQL_Latin1_General_CP1_CI_AS"

# FinOps Mandatory Step: Pause Dedicated SQL Pool when not running active workloads
# (Pausing drops compute cost to $0.00/hour)
az synapse sql pool pause \
  --name sqldw_prod \
  --workspace-name syn-prod-eastus-01 \
  --resource-group rg-dataplatform-prod-eastus
```

#### F. Deployment Verification
```bash
az synapse sql pool show \
  --name sqldw_prod \
  --workspace-name syn-prod-eastus-01 \
  --resource-group rg-dataplatform-prod-eastus \
  --query "{Name:name, Status:status, Sku:sku.name, Location:location}" -o table
```

#### G. Rollback Procedure
```bash
# Drops the SQL pool to immediately cease all DWU compute charges
az synapse sql pool delete \
  --name sqldw_prod \
  --workspace-name syn-prod-eastus-01 \
  --resource-group rg-dataplatform-prod-eastus \
  --yes
```

---

### Phase 7: Azure Diagnostic Settings Streaming

#### A. Phase Objective & Resources
Connects ADLS Gen2 storage accounts and Databricks workspaces to the Log Analytics Workspace. Without diagnostic logs, Scheduled Query Rules will never receive events.
- **Resources Created:** Diagnostic Settings on `stgdataplatformeastus` (StorageBlobLogs) and `adb-prod-eastus-01` (DatabricksJobs).
- **Cost Impact:** **Low ($2.30/GB data ingested)**.

#### B. Preceding Dependencies
- Phase 2 completed (`law-dataplatform-prod` exists).
- Phase 3 completed (`stgdataplatformeastus` exists).
- Phase 5 completed (`adb-prod-eastus-01` exists).

#### C. Required Permissions
- `Monitoring Contributor` on target resources.
- `Log Analytics Contributor` on `law-dataplatform-prod`.

#### D. Safe Validation Commands ($0.00 - Safe)
```bash
# Check existing diagnostic settings on primary storage account
az monitor diagnostic-settings list --resource "$PRIMARY_STORAGE_ID/blobServices/default" -o table

# Check existing diagnostic settings on Databricks workspace
DATABRICKS_PRIMARY_ID=$(az databricks workspace show --name adb-prod-eastus-01 --resource-group rg-dataplatform-prod-eastus --query id -o tsv)
az monitor diagnostic-settings list --resource "$DATABRICKS_PRIMARY_ID" -o table
```

#### E. Execution Commands (Low Billable Impact)
```bash
LAW_RESOURCE_ID=$(az monitor log-analytics workspace show --resource-group rg-dataplatform-prod-eastus --workspace-name law-dataplatform-prod --query id -o tsv)

# 1. Enable StorageBlobLogs diagnostic stream to Log Analytics
az monitor diagnostic-settings create \
  --name "diag-storage-to-law" \
  --resource "$PRIMARY_STORAGE_ID/blobServices/default" \
  --workspace "$LAW_RESOURCE_ID" \
  --logs '[{"category": "StorageRead", "enabled": true}, {"category": "StorageWrite", "enabled": true}, {"category": "StorageDelete", "enabled": true}]' \
  --metrics '[{"category": "Transaction", "enabled": true}]'

# 2. Enable DatabricksJobs diagnostic stream to Log Analytics
az monitor diagnostic-settings create \
  --name "diag-databricks-to-law" \
  --resource "$DATABRICKS_PRIMARY_ID" \
  --workspace "$LAW_RESOURCE_ID" \
  --logs '[{"category": "jobs", "enabled": true}, {"category": "clusters", "enabled": true}]'
```

#### F. Deployment Verification
```bash
az monitor diagnostic-settings show --name "diag-storage-to-law" --resource "$PRIMARY_STORAGE_ID/blobServices/default" --query "{Name:name, LogsCount:length(logs)}" -o table
az monitor diagnostic-settings show --name "diag-databricks-to-law" --resource "$DATABRICKS_PRIMARY_ID" --query "{Name:name, LogsCount:length(logs)}" -o table
```

#### G. Rollback Procedure
```bash
az monitor diagnostic-settings delete --name "diag-storage-to-law" --resource "$PRIMARY_STORAGE_ID/blobServices/default"
az monitor diagnostic-settings delete --name "diag-databricks-to-law" --resource "$DATABRICKS_PRIMARY_ID"
```

---

### Phase 8: Azure Monitor Alerts & Action Groups Deployment

#### A. Phase Objective & Resources
Deploys real-time operational alerts for DWU consumption $> 90\%$, ADLS Gen2 geo-replication lag, and Databricks job failures.
- **Resources Created:**
  - Action Group: `ag-dataplatform-dr-ops` (Teams webhook & email receivers).
  - Metric Alert: `alert-synapse-dwu-high`.
  - Scheduled Query Rule: `alert-adls-georeplication-lag`.
  - Scheduled Query Rule: `alert-databricks-job-failure`.
- **Cost Impact:** **Minimal ($0.10/metric alert/month; $1.50/query alert/month; ~$4.00/month total)**.

#### B. Preceding Dependencies
- Phase 2 completed (Log Analytics exists).
- Phase 6 completed (`sqldw_prod` exists).
- Phase 7 completed (Diagnostic settings established).

#### C. Required Permissions
- `Monitoring Contributor` on `rg-dataplatform-prod-eastus`.

#### D. Safe Validation Commands ($0.00 - Safe)
```bash
# Validate Bicep alert template
az deployment group validate \
  --resource-group rg-dataplatform-prod-eastus \
  --template-file infrastructure/monitoring/alerts.bicep \
  --parameters \
    synapseWorkspaceName="syn-prod-eastus-01" \
    sqlPoolName="sqldw_prod" \
    storageAccountName="stgdataplatformeastus" \
    logAnalyticsWorkspaceId="$LAW_RESOURCE_ID" \
    teamsWebhookUrl="https://outlook.office.com/webhook/test-webhook"
```

#### E. Execution Commands (Minimal Billable Impact)
```bash
az deployment group create \
  --name "deploy-alerts-$(date +%Y%m%d%H%M%S)" \
  --resource-group rg-dataplatform-prod-eastus \
  --template-file infrastructure/monitoring/alerts.bicep \
  --parameters \
    synapseWorkspaceName="syn-prod-eastus-01" \
    sqlPoolName="sqldw_prod" \
    storageAccountName="stgdataplatformeastus" \
    logAnalyticsWorkspaceId="$LAW_RESOURCE_ID" \
    teamsWebhookUrl="https://outlook.office.com/webhook/YOUR-REAL-TEAMS-WEBHOOK-URL"
```

#### F. Deployment Verification
```bash
# Verify Action Group
az monitor action-group show --name ag-dataplatform-dr-ops --resource-group rg-dataplatform-prod-eastus --query "{Name:name, ShortName:groupShortName, Enabled:enabled}" -o table

# Verify Metric Alert
az monitor metrics alert show --name alert-synapse-dwu-high --resource-group rg-dataplatform-prod-eastus --query "{Name:name, Severity:severity, Enabled:enabled}" -o table

# Verify Scheduled Query Alerts
az rest --method get --uri "https://management.azure.com/subscriptions/$(az account show --query id -o tsv)/resourceGroups/rg-dataplatform-prod-eastus/providers/Microsoft.Insights/scheduledQueryRules?api-version=2023-03-15-preview" --query "value[].{Name:name, Enabled:properties.enabled, Severity:properties.severity}" -o table
```

#### G. Rollback Procedure
```bash
az monitor metrics alert delete --name alert-synapse-dwu-high --resource-group rg-dataplatform-prod-eastus
az monitor action-group delete --name ag-dataplatform-dr-ops --resource-group rg-dataplatform-prod-eastus
# Delete Scheduled Query Rules via Azure CLI
az rest --method delete --uri "https://management.azure.com/subscriptions/$(az account show --query id -o tsv)/resourceGroups/rg-dataplatform-prod-eastus/providers/Microsoft.Insights/scheduledQueryRules/alert-adls-georeplication-lag?api-version=2023-03-15-preview"
az rest --method delete --uri "https://management.azure.com/subscriptions/$(az account show --query id -o tsv)/resourceGroups/rg-dataplatform-prod-eastus/providers/Microsoft.Insights/scheduledQueryRules/alert-databricks-job-failure?api-version=2023-03-15-preview"
```

---

## 4. Post-Deployment Operational Verification

Once all 9 phases are completed, run the automated verification scripts against live endpoints:

### 1. Synapse Backup Health Check (Every 8 Hours)
```powershell
powershell -ExecutionPolicy Bypass -File scripts/synapse/Validate-SynapseBackups.ps1 `
  -WorkspaceName "syn-prod-eastus-01" `
  -ResourceGroupName "rg-dataplatform-prod-eastus" `
  -TeamsWebhookUrl "https://outlook.office.com/webhook/..."
```

### 2. Databricks Metadata Export (Every 6 Hours)
```bash
python scripts/databricks/export_metadata.py \
  --host "https://adb-1234567890123456.7.azuredatabricks.net" \
  --token "$DATABRICKS_M2M_TOKEN" \
  --upload
```

### 3. Automated DR Verification Framework
```bash
python scripts/dr-tests/run_dr_validation.py \
  --target-pool sqldw_prod \
  --report-path reports/dr_cutover_validation_report.json
```

---

## 5. Technical Limitations & Recovery Realities

| Technology | Real Cloud Constraint | Architecture Mitigation |
| :--- | :--- | :--- |
| **Synapse Dedicated SQL Geo-Restore** | Microsoft takes geo-snapshots once per 24 hours. Nominally guarantees a 24h RPO. Restore speed ranges between 100 GB/hr and 1 TB/hr. | Real-time transactions are persisted in ADLS Gen2 Delta Lake ($\le$ 15m RPO). Synapse pipelines reload uncommitted data from Delta into the restored SQL pool. |
| **ADLS Gen2 Storage Account Failover** | Invoking storage failover permanently converts replication from RA-GRS to LRS in West US. Reverse replication back to East US is not automatic. | Failback requires re-synchronizing Delta files using AzCopy / Delta `DEEP CLONE` during a scheduled maintenance window before repointing endpoints. |
| **Unity Catalog Metastore Boundaries** | Unity Catalog metastores are bound to cloud regions and cannot natively mirror non-Delta external tables in real-time. | Scheduled automated REST export (`export_metadata.py`) dumps definitions every 6 hours into geo-redundant ADLS storage for programmatic replay. |
| **Transparent Data Encryption (TDE)** | If Customer-Managed Keys (CMK) are enabled, the secondary region Key Vault must contain the exact same cryptographic key version. | Key Vault secrets and keys are synchronized via Azure DevOps release pipelines. |

---

## 6. Comprehensive Summary Matrix

| Phase | Core Resources Provisioned | Cost Profile | Risk Level | Validation Command (Safe) | Rollback Command |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Phase 0** | Resource Providers | $0.00 | None | `az provider show -n Microsoft.Synapse` | N/A |
| **Phase 1** | `rg-dataplatform-prod-eastus`, `rg-dataplatform-dr-westus` | $0.00 | Low | `az group exists -n rg-dataplatform-prod-eastus` | `az group delete -n <rg>` |
| **Phase 2** | `law-dataplatform-prod`, `kv-prod-eastus-01`, `kv-dr-westus-01` | ~$5 - $10/mo | Low | `az keyvault check-name -n kv-prod-eastus-01` | `az keyvault delete -n <kv>` |
| **Phase 3** | `stgdataplatformeastus` (RA-GRS), `stgdataplatformwestus` (LRS) + Containers | ~$180/mo (5TB) | Low | `az deployment group validate ... storage.bicep` | `az storage account delete` |
| **Phase 4** | RBAC Storage Blob Data Contributor | $0.00 | Low | `az role assignment list --assignee <id>` | `az role assignment delete` |
| **Phase 5** | Synapse East/West & Databricks East/West Workspaces | $0/hr base (auto-pause) | Medium | `az deployment group validate ... workspaces.bicep` | `az synapse workspace delete` |
| **Phase 6** | Dedicated SQL Pool `sqldw_prod` (DW1000c) | ⚠️ **$15.10/hr** | **High** | `az synapse sql pool show ...` | `az synapse sql pool pause/delete` |
| **Phase 7** | Diagnostic Settings (Storage & Databricks -> LAW) | ~$2.30/GB | Low | `az monitor diagnostic-settings list ...` | `az monitor diagnostic-settings delete` |
| **Phase 8** | Metric Alerts, Action Group, Scheduled Query Rules | ~$4.00/mo | Low | `az deployment group validate ... alerts.bicep` | `az monitor metrics alert delete` |
