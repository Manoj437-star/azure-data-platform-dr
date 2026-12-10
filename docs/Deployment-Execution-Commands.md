# Azure Data Platform DR — Live Deployment Execution Commands

- **Solution Target:** Multi-Region Disaster Recovery for Azure Synapse Analytics & Azure Databricks
- **Primary Region:** Azure East US (`eastus`) | **Secondary (DR) Region:** Azure West US (`westus`)
- **Execution Engine:** Azure CLI (`az`) & Azure Resource Manager (ARM / Bicep)
- **Security Rule:** Environment variables read directly from authenticated CLI session. Zero hardcoded secrets.

---

## 1. Environment Preparation (Execute Once)

Initialize your terminal session with the active subscription details:

```bash
# Set subscription context dynamically from CLI
export AZURE_SUBSCRIPTION_ID=$(az account show --query id -o tsv)
export AZURE_TENANT_ID=$(az account show --query tenantId -o tsv)
export DEPLOYER_PRINCIPAL_ID=$(az ad signed-in-user show --query id -o tsv)

echo "Active Subscription: $AZURE_SUBSCRIPTION_ID"
echo "Active Tenant:       $AZURE_TENANT_ID"
echo "Deployer Principal:  $DEPLOYER_PRINCIPAL_ID"

# Regional variables
export PRIMARY_REGION="eastus"
export SECONDARY_REGION="westus"
export PRIMARY_RG="rg-dataplatform-prod-eastus"
export SECONDARY_RG="rg-dataplatform-dr-westus"
```

---

## 2. Phase-by-Phase Deployment Commands

### Phase 0: Register Resource Providers ($0.00 — Non-billable)

```bash
# Register Microsoft.Synapse (identified as pending during discovery)
az provider register --namespace Microsoft.Synapse

# Verify registration status
az provider show --namespace Microsoft.Synapse --query "registrationState" -o tsv
```

---

### Phase 1: Create Resource Groups ($0.00 — Non-billable)

```bash
# Create East US and West US Resource Groups
az group create \
  --name "$PRIMARY_RG" \
  --location "$PRIMARY_REGION" \
  --tags Environment=POC DisasterRecovery=Primary Project=DataPlatformDR

az group create \
  --name "$SECONDARY_RG" \
  --location "$SECONDARY_REGION" \
  --tags Environment=POC DisasterRecovery=Standby Project=DataPlatformDR

# Verify existence
az group exists --name "$PRIMARY_RG"
az group exists --name "$SECONDARY_RG"
```

---

### Phase 2: Deploy Observability & Key Vaults ($0.00 Base — Minimal)

```bash
# 1. Deploy Log Analytics Workspace in Primary Region
az monitor log-analytics workspace create \
  --resource-group "$PRIMARY_RG" \
  --workspace-name "law-dataplatform-prod" \
  --location "$PRIMARY_REGION" \
  --sku PerGB2018

export LOG_ANALYTICS_RESOURCE_ID=$(az monitor log-analytics workspace show \
  --resource-group "$PRIMARY_RG" \
  --workspace-name "law-dataplatform-prod" \
  --query id -o tsv)

# 2. Deploy Primary & Secondary Key Vaults
az keyvault create \
  --name "kv-prod-eastus-01" \
  --resource-group "$PRIMARY_RG" \
  --location "$PRIMARY_REGION" \
  --enable-rbac-authorization false

az keyvault create \
  --name "kv-dr-westus-01" \
  --resource-group "$SECONDARY_RG" \
  --location "$SECONDARY_REGION" \
  --enable-rbac-authorization false

# Generate and store a strong Synapse SQL admin password in Key Vault
export SYNAPSE_SQL_PASSWORD=$(openssl rand -base64 16)P@ss1!
az keyvault secret set --vault-name "kv-prod-eastus-01" --name "synapse-sql-admin-password" --value "$SYNAPSE_SQL_PASSWORD"
```

---

### Phase 3: Deploy ADLS Gen2 Storage Infrastructure (~$0.66/month)

```bash
# Validate Storage ARM Template via What-If (Safe - $0.00)
az deployment group what-if \
  --resource-group "$PRIMARY_RG" \
  --template-file infrastructure/storage/storage-template.json \
  --parameters infrastructure/storage/storage.parameters.json

# Execute Storage Deployment
az deployment group create \
  --resource-group "$PRIMARY_RG" \
  --name "deploy-adls-storage" \
  --template-file infrastructure/storage/storage-template.json \
  --parameters infrastructure/storage/storage.parameters.json

# Verify 4 containers created on primary and secondary storage
az storage container list --account-name stgdataplatformeastus --auth-mode login --query "[].name" -o tsv
az storage container list --account-name stgdataplatformwestus --auth-mode login --query "[].name" -o tsv
```

---

### Phase 4: Assign Storage RBAC Roles ($0.00 — Non-billable)

```bash
# Assign Storage Blob Data Contributor on Primary Storage
az role assignment create \
  --assignee "$DEPLOYER_PRINCIPAL_ID" \
  --role "Storage Blob Data Contributor" \
  --scope "/subscriptions/${AZURE_SUBSCRIPTION_ID}/resourceGroups/${PRIMARY_RG}/providers/Microsoft.Storage/storageAccounts/stgdataplatformeastus"

# Assign Storage Blob Data Contributor on Secondary Storage
az role assignment create \
  --assignee "$DEPLOYER_PRINCIPAL_ID" \
  --role "Storage Blob Data Contributor" \
  --scope "/subscriptions/${AZURE_SUBSCRIPTION_ID}/resourceGroups/${SECONDARY_RG}/providers/Microsoft.Storage/storageAccounts/stgdataplatformwestus"
```

---

### Phase 5: Deploy Synapse & Databricks Workspaces ($0.00 Idle Base)

```bash
# Retrieve stored SQL password from Key Vault
export SQL_PASS=$(az keyvault secret show --vault-name "kv-prod-eastus-01" --name "synapse-sql-admin-password" --query value -o tsv)

# Deploy Workspaces Template
az deployment group create \
  --resource-group "$PRIMARY_RG" \
  --name "deploy-workspaces" \
  --template-file infrastructure/deployment/workspaces-template.json \
  --parameters \
      primaryLocation=eastus \
      secondaryLocation=westus \
      primarySynapseName=syn-prod-eastus-01 \
      secondarySynapseName=syn-dr-westus-01 \
      primaryDatabricksName=adb-prod-eastus-01 \
      secondaryDatabricksName=adb-dr-westus-01 \
      defaultDataLakeStorageAccountUrl="https://stgdataplatformeastus.dfs.core.windows.net" \
      sqlAdministratorLogin="sqladminuser" \
      sqlAdministratorLoginPassword="$SQL_PASS"

# Grant Synapse Managed Identities lake access
export SYN_EAST_MI=$(az synapse workspace show -g "$PRIMARY_RG" -n syn-prod-eastus-01 --query "identity.principalId" -o tsv)
export SYN_WEST_MI=$(az synapse workspace show -g "$SECONDARY_RG" -n syn-dr-westus-01 --query "identity.principalId" -o tsv)

az role assignment create --assignee "$SYN_EAST_MI" --role "Storage Blob Data Contributor" \
  --scope "/subscriptions/${AZURE_SUBSCRIPTION_ID}/resourceGroups/${PRIMARY_RG}/providers/Microsoft.Storage/storageAccounts/stgdataplatformeastus"

az role assignment create --assignee "$SYN_WEST_MI" --role "Storage Blob Data Contributor" \
  --scope "/subscriptions/${AZURE_SUBSCRIPTION_ID}/resourceGroups/${SECONDARY_RG}/providers/Microsoft.Storage/storageAccounts/stgdataplatformwestus"
```

---

### Phase 6: Validate and IMMEDIATELY PAUSE Dedicated SQL Pool (FinOps Critical!)

```bash
# 1. Verify sqldw_prod state
az synapse sql pool show \
  --workspace-name syn-prod-eastus-01 \
  --name sqldw_prod \
  --resource-group "$PRIMARY_RG" \
  --query "{Name:name, Status:status, SKU:sku.name}" -o table

# 2. IMMEDIATELY PAUSE sqldw_prod to avoid ongoing $15.10/hour charges
az synapse sql pool pause \
  --workspace-name syn-prod-eastus-01 \
  --name sqldw_prod \
  --resource-group "$PRIMARY_RG"

# 3. Confirm status is Paused
az synapse sql pool show \
  --workspace-name syn-prod-eastus-01 \
  --name sqldw_prod \
  --resource-group "$PRIMARY_RG" \
  --query "status" -o tsv
```

---

### Phase 7: Deploy Azure Monitor Alert Rules & Action Groups (~$3.20/month)

```bash
az deployment group create \
  --resource-group "$PRIMARY_RG" \
  --name "deploy-monitoring-alerts" \
  --template-file infrastructure/monitoring/alerts-template.json \
  --parameters \
      location=eastus \
      actionGroupName="ag-dataplatform-dr-ops" \
      actionGroupShortName="DROpsAlerts" \
      alertEmailAddress="dataops-oncall@enterprise.com" \
      teamsWebhookUrl="https://outlook.office.com/webhook/placeholder-teams-webhook-url" \
      synapseWorkspaceName="syn-prod-eastus-01" \
      sqlPoolName="sqldw_prod" \
      storageAccountName="stgdataplatformeastus" \
      logAnalyticsWorkspaceId="$LOG_ANALYTICS_RESOURCE_ID"
```

---

### Phase 8: Execute Live Validation Scripts

```bash
# 1. Validate Synapse Backups
powershell -ExecutionPolicy Bypass -File scripts/synapse/Validate-SynapseBackups.ps1 \
  -SubscriptionId "$AZURE_SUBSCRIPTION_ID" \
  -ResourceGroupName "$PRIMARY_RG" \
  -WorkspaceName "syn-prod-eastus-01"

# 2. Run Databricks Metadata Export
python scripts/databricks/export_metadata.py

# 3. Run Automated DR Validation
python scripts/dr-tests/run_dr_validation.py
```
