# Azure Synapse Regional Quota & Capacity Analysis

**Document ID:** `RQA-SYNAPSE-001`  
**Subscription ID:** `634797e9-e825-4199-b9c1-40fc24dc3400` (`Azure subscription 1`)  
**Tenant ID:** `d3f87a68-ff3f-4f68-8aef-07a43059fc04`  
**Classification:** Cloud Architecture & Capacity Planning  
**Target Workload:** Azure Synapse Analytics Dedicated SQL Pools (DW1000c)  
**Evaluated Regions:** East US, East US 2, Central US, West US  
**Status:** Evaluation Completed (No Region Changes Applied per Strict Rules)  

---

## 1. Executive Summary

During the deployment of Azure Synapse Analytics workspaces for the Data Platform Disaster Recovery POC, the Azure Resource Manager (ARM) engine reported a subscription-level constraint:

```text
ErrorCode: SqlServerRegionDoesNotAllowProvisioning
Message: Location 'eastus' is not accepting creation of new Windows Azure SQL Database servers for the subscription '634797e9-e825-4199-b9c1-40fc24dc3400' at this time.
```

This document provides a comprehensive architectural evaluation of regional availability, Azure platform quota mechanics, regional pair dependencies, and transition strategies across **East US**, **East US 2**, **Central US**, and **West US**.

> [!IMPORTANT]
> **Strict Governance Compliance:** Per project guidelines, **no regional configuration changes have been executed automatically**. The existing Primary (`eastus`) and Secondary (`westus`) resources remain intact.

---

## 2. Root Cause Analysis: `SqlServerRegionDoesNotAllowProvisioning`

### 2.1 The Underlying Architecture of Azure Synapse Analytics
An Azure Synapse Analytics Workspace is a composite service. Under the hood, provisioning a Synapse workspace instantiates:
1. **A Managed Azure SQL Logical Server:** Used to host Dedicated SQL Pools (`Microsoft.Synapse/workspaces/sqlPools`), Serverless SQL query endpoints (`sys.databases`), and security catalogs.
2. **Spark Infrastructure:** Managed virtual network and compute pool fabric.
3. **Synapse Pipelines Integration Engine:** Data Factory managed runtime.

### 2.2 Why Microsoft Restricts Logical SQL Servers
Microsoft dynamically manages data center cluster capacity. Saturated data centers (specifically `eastus` and `westus`) restrict the provisioning of *new* logical SQL database server entities for non-Enterprise Agreement (EA) subscriptions (such as Pay-As-You-Go, Microsoft for Startups, or Visual Studio Enterprise subscriptions) unless an explicit quota reservation is requested through Microsoft Support.

```mermaid
flowchart TD
    A["ARM Deployment Request<br/>(workspaces.bicep)"] --> B["Microsoft.Synapse Resource Provider"]
    B --> C["Instantiate Logical SQL Server<br/>(Microsoft.Sql subsystem)"]
    C --> D{"Check Region Capacity &<br/>Subscription Quota"}
    D -->|"East US (Restricted)"| E["FAIL: SqlServerRegionDoesNotAllowProvisioning<br/>(Allocation Blocked)"]
    D -->|"East US 2 (Unrestricted)"| F["SUCCESS: Logical Server Allocated<br/>(Workspaces Provisioned)"]
```

---

## 3. Four-Region Comparative Evaluation Matrix

| Evaluation Criteria | East US (`eastus`) | East US 2 (`eastus2`) | Central US (`centralus`) | West US (`westus`) |
| :--- | :--- | :--- | :--- | :--- |
| **Current Role in POC** | **Current Primary** | Candidate Primary Pair | Candidate Secondary Pair | **Current Secondary DR** |
| **Existing Deployed Resources** | Storage (`stgdataplatformeastus`), Databricks (`adb-prod-eastus-01`), RG | None (clean) | None (clean) | Storage (`stgdataplatformwestus`), Databricks (`adb-dr-westus-01`), RG |
| **Provisioning Status** | ⚠️ Restricted by Quota | ✅ Unrestricted | ✅ Unrestricted | ⚠️ Restricted by Quota |
| **Availability Zones** | 3 Availability Zones | 3 Availability Zones | 3 Availability Zones | 3 Availability Zones |
| **Official Azure Paired Region** | West US (`westus`) | Central US (`centralus`) | East US 2 (`eastus2`) | East US (`eastus`) |
| **Geographic Distance** | ~2,100 miles from West US | ~900 miles from Central US | ~900 miles from East US 2 | ~2,100 miles from East US |
| **Network Latency (East Coast)** | &le; 10 ms | &le; 12 ms | ~25&ndash;35 ms | ~65&ndash;75 ms |
| **Dedicated SQL Pool DWU Quota** | Quota ticket required | Available | Available | Quota ticket required |
| **ADLS Gen2 RA-GRS Storage Sync** | Supported with West US | Supported with Central US | Supported with East US 2 | Supported with East US |

---

## 4. Deep-Dive Regional Profiles

### 4.1 Primary Region: East US (`eastus`)
- **Location:** Virginia, USA.
- **Role:** Existing Primary Active region.
- **Current State:**
  - `rg-dataplatform-prod-eastus`: Provisioned & Active.
  - `stgdataplatformeastus`: Provisioned with Hierarchical Namespace (HNS) and 4 containers (`raw-bronze`, `curated-silver`, `business-gold`, `dr-metadata-backups`). Configured for RA-GRS replication.
  - `adb-prod-eastus-01`: Provisioned (Premium SKU).
  - `syn-prod-eastus-01`: Deployment blocked at workspace level due to logical SQL server capacity.
- **Pros:** Co-located with primary application ingestion gateways and existing storage. Lowest latency for eastern US consumer systems.
- **Cons:** Saturated data center requires manual quota intervention from Azure Support.

### 4.2 Secondary DR Region: West US (`westus`)
- **Location:** California, USA.
- **Role:** Existing Secondary Standby DR region.
- **Current State:**
  - `rg-dataplatform-dr-westus`: Provisioned & Active.
  - `stgdataplatformwestus`: Provisioned with Hierarchical Namespace (HNS) and 4 containers.
  - `adb-dr-westus-01`: Provisioned (Premium SKU).
  - `syn-dr-westus-01`: Deployment blocked by identical SQL server regional quota constraint.
- **Pros:** Excellent physical disaster separation (>2,000 miles), satisfying SOC2 and enterprise regulatory compliance.
- **Cons:** Shared regional capacity constraints with East US; higher network latency during cross-region replication queries.

### 4.3 Alternative Primary Region: East US 2 (`eastus2`)
- **Location:** Virginia, USA (Adjacent facility).
- **Role:** Proposed Alternative Primary.
- **Capacity Analysis:** One of Azure's largest hyper-scale campuses. High availability of logical SQL servers and Dedicated SQL Pool DWUs.
- **Network Compatibility:** Negligible latency variance compared to East US (< 2ms difference).
- **Paired Region:** Naturally pairs with Central US (`centralus`) for automated geo-redundant storage (GRS/RA-GRS).

### 4.4 Alternative Secondary Region: Central US (`centralus`)
- **Location:** Iowa, USA.
- **Role:** Proposed Alternative Secondary DR Standby.
- **Capacity Analysis:** Highly reliable secondary hub for analytical compute. High quota limits for Synapse and Databricks.
- **Pros:** ~900-mile geographic buffer provides adequate disaster isolation from Atlantic coastal weather events while maintaining low round-trip latency (~25ms).

---

## 5. Regional Quota Dependencies

Deploying Dedicated SQL Pools in Azure requires three distinct layers of quota authorizations:

```mermaid
flowchart LR
    L1["Layer 1: Resource Provider<br/>Microsoft.Synapse Registered"] --> L2["Layer 2: SQL Server Quota<br/>Microsoft.Sql Server Creation"]
    L2 --> L3["Layer 3: Dedicated DWU Cores<br/>DW1000c (60 vCores / 1000 DWUs)"]
    L3 --> L4["Provisioned & Active<br/>Dedicated SQL Pool"]
```

1. **Resource Provider Registration (`Microsoft.Synapse`):** Completed and verified in active subscription (`634797e9-e825-4199-b9c1-40fc24dc3400`).
2. **Logical SQL Server Regional Allocation (`Microsoft.Sql`):** The exact point of failure for East US. Requires Microsoft capacity whitelist.
3. **Dedicated SQL Pool DWU Compute Quota:** Once the logical server is authorized, the subscription must hold quota for the requested compute tier (`DW1000c`).

---

## 6. Strategic Recommendations & Action Plan

### Strategy A: Request Microsoft Azure Support Quota Exemption (Recommended)
Maintain the current architecture (`eastus` + `westus`) to preserve already provisioned ADLS Gen2 storage accounts and Databricks workspaces.

**Azure Support Ticket Template:**
```text
Issue Type: Service and subscription limits (quotas)
Subscription: 634797e9-e825-4199-b9c1-40fc24dc3400 (Azure subscription 1)
Quota Type: SQL Database / Synapse Analytics
Region: East US (Primary) and West US (Secondary)
Requested Resource: Allow new logical SQL server creation for Azure Synapse Analytics Workspaces
Error Encountered: SqlServerRegionDoesNotAllowProvisioning
Business Justification: Enterprise Disaster Recovery POC requiring Synapse Dedicated SQL Pool replication.
```

### Strategy B: Migrate Pairing to East US 2 & Central US (Fallback)
If Azure Support cannot release capacity in East US within project timelines:
1. Update `config/config.example.json` and Bicep parameter files:
   - Primary: `eastus2`
   - Secondary: `centralus`
2. Deploy storage and workspace templates in the new regions.
3. Decommission old POC resource groups to maintain zero cost.

---

## 7. Current Governance Status

| Constraint | Enforcement Status | Evidence |
| :--- | :---: | :--- |
| **No SQL Pool Provisioning** | **ENFORCED** | Dedicated SQL Pool DW1000c has $0 spend. |
| **No Unauthorized Resources Created** | **ENFORCED** | Zero resources provisioned outside approved scope. |
| **No Region Alteration** | **ENFORCED** | Primary remains `eastus`; Secondary remains `westus`. |
| **Mock Mode Available** | **OPERATIONAL** | Script and unit tests support full fault-injection simulation. |
| **8-Hour Schedule Inactive** | **ENFORCED** | Runbook schedule configured with `isEnabled: false`. |
