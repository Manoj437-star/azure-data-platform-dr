# Azure DevOps Service Connection & OIDC Federation Guide

- **Solution Target:** Multi-Region Disaster Recovery for Azure Synapse Analytics & Azure Databricks
- **Authentication Standard:** Workload Identity Federation (OpenID Connect / OIDC)
- **Service Connections:**
  1. `sc-azure-dataplatform-prod` (Primary — East US)
  2. `sc-azure-dataplatform-dr` (Secondary / Standby — West US)
- **Variable Group:** `vg-dataplatform-credentials`
- **Security Requirement:** Zero client secrets or certificates to manage, rotate, or expire.

---

## 1. Workload Identity Federation (OIDC) Overview

Workload Identity Federation enables Azure DevOps pipelines to authenticate directly to Azure Resource Manager using short-lived OpenID Connect (OIDC) JSON Web Tokens (JWT). 

```mermaid
sequenceDiagram
    autonumber
    participant Pipeline as Azure DevOps Pipeline
    participant ADO as Azure DevOps Token Service
    participant Entra as Microsoft Entra ID (Azure AD)
    participant ARM as Azure Resource Manager

    Pipeline->>ADO: 1. Request OIDC token for Service Connection
    ADO-->>Pipeline: 2. Return short-lived signed JWT token
    Pipeline->>Entra: 3. Exchange JWT token for Azure ARM OAuth access token
    Entra->>ADO: 4. Validate token issuer & subject against Federated Credential
    Entra-->>Pipeline: 5. Issue ARM access token (Bearer)
    Pipeline->>ARM: 6. Execute Azure CLI / ARM commands with access token
```

### Key Security Benefits:
- **No Stored Secrets:** No client secrets stored in Azure DevOps or Key Vault.
- **Zero Expiration Outages:** Pipelines never fail due to expired credentials.
- **Granular Least Privilege:** Scoped directly to specific Azure DevOps projects, branches, and environments.

---

## 2. Architectural Specification & Federated Credentials

### 2.1 Service Connection 1: `sc-azure-dataplatform-prod`

- **Purpose:** Exports Synapse artifacts, linked services, pipelines, and monitors production East US resources.
- **Target Scope:** Resource Group `rg-dataplatform-prod-eastus`
- **Entra ID App Registration:** `app-azure-dataplatform-ado-prod`
- **Federated Credential Parameters:**
  - **Issuer:** `https://vstoken.dev.azure.com/<AZURE_DEVOPS_ORG_ID>`
  - **Subject:** `sc://<AZURE_DEVOPS_ORG>/<AZURE_DEVOPS_PROJECT>/sc-azure-dataplatform-prod`
  - **Audience:** `api://AzureADTokenExchange`
- **Required Azure RBAC Roles:**
  - `Contributor` on `rg-dataplatform-prod-eastus`
  - `Storage Blob Data Contributor` on `stgdataplatformeastus`

### 2.2 Service Connection 2: `sc-azure-dataplatform-dr`

- **Purpose:** Deploys Synapse artifacts into standby West US workspace, parameterizes linked services, and controls trigger states.
- **Target Scope:** Resource Group `rg-dataplatform-dr-westus`
- **Entra ID App Registration:** `app-azure-dataplatform-ado-dr`
- **Federated Credential Parameters:**
  - **Issuer:** `https://vstoken.dev.azure.com/<AZURE_DEVOPS_ORG_ID>`
  - **Subject:** `sc://<AZURE_DEVOPS_ORG>/<AZURE_DEVOPS_PROJECT>/sc-azure-dataplatform-dr`
  - **Audience:** `api://AzureADTokenExchange`
- **Required Azure RBAC Roles:**
  - `Contributor` on `rg-dataplatform-dr-westus`
  - `Storage Blob Data Contributor` on `stgdataplatformwestus`

---

## 3. Step-by-Step Setup Instructions

Follow these steps using the Azure CLI and Azure DevOps Web Portal.

### Step 3.1: Retrieve Azure DevOps Organization ID

1. Open your browser and navigate to:
   `https://dev.azure.com/<YOUR_ADO_ORG>/_apis/organization?api-version=7.1-preview.1`
2. Locate the `"id"` property in the JSON output. Example: `a1b2c3d4-e5f6-7890-abcd-ef1234567890`.
3. Store this as `ADO_ORG_ID`.

### Step 3.2: Create Entra ID App Registrations & Service Principals

```bash
# Set environment variables
ADO_ORG="EnterpriseOrg"
ADO_PROJECT="DataPlatform"
ADO_ORG_ID="a1b2c3d4-e5f6-7890-abcd-ef1234567890" # Replace with actual Org GUID
SUB_ID="$(az account show --query id -o tsv)"

# -----------------------------------------------------------------------------
# 1. Primary Service Principal (East US - Prod)
# -----------------------------------------------------------------------------
PROD_APP_ID=$(az ad app create --display-name "app-azure-dataplatform-ado-prod" --query appId -o tsv)
az ad sp create --id "$PROD_APP_ID"

# Create Federated Identity Credential
az ad app federated-credential create \
  --id "$PROD_APP_ID" \
  --parameters "{
    \"name\": \"fic-ado-prod-service-connection\",
    \"issuer\": \"https://vstoken.dev.azure.com/${ADO_ORG_ID}\",
    \"subject\": \"sc://${ADO_ORG}/${ADO_PROJECT}/sc-azure-dataplatform-prod\",
    \"description\": \"OIDC federation for primary Azure DevOps service connection\",
    \"audiences\": [\"api://AzureADTokenExchange\"]
  }"

# Assign Contributor on Primary Resource Group
az role assignment create \
  --assignee "$PROD_APP_ID" \
  --role "Contributor" \
  --scope "/subscriptions/${SUB_ID}/resourceGroups/rg-dataplatform-prod-eastus"

# Assign Storage Blob Data Contributor on Primary Storage
az role assignment create \
  --assignee "$PROD_APP_ID" \
  --role "Storage Blob Data Contributor" \
  --scope "/subscriptions/${SUB_ID}/resourceGroups/rg-dataplatform-prod-eastus/providers/Microsoft.Storage/storageAccounts/stgdataplatformeastus"

# -----------------------------------------------------------------------------
# 2. Standby Service Principal (West US - DR)
# -----------------------------------------------------------------------------
DR_APP_ID=$(az ad app create --display-name "app-azure-dataplatform-ado-dr" --query appId -o tsv)
az ad sp create --id "$DR_APP_ID"

# Create Federated Identity Credential
az ad app federated-credential create \
  --id "$DR_APP_ID" \
  --parameters "{
    \"name\": \"fic-ado-dr-service-connection\",
    \"issuer\": \"https://vstoken.dev.azure.com/${ADO_ORG_ID}\",
    \"subject\": \"sc://${ADO_ORG}/${ADO_PROJECT}/sc-azure-dataplatform-dr\",
    \"description\": \"OIDC federation for secondary DR Azure DevOps service connection\",
    \"audiences\": [\"api://AzureADTokenExchange\"]
  }"

# Assign Contributor on Secondary Resource Group
az role assignment create \
  --assignee "$DR_APP_ID" \
  --role "Contributor" \
  --scope "/subscriptions/${SUB_ID}/resourceGroups/rg-dataplatform-dr-westus"

# Assign Storage Blob Data Contributor on Secondary Storage
az role assignment create \
  --assignee "$DR_APP_ID" \
  --role "Storage Blob Data Contributor" \
  --scope "/subscriptions/${SUB_ID}/resourceGroups/rg-dataplatform-dr-westus/providers/Microsoft.Storage/storageAccounts/stgdataplatformwestus"
```

### Step 3.3: Configure Service Connections in Azure DevOps Portal

1. In Azure DevOps, go to **Project Settings** > **Service connections**.
2. Click **New service connection** > select **Azure Resource Manager** > click **Next**.
3. Select **Workload Identity Federation (manual)** > click **Next**.
4. Configure Primary Connection:
   - **Connection name:** `sc-azure-dataplatform-prod`
   - **Environment:** `AzureCloud`
   - **Scope level:** `Subscription` (or `Resource group`)
   - **Subscription ID:** `<YOUR_SUBSCRIPTION_ID>`
   - **Subscription name:** `<YOUR_SUBSCRIPTION_NAME>`
   - **Service Principal Id (Application ID):** `<PROD_APP_ID>`
   - **Tenant ID:** `<YOUR_TENANT_ID>`
   - Click **Verify and save**.
5. Repeat for Standby Connection:
   - **Connection name:** `sc-azure-dataplatform-dr`
   - **Service Principal Id:** `<DR_APP_ID>`
   - Click **Verify and save**.

---

## 4. Azure DevOps Variable Group: `vg-dataplatform-credentials`

Both CI and CD pipelines (`synapse-pipeline-export.yml` and `synapse-pipeline-deploy.yml`) reference the variable group `vg-dataplatform-credentials`.

### Variable Group Configuration Matrix

In Azure DevOps, go to **Pipelines** > **Library** > **+ Variable group**:
- **Variable group name:** `vg-dataplatform-credentials`

| Variable Name | Type | Recommended Value | Purpose |
| :--- | :--- | :--- | :--- |
| `AZURE_SUBSCRIPTION_ID` | Plaintext | `<YOUR_SUBSCRIPTION_ID>` | Active subscription ID |
| `AZURE_TENANT_ID` | Plaintext | `<YOUR_TENANT_ID>` | Microsoft Entra Tenant ID |
| `PRIMARY_REGION` | Plaintext | `eastus` | Primary deployment region |
| `SECONDARY_REGION` | Plaintext | `westus` | Standby deployment region |
| `PRIMARY_RESOURCE_GROUP` | Plaintext | `rg-dataplatform-prod-eastus` | Primary resource group |
| `SECONDARY_RESOURCE_GROUP` | Plaintext | `rg-dataplatform-dr-westus` | Standby resource group |
| `PRIMARY_SYNAPSE_WORKSPACE`| Plaintext | `syn-prod-eastus-01` | Source Synapse workspace |
| `SECONDARY_SYNAPSE_WORKSPACE`| Plaintext | `syn-dr-westus-01` | Target standby Synapse workspace |
| `PRIMARY_STORAGE_ACCOUNT` | Plaintext | `stgdataplatformeastus` | Primary ADLS Gen2 store |
| `SECONDARY_STORAGE_ACCOUNT`| Plaintext | `stgdataplatformwestus` | Standby ADLS Gen2 store |
| `PRIMARY_KEY_VAULT` | Plaintext | `kv-prod-eastus-01` | Primary Key Vault |
| `SECONDARY_KEY_VAULT` | Plaintext | `kv-dr-westus-01` | Standby Key Vault |
| `TEAMS_WEBHOOK_URL` | **Secret 🔒** | `https://outlook.office.com/webhook/...` | Operations alert channel |
| `SYNAPSE_SQL_PASSWORD` | **Secret 🔒** | `[Strong Password]` | Synapse SQL admin password |

---

## 5. Pipeline Security & Approvals Governance

To prevent unauthorized or accidental deployments to the secondary DR region, configure Pipeline Environment Approvals:

1. In Azure DevOps, go to **Pipelines** > **Environments**.
2. Create environment `env-dataplatform-dr-standby`.
3. Under **Approvals and checks**, add **Approvals**:
   - Require sign-off from: `DataOps Lead`, `Disaster Recovery Coordinator`.
4. Update `synapse-pipeline-deploy.yml` deployment job to target environment `env-dataplatform-dr-standby`.

---

## 6. Pre-Execution Validation (Without Triggering Pipelines)

To verify the service connection configuration without running a deployment pipeline:

```bash
# 1. Verify that the App Registrations exist in Microsoft Entra ID
az ad app show --id "$PROD_APP_ID" --query "{AppId:appId, Name:displayName}" -o table
az ad app show --id "$DR_APP_ID" --query "{AppId:appId, Name:displayName}" -o table

# 2. Verify Federated Identity Credentials
az ad app federated-credential list --id "$PROD_APP_ID" -o table
az ad app federated-credential list --id "$DR_APP_ID" -o table

# 3. Verify Role Assignments
az role assignment list --assignee "$PROD_APP_ID" --query "[].{Role:roleDefinitionName, Scope:scope}" -o table
az role assignment list --assignee "$DR_APP_ID" --query "[].{Role:roleDefinitionName, Scope:scope}" -o table
```
