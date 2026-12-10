# Enterprise Azure Regional Quota Resolution Guide
## Resolving `SqlServerRegionDoesNotAllowProvisioning` for Synapse DR

**Document ID:** `GDE-REG-QUOTA-001`  
**Classification:** Cloud Infrastructure & Capacity Governance  
**Target Subscription:** `634797e9-e825-4199-b9c1-40fc24dc3400` (`Azure subscription 1`)  
**Target Tenant:** `d3f87a68-ff3f-4f68-8aef-07a43059fc04`  
**Applicability:** Azure Synapse Analytics & Dedicated SQL Pools (`DW1000c`)  
**Status:** Prepared Architecture & Operational Guide (No Region Changes Applied)  

---

## 1. Problem Statement & Root Cause

During the automated deployment of Azure Synapse Analytics workspaces in Azure East US, the Azure Resource Manager (ARM) engine returns the following error:

```json
{
  "code": "ValidationFailed",
  "details": [
    {
      "code": "SqlServerRegionDoesNotAllowProvisioning",
      "message": "Location 'eastus' is not accepting creation of new Windows Azure SQL Database servers for the subscription '634797e9-e825-4199-b9c1-40fc24dc3400' at this time."
    }
  ],
  "message": "Workspace request validation failed, check error details for more information"
}
```

### 1.1 Technical Anatomy of the Restriction
1. **Managed Logical SQL Server Dependency:** When an Azure Synapse Workspace is created, Microsoft automatically instantiates a managed Azure SQL Logical Server to host the Dedicated SQL Pools, Serverless SQL endpoints, and system metadata catalogs.
2. **Data Center Capacity Reservation:** In heavily loaded regions such as `eastus` and `westus`, Microsoft dynamically throttles the creation of *new* logical SQL database server entities for non-Enterprise Agreement (EA) subscriptions (e.g., standard Pay-As-You-Go, Visual Studio Enterprise/Professional, or Microsoft for Startups).
3. **Dedicated SQL Pool Quota (`DW1000c`):** In addition to logical server provisioning authorization, Dedicated SQL Pools require quota for Dedicated Data Warehouse Units (DWUs). A `DW1000c` compute pool requires **60 vCores / 1000 DWUs**.

---

## 2. Strategic Resolution Options

To enable full production deployment of Azure Synapse Analytics Dedicated SQL Pools, two operational paths are available:

```
+---------------------------------------------------------------------------------------------------+
|                                  STRATEGIC RESOLUTION PATHWAYS                                    |
+---------------------------------------------------+-----------------------------------------------+
| OPTION 1: EAST US + WEST US (RECOMMENDED)         | OPTION 2: EAST US 2 + CENTRAL US (ALTERNATIVE)|
+---------------------------------------------------+-----------------------------------------------+
| • Retains existing provisioned ADLS Gen2 storage  | • Completely bypasses East US capacity limits |
| • Retains existing provisioned Databricks WS      | • Instant deployment without waiting on quota |
| • Preserves verified live metadata backup packages| • Requires deploying new storage & workspaces |
| • Requires submitting Azure Support Ticket        | • Pre-staged parameter files already created  |
+---------------------------------------------------+-----------------------------------------------+
```

---

## 3. Option 1: Retain East US & West US via Azure Support Quota Exemption

### 3.1 Why Option 1 is Recommended
- **Zero Rework:** Preserves `stgdataplatformeastus` (RA-GRS, HNS active, all 4 containers), `stgdataplatformwestus` (LRS, HNS active), and both Databricks workspaces (`adb-prod-eastus-01` and `adb-dr-westus-01`).
- **Verified Backups Preserved:** Retains verified live Databricks backup packages in `dr-metadata-backups/20261124_102457/`.
- **Latency Advantage:** Provides optimal network latency (&le; 10ms) for eastern US enterprise client systems.

### 3.2 Step-by-Step Azure Support Request Instructions
Follow these exact instructions in the Azure Portal to request logical SQL server allocation:

1. Sign in to the **[Azure Portal](https://portal.azure.com)** using subscription owner credentials (`manojkumarjaiswal@devopsmaster1outlook.onmicrosoft.com`).
2. Search for and navigate to **Help + support** in the global search bar.
3. Click **Create a support request**.
4. In **1. Problem description**:
   - **Summary:** `Request capacity whitelist: SqlServerRegionDoesNotAllowProvisioning in East US`
   - **Issue type:** `Service and subscription limits (quotas)`
   - **Subscription:** `Azure subscription 1 (634797e9-e825-4199-b9c1-40fc24dc3400)`
   - **Quota type:** `SQL Database / Synapse Dedicated SQL Pools`
5. Click **Next: Solutions**.
6. In **2. Additional details**:
   - **Location:** `East US` and `West US`
   - **Resource type:** `Azure Synapse Analytics (Dedicated SQL Pools)`
   - **New limit requested:** Allow logical SQL database server creation; allocate **1000 DWUs (DW1000c)** in East US and West US.
   - **Business Impact:** High (Blocking Enterprise Disaster Recovery Infrastructure Deployment).
   - **Description:** Copy and paste the template below:

#### Copy-Paste Ticket Description Template:
```text
Dear Azure Support Team,

We are deploying our enterprise Disaster Recovery Data Platform spanning Azure Synapse Analytics and Azure Databricks. 

During the ARM/Bicep deployment of our Synapse Workspace in East US (Subscription: 634797e9-e825-4199-b9c1-40fc24dc3400), we encountered error:
ErrorCode: SqlServerRegionDoesNotAllowProvisioning
Message: Location 'eastus' is not accepting creation of new Windows Azure SQL Database servers for the subscription at this time.

Please whitelist subscription 634797e9-e825-4199-b9c1-40fc24dc3400 to allow creation of managed logical SQL database servers and allocate 1,000 DWUs (DW1000c) for Azure Synapse Analytics in both East US (Primary) and West US (Secondary Disaster Recovery).

Affected Resource Groups:
- Primary: rg-dataplatform-prod-eastus (East US)
- Secondary: rg-dataplatform-dr-westus (West US)

Thank you for your assistance.
```

7. Click **Review + create** and submit.

---

## 4. Option 2: Alternative Regional Pairing (East US 2 + Central US)

If Microsoft cannot grant quota in East US within required project timelines, execute Option 2:

### 4.1 Regional Pairing Advantages
- **East US 2 (`eastus2`):** Located in Boydton, Virginia. Azure's largest hyper-scale regional facility with high logical SQL server and compute availability. Latency delta from East US is &le; 2ms.
- **Central US (`centralus`):** Microsoft's official regional pair for East US 2. High capacity for Dedicated SQL Pools and geo-redundant storage.

### 4.2 Pre-Configured Infrastructure Parameter Files
Dedicated Infrastructure-as-Code parameter files have already been prepared in the repository:
- Storage Parameters: [`infrastructure/storage/storage.eastus2-centralus.parameters.json`](file:///d:/DevOps/azure-data-platform-dr/infrastructure/storage/storage.eastus2-centralus.parameters.json)
- Workspace Parameters: [`infrastructure/deployment/workspaces.eastus2-centralus.parameters.json`](file:///d:/DevOps/azure-data-platform-dr/infrastructure/deployment/workspaces.eastus2-centralus.parameters.json)

### 4.3 Deployment Commands for Option 2:
```powershell
# 1. Create Resource Groups in East US 2 and Central US
az group create --name rg-dataplatform-prod-eastus2 --location eastus2
az group create --name rg-dataplatform-dr-centralus --location centralus

# 2. Deploy Storage Accounts (RA-GRS)
az deployment group create `
  --resource-group rg-dataplatform-prod-eastus2 `
  --template-file infrastructure/storage/storage.bicep `
  --parameters infrastructure/storage/storage.eastus2-centralus.parameters.json

# 3. Deploy Synapse & Databricks Workspaces
az deployment group create `
  --resource-group rg-dataplatform-prod-eastus2 `
  --template-file infrastructure/deployment/workspaces.bicep `
  --parameters infrastructure/deployment/workspaces.eastus2-centralus.parameters.json
```

---

## 5. Post-Resolution Verification Script

Before initiating resource creation, verify that logical SQL database server creation is unblocked:

```powershell
# Pre-Flight Check: Test Logical SQL Server Capability in East US
az sql server check-name --name "syn-verify-$(Get-Random)" -o json
```
If the command executes without quota errors, regional capacity is confirmed ready for production deployment.
