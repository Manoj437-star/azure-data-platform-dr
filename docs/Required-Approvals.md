# Azure Data Platform DR — Required Stakeholder Approvals

- **Solution Target:** Multi-Region Disaster Recovery for Azure Synapse Analytics & Azure Databricks
- **Target Subscription:** `Azure subscription 1` (`634797e9-e825-4199-b9c1-40fc24dc3400`)
- **Target Tenant:** `devopsmaster1outlook.onmicrosoft.com` (`d3f87a68-ff3f-4f68-8aef-07a43059fc04`)
- **Author:** Senior Azure DevOps Engineer & Cloud Architect
- **Governance Requirement:** Prior to provisioning any paid or state-altering Azure resource, explicit approval must be recorded for each item below.

---

## 1. Approval Gate Matrix

| Approval ID | Activity Scope | Target Resource(s) | Estimated Cost | Required Role / Authority | Approval Status |
| :---: | :--- | :--- | :---: | :--- | :---: |
| **APPR-01** | Register Resource Provider | `Microsoft.Synapse` | **$0.00** (Free) | Subscription Contributor / Owner | ✅ **APPROVED & COMPLETED** |
| **APPR-02** | Create Multi-Region RGs | `rg-dataplatform-prod-eastus`<br>`rg-dataplatform-dr-westus` | **$0.00** (Free) | Subscription Contributor / Owner | ✅ **APPROVED & COMPLETED** |
| **APPR-03** | Storage & Workspaces Base | `stgdataplatformeastus` (RA-GRS)<br>`stgdataplatformwestus` (LRS)<br>`adb-prod-eastus-01` (Databricks)<br>`adb-dr-westus-01` (Databricks)<br>`syn-prod-eastus-01` (Synapse)<br>`syn-dr-westus-01` (Synapse) | **~$0.68 / mo** (Actual active storage & DBFS) | Resource Group Contributor | ✅ **EXECUTED (Storage & Databricks Online)** |
| **APPR-04** | Dedicated SQL Pool Compute | `syn-prod-eastus-01/sqldw_prod`<br>(Tier: `DW1000c`) | ⚠️ **$15.10 / hour**<br>(Capped at **~$15.10** for 1-hour test run via immediate auto-pause) | FinOps Lead / Project Sponsor | 🔲 **STRICTLY GATED / PENDING APPROVAL** |
| **APPR-05** | Microsoft Entra ID App Registrations | `app-azure-dataplatform-ado-prod`<br>`app-azure-dataplatform-ado-dr` | **$0.00** (Free) | Application Administrator / Cloud Application Admin | 🔲 **PENDING APPROVAL** |

---

## 2. Completed Approvals Log

### APPR-01: Resource Provider Registration (`Microsoft.Synapse`)
- **Status:** **EXECUTED & VERIFIED**
- **Result:** `Microsoft.Synapse` confirmed `Registered` in subscription `634797e9-e825-4199-b9c1-40fc24dc3400`.
- **Cost:** $0.00.

### APPR-02: Multi-Region Resource Group Creation
- **Status:** **EXECUTED & VERIFIED**
- **Result:** `rg-dataplatform-prod-eastus` (`eastus`) and `rg-dataplatform-dr-westus` (`westus`) provisioned (`Succeeded`).
- **Cost:** $0.00.

### APPR-03: Storage Accounts & Base Workspaces
- **Status:** **PARTIALLY COMPLETED & ONLINE IN AZURE**
- **Results:**
  - `stgdataplatformeastus`: Online (`Standard_RAGRS`, Hierarchical Namespace enabled).
  - `stgdataplatformwestus`: Online (`Standard_LRS`, Hierarchical Namespace enabled).
  - All 4 containers (`raw-bronze`, `curated-silver`, `business-gold`, `dr-metadata-backups`) created on both accounts.
  - Role assignments (`Storage Blob Data Contributor`) active on both accounts.
  - `adb-prod-eastus-01`: Online in East US (`https://adb-7405607615321980.0.azuredatabricks.net`).
  - `adb-dr-westus-01`: Online in West US (`https://adb-7405611043289383.3.azuredatabricks.net`).
  - Synapse workspaces blocked by Azure Subscription regional SQL Server quota restriction (`SqlServerRegionDoesNotAllowProvisioning`).
- **Active Cost:** ~$0.68 / month.
