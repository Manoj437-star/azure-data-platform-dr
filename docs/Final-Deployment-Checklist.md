# Azure Data Platform DR — Final Pre-Deployment Checklist

- **Solution Target:** Multi-Region Disaster Recovery for Azure Synapse Analytics & Azure Databricks
- **Primary Region:** Azure East US (`eastus`) | **Secondary (DR) Region:** Azure West US (`westus`)
- **Evaluation Timestamp:** November 2026
- **Assessor:** Senior Azure DevOps Engineer & Cloud Architect
- **Status Classification Standard:**
  - **Completed:** Non-destructive activity executed and verified successfully in Azure.
  - **Pending:** Action is verified and ready to run, awaiting preceding prerequisite.
  - **Approval Required:** Action incurs billable cost or alters Azure tenancy state; requires user/lead approval.
  - **Blocked:** Action cannot execute until an external prerequisite or approval is satisfied.

---

## 1. Live Environment Discovery Snapshot

The following environment parameters were read directly from the authenticated Azure CLI session:

| Parameter Key | Discovered Value / State | Classification | Operational Notes |
| :--- | :--- | :---: | :--- |
| **Azure CLI Version** | `2.78.0` (Core 2.78.0, MSAL 1.34.0b1) | **Completed** | Full CLI 2.78.0 installed on Python 3.13.7 runtime. |
| **Active Identity** | `manojkumarjaiswal@devopsmaster1outlook.onmicrosoft.com` | **Completed** | Authenticated interactively via Microsoft Entra ID. |
| **Microsoft Entra Tenant** | `devopsmaster1outlook.onmicrosoft.com` | **Completed** | Discovered dynamically from active session. |
| **Subscription Name** | `Azure subscription 1` | **Completed** | Active default subscription in Azure CLI. |
| **Subscription State** | `Enabled` | **Completed** | Active and capable of hosting deployments. |
| **Primary Resource Group** | `rg-dataplatform-prod-eastus` (`eastus`) | **Completed** | Provisioned under APPR-02. Status: `Succeeded`. |
| **Secondary Resource Group**| `rg-dataplatform-dr-westus` (`westus`) | **Completed** | Provisioned under APPR-02. Status: `Succeeded`. |
| **Existing Groups in Sub** | `VisualStudioOnline-8224D39A05CD4D0484F2A58A704EA9C4` (`southindia`) | **Completed** | Non-conflicting existing Visual Studio Online group. |

---

## 2. Resource Name Availability & Validity Matrix

Global name checks were executed directly against Azure Resource Manager endpoints:

| Resource Type | Candidate Name | Global Availability | Classification | Details & Rules |
| :--- | :--- | :---: | :---: | :--- |
| **Primary ADLS Gen2** | `stgdataplatformeastus` | **AVAILABLE** (`nameAvailable: true`) | **Completed** | 21 chars, lowercase alphanumeric, valid and available globally. |
| **Secondary ADLS Gen2** | `stgdataplatformwestus` | **AVAILABLE** (`nameAvailable: true`) | **Completed** | 21 chars, lowercase alphanumeric, valid and available globally. |
| **Primary Key Vault** | `kv-prod-eastus-01` | **AVAILABLE** (`nameAvailable: true`) | **Completed** | 17 chars, alphanumeric and hyphens, valid and available globally. |
| **Secondary Key Vault** | `kv-dr-westus-01` | **AVAILABLE** (`nameAvailable: true`) | **Completed** | 15 chars, alphanumeric and hyphens, valid and available globally. |
| **Primary Synapse** | `syn-prod-eastus-01` | **AVAILABLE** (`available: true`) | **Completed** | Confirmed globally available via `az synapse workspace check-name`. |
| **Secondary Synapse** | `syn-dr-westus-01` | **AVAILABLE** (`available: true`) | **Completed** | Confirmed globally available via `az synapse workspace check-name`. |
| **Primary Databricks** | `adb-prod-eastus-01` | **VALID SYNTAX** | **Completed** | Valid format. Scoped to resource group upon creation. |
| **Secondary Databricks**| `adb-dr-westus-01` | **VALID SYNTAX** | **Completed** | Valid format. Scoped to resource group upon creation. |

---

## 3. Resource Provider Registration Status

Queried directly against active subscription `Azure subscription 1`:

| Resource Provider Namespace | Discovered State | Classification | Action Executed |
| :--- | :---: | :---: | :--- |
| `Microsoft.Storage` | `Registered` | **Completed** | Pre-existing active registration. |
| `Microsoft.OperationalInsights` | `Registered` | **Completed** | Pre-existing active registration. |
| `Microsoft.Databricks` | `Registered` | **Completed** | Pre-existing active registration. |
| `Microsoft.KeyVault` | `Registered` | **Completed** | Pre-existing active registration. |
| `Microsoft.Insights` | `Registered` | **Completed** | Pre-existing active registration. |
| `Microsoft.Synapse` | `Registered` | **Completed** | Registered under APPR-01. Verified `Registered`. |

---

## 4. Master Activity Classification Table

| Activity ID | Activity Description | Classification | Execution Outcome / Status |
| :---: | :--- | :---: | :--- |
| **ACT-01** | Discover Azure CLI authentication & tenant context | **Completed** | Discovered active account & subscription `Azure subscription 1`. |
| **ACT-02** | Check storage account global name availability | **Completed** | Both names verified globally available (`nameAvailable: true`). |
| **ACT-03** | Check Key Vault global name availability | **Completed** | Both names verified globally available (`nameAvailable: true`). |
| **ACT-04** | Check & register resource providers (APPR-01) | **Completed** | `Microsoft.Synapse` registered and confirmed `Registered`. |
| **ACT-05** | Validate Bicep and ARM templates locally | **Completed** | 26/26 unit tests passed; ARM JSON templates generated. |
| **ACT-06** | Prepare deployment parameter JSON files | **Completed** | `storage`, `workspaces`, and `alerts` parameter files created. |
| **ACT-07** | Prepare Azure DevOps OIDC configuration guide | **Completed** | Passwordless federated credential guide documented. |
| **ACT-08** | Pre-check target resource groups | **Completed** | Confirmed neither group existed prior to execution. |
| **ACT-09** | Create Resource Groups (APPR-02) | **Completed** | Created `rg-dataplatform-prod-eastus` & `rg-dataplatform-dr-westus`. |
| **ACT-10** | Verify Synapse workspace name availability | **Completed** | Verified `syn-prod-eastus-01` & `syn-dr-westus-01` (`available: true`). |
| **ACT-11** | Provision ADLS Gen2 Storage & Workspaces (APPR-03) | **Approval Required** | Strictly held pending separate user approval. |
| **ACT-12** | Provision Dedicated SQL Pool `DW1000c` (APPR-04) | **Approval Required** | Strictly held pending separate user approval. |
| **ACT-13** | Register Entra ID App Registrations for ADO OIDC | **Approval Required** | Strictly held pending separate user approval. |

---

## 5. Current Infrastructure State

```
[ APPR-01 & APPR-02 COMPLETED SUCCESSFULLY ]
- Microsoft.Synapse Provider: REGISTERED
- Primary Resource Group:     rg-dataplatform-prod-eastus (eastus) [Succeeded]
- Standby Resource Group:     rg-dataplatform-dr-westus (westus)   [Succeeded]
- All 6 candidate names:      VERIFIED GLOBALLY AVAILABLE
- Zero billable resources:    $0.00 INVOICE COST
- Next Action:                Awaiting user approval before proceeding to APPR-03
```
