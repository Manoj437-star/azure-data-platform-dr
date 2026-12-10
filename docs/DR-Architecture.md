# Azure Data Platform Disaster Recovery (DR) Architecture

## 1. Executive Summary & Architecture Overview

This document defines the enterprise Disaster Recovery (DR) architecture for the Modern Azure Data Platform, spanning:
- **Primary Region:** Azure East US
- **Secondary (DR) Region:** Azure West US

The architecture covers **Azure Synapse Analytics** (Dedicated SQL Pools, Spark Pools, Synapse Pipelines), **Azure Databricks** (Unity Catalog, Delta Lake storage, Cluster Policies, Workflows/Jobs), **Azure Key Vault**, **ADLS Gen2**, and **Azure DevOps CI/CD**.

### Target Service Level Objectives (SLOs)
- **Target Overall Recovery Time Objective (RTO):** $\le$ 4 Hours
- **Target Overall Recovery Point Objective (RPO):** $\le$ 8 Hours (Synapse Geo-Restore), $\le$ 6 Hours (Unity Catalog Metadata), $\le$ 15 Minutes (ADLS Gen2 Geo-Replicated Data)

---

## 2. End-to-End Regional Architecture

The primary region operates active production workloads. The secondary region maintains warm and pilot-light infrastructure ready for automated activation upon formal disaster declaration.

```mermaid
flowchart TB
    subgraph GlobalServices["Global Routing & Management Layer"]
        ATM["Azure Traffic Manager / APIM Multi-Region"]
        ADO["Azure DevOps Git & Pipelines (CI/CD)"]
        AAD["Microsoft Entra ID (Unified Identity & RBAC)"]
    end

    subgraph PrimaryRegion["Primary Region: East US (Active)"]
        direction TB
        subgraph SynapseEast["Azure Synapse Workspace: syn-prod-eastus-01"]
            DW_East["Dedicated SQL Pool (sqldw_prod)\nDW1000c - Automated Snapshots"]
            Spark_East["Spark Pool (spark_analytics)\nMin 3 / Max 10 Nodes"]
            Pipelines_East["Synapse Orchestration Pipelines\nLive Triggers & Schedules"]
        end

        subgraph DatabricksEast["Azure Databricks Workspace (East US)"]
            UC_East["Unity Catalog (corporate_dw)\nMetastore & Governance Grants"]
            Jobs_East["Databricks Production Workflows & Jobs"]
            Policies_East["Cluster Policies & Compute Templates"]
        end

        subgraph StorageEast["ADLS Gen2: stgdataplatformeastus"]
            Bronze_East["raw-bronze"]
            Silver_East["curated-silver (Delta)"]
            Gold_East["business-gold (Delta)"]
            MetaBackup_East["dr-metadata-backups"]
        end

        KV_East["Key Vault: kv-prod-eastus-01"]
    end

    subgraph SecondaryRegion["Secondary Region: West US (Standby / Warm DR)"]
        direction TB
        subgraph SynapseWest["Azure Synapse Workspace: syn-dr-westus-01"]
            DW_West["Dedicated SQL Pool (sqldw_dr)\nProvisioned on Failover via Geo-Restore"]
            Spark_West["Spark Pool (spark_analytics)\nPre-provisioned Warm / 0-scale"]
            Pipelines_West["Synapse Standby Pipelines\nGit-deployed / Triggers Paused"]
        end

        subgraph DatabricksWest["Azure Databricks Workspace (West US)"]
            UC_West["Unity Catalog (corporate_dw)\nRestored via JSON Definitions & Grants"]
            Jobs_West["Standby Databricks Workflows\nSchedules Paused Until Failover"]
            Policies_West["Restored Cluster Policies"]
        end

        subgraph StorageWest["ADLS Gen2: stgdataplatformwestus"]
            Bronze_West["raw-bronze (Secondary replica)"]
            Silver_West["curated-silver (Delta replica)"]
            Gold_West["business-gold (Delta replica)"]
            MetaBackup_West["dr-metadata-backups (Replicated)"]
        end

        KV_West["Key Vault: kv-dr-westus-01"]
    end

    %% Connectivity & Replication lines
    ATM -->|Active Traffic| SynapseEast
    ATM -.->|Failover Traffic| SynapseWest
    ADO -->|Continuous Deployment| SynapseEast
    ADO -->|Git Linked Deployment| SynapseWest

    StorageEast == "Async Geo-Replication (RA-GRS)" ==> StorageWest
    DW_East == "Automated Daily Geo-Backups (Paired Region)" ==> DW_West
    DatabricksEast == "6-Hour Metadata Sync & Delta Deep Clone" ==> DatabricksWest
    KV_East == "DevOps Secret Sync / ARM Template" ==> KV_West
```

---

## 3. Azure Synapse Analytics DR Strategy

### 3.1 Dedicated SQL Pools (Architecture & Mechanics)
Dedicated SQL Pool (formerly SQL DW) provides native disaster recovery through **Automated Restore Points** and **Geo-backups**:
1. **Local Restore Points:** Built-in automated snapshots created throughout the day with an 8-hour retention of automatic restore points, kept for 7 days.
2. **Geo-backups:** Once every 24 hours, Azure automatically takes a snapshot and replicates it to the paired secondary region (West US). The RPO for geo-restore is standardly 24 hours (Microsoft SLA), with an operational target of 8-12 hours depending on Azure internal snapshot cadence.
3. **Geo-Restore Process:** In the event of an East US outage, the secondary Synapse workspace (`syn-dr-westus-01`) issues a `RESTORE DATABASE` command against the latest geo-replicated recovery point of `sqldw_prod`.
4. **Validation Routine:** Automated PowerShell validation (`Validate-SynapseBackups.ps1`) runs every 8 hours to verify the presence, age, and health of restore points, triggering Microsoft Teams alerts upon SLA violations.

### 3.2 Spark Pools & Artifacts
1. **Compute Topology:** Spark pools are compute-only and stateless. The standby workspace in West US has an identical Spark pool (`spark_analytics`) configured via Bicep/Terraform with minimum nodes set to 0 or 3 with aggressive auto-pause (15 minutes).
2. **Libraries and Notebooks:** Spark notebooks and custom wheel libraries are stored in Git and synchronized to the secondary ADLS workspace filesystem.

### 3.3 Synapse Pipelines & Orchestration
1. **Source of Truth:** Synapse Workspace artifacts (pipelines, datasets, linked services, triggers) are connected to an Azure DevOps Git repository (`synapse-artifacts`).
2. **CI/CD Deployment:** Upon code merge or DR activation, Azure DevOps release pipelines (`synapse-pipeline-deploy.yml`) deploy the exact JSON definitions to `syn-dr-westus-01`.
3. **Trigger Management:** Triggers in the secondary workspace are deployed in a `Paused/Stopped` state to prevent duplicate downstream execution until failover declaration.

### 3.4 Traffic Abstraction & API Management
- Client applications, Power BI gateways, and downstream systems connect via an **Azure API Management (APIM)** gateway or **Azure Traffic Manager / Private Endpoint DNS forwarder**.
- Upon failover, DNS CNAME or APIM backend routing is shifted from `syn-prod-eastus-01.sql.azuresynapse.net` to `syn-dr-westus-01.sql.azuresynapse.net`.

```mermaid
flowchart TD
    subgraph PrimarySynapse["Primary Synapse: East US"]
        A1["Active Dedicated SQL Pool\n(sqldw_prod)"]
        A2["Automatic Snapshots\n(Every 8 Hours)"]
        A3["Automated Validation Script\n(Validate-SynapseBackups.ps1)"]
        A4["Git-Integrated Pipelines\n(Active Schedules)"]
        A1 --> A2 --> A3
    end

    subgraph GeoReplication["Azure Backbone Geo-Replication"]
        B1["Geo-Backup Snapshot\n(Replicated to West US Paired Region)"]
        B2["Teams Webhook Alerting\n(On SLA Breach)"]
        A2 ==> B1
        A3 -->|If SLA Breached| B2
    end

    subgraph StandbySynapse["Standby Synapse: West US"]
        C1["Standby Workspace\n(syn-dr-westus-01)"]
        C2["Restore Invocation\n(az synapse sql pool create --as-sub-resource)"]
        C3["Restored SQL Pool\n(sqldw_prod_restored)"]
        C4["CI/CD Redeployment\n(synapse-pipeline-deploy.yml)"]
        C5["Activate Schedules & Triggers"]
        B1 -.->|Trigger Geo-Restore| C2
        C1 --> C2 --> C3
        C4 --> C1
        C3 --> C5
    end
```

---

## 4. Azure Databricks Disaster Recovery Strategy

### 4.1 Distinction Between Metadata & Data Recovery
A resilient Databricks DR strategy separates **Data Plane** (Delta Lake files in ADLS Gen2) from **Control Plane / Governance Metadata** (Unity Catalog metastore, schemas, tables, permissions, cluster policies, and job workflows).

| Layer | Component | Recovery Strategy | RPO | RTO |
| :--- | :--- | :--- | :--- | :--- |
| **Data Plane** | Delta Lake tables (Bronze/Silver/Gold) | ADLS Gen2 Read-Access Geo-Redundant Storage (RA-GRS) + Delta `DEEP CLONE` across regions | $\le$ 15 min | $\le$ 30 min |
| **Governance** | Unity Catalog (Catalogs, Schemas, Tables) | Scheduled automated REST export (`export_metadata.py`) to JSON + replay scripts | $\le$ 6 hours | $\le$ 45 min |
| **Permissions** | Unity Catalog Grants & Access Control | Exported ACL/Grant matrices mapped to Entra ID groups, re-applied via REST | $\le$ 6 hours | $\le$ 15 min |
| **Compute Config** | Cluster Policies & Init Scripts | Exported JSON definitions versioned in Git & deployed via Databricks CLI | Static (Git) | $\le$ 15 min |
| **Orchestration** | Databricks Workflows / Jobs | Exported multi-task job JSON definitions synchronized to secondary workspace | $\le$ 6 hours | $\le$ 30 min |
| **Secrets** | Key Vault Secrets & Scopes | Azure DevOps Key Vault synchronization pipeline + Secret Scope replica | $\le$ 1 hour | $\le$ 15 min |

```mermaid
flowchart TD
    subgraph PrimaryDatabricks["Primary Databricks (East US)"]
        UC["Unity Catalog Metastore"]
        Pol["Cluster Policies"]
        Jobs["Databricks Workflows"]
        ExportCron["Cron Job: export_metadata.py\n(Runs Every 6 Hours)"]
        UC --> ExportCron
        Pol --> ExportCron
        Jobs --> ExportCron
    end

    subgraph StorageReplication["ADLS Gen2 Storage Layer"]
        ADLS_East["Primary ADLS Gen2\n(stgdataplatformeastus)"]
        ADLS_Backup["dr-metadata-backups/databricks/"]
        ADLS_West["Secondary ADLS Gen2\n(stgdataplatformwestus)"]
        ExportCron -->|Write JSON Manifests| ADLS_Backup
        ADLS_Backup --> ADLS_East
        ADLS_East == "Azure Storage RA-GRS Async Replication" ==> ADLS_West
    end

    subgraph SecondaryDatabricks["Secondary Databricks (West US)"]
        TargetUC["Standby Metastore (Unity Catalog)"]
        TargetPol["Restored Cluster Policies"]
        TargetJobs["Restored Jobs (Paused State)"]
        RestoreDriver["Automated DR Replay Engine\n(run_dr_validation.py)"]
        ADLS_West --> RestoreDriver
        RestoreDriver --> TargetUC
        RestoreDriver --> TargetPol
        RestoreDriver --> TargetJobs
    end
```

### 4.2 Unity Catalog Metadata Backup Cadence
- An automated Databricks Job executes `export_metadata.py` every 6 hours (`0 */6 * * *`).
- The script iterates through:
  - Catalogs, Schemas, Tables, and Table Properties.
  - Principal Grants (`SELECT`, `MODIFY`, `ALL PRIVILEGES`).
  - Compute Cluster Policies.
  - Multi-task Job definitions (task dependencies, library requirements, notification destinations).
- Output is packaged into a timestamped, schema-versioned bundle (`uc_metadata_export_<timestamp>.json`) and uploaded directly to `abfss://dr-metadata-backups@stgdataplatformeastus.dfs.core.windows.net/`.

### 4.3 Delta Lake Replication Strategy
- **Baseline:** ADLS Gen2 RA-GRS (Read-Access Geo-Redundant Storage) automatically replicates object storage asynchronously from East US to West US.
- **Transactional Consistency:** For critical Silver/Gold tables requiring guaranteed write consistency across cloud partitions, Databricks Delta `DEEP CLONE` is executed periodically to write into secondary external locations:
  ```sql
  CREATE OR REPLACE TABLE westus_catalog.gold.sales_summary
  DEEP CLONE eastus_catalog.gold.sales_summary
  LOCATION 'abfss://business-gold@stgdataplatformwestus.dfs.core.windows.net/sales_summary';
  ```
- **Disaster Cutover:** During DR declaration, if storage account failover is invoked on ADLS Gen2, the secondary storage becomes read-write primary within 15 minutes.

---

## 5. Failover and Failback Flow

```mermaid
flowchart TD
    Start(["Disaster Event Detected in East US"]) --> Assess{"Incident Assessment\nOutage > 2 Hours?"}
    Assess -- "No" --> Monitor["Continue Monitoring & Standby"]
    Assess -- "Yes" --> Declare["Declare DR Activation\nIncident Commander Approval"]
    
    Declare --> Notify["Send Microsoft Teams Notification\nto Stakeholders & War Room"]
    
    subgraph FailoverExecution["Parallel Recovery Workstreams"]
        direction TB
        F1["Storage Account Failover\n(East US -> West US)"]
        F2["Synapse Dedicated SQL Geo-Restore\n(Create Pool in West US Workspace)"]
        F3["Databricks UC Metadata Replay\n(Restore Catalogs, Schemas, Grants)"]
        F4["Redeploy Synapse Pipelines via CI/CD\n(Enable Paused Triggers)"]
        F5["Restore Key Vault Secrets\n(Sync KV East -> KV West)"]
    end
    
    Notify --> FailoverExecution
    
    FailoverExecution --> Validate["Execute Automated DR Validation Framework\n(run_dr_validation.py)"]
    Validate --> ValCheck{"All Automated\nChecks Pass?"}
    ValCheck -- "Fail" --> Triage["DataOps Triages Discrepancies"]
    Triage --> Validate
    
    ValCheck -- "Pass" --> Route["Traffic Rerouting\nUpdate APIM / DNS / Power BI Gateways"]
    Route --> StandbyActive["Secondary Region West US is LIVE\nRTO Clock Stops (< 4 Hours)"]
    
    StandbyActive --> PostDR["East US Region Recovers"]
    PostDR --> FailbackPlanning["Prepare Failback Plan"]
    FailbackPlanning --> SyncDelta["Reverse Sync Delta Lake Data\n(West US -> East US)"]
    SyncDelta --> FailbackCutover["Scheduled Maintenance Window Failback"]
    FailbackCutover --> End(["Return to Normal Operations"])
```

---

## 6. Service Limitations & Recovery Matrix

| Technology | Native Limitation | Architecture Mitigation |
| :--- | :--- | :--- |
| **Synapse Dedicated SQL** | Cross-region active-active replication not supported. Geo-backup RPO is nominally 24 hours. | Pre-validated 8-hour restore points, automated validation script alerts when lag exceeds SLA, automated recovery script to accelerate RTO. |
| **Synapse Serverless SQL** | Serverless metadata is stored in workspace internal system databases and does not automatically replicate. | Data lake tables registered in Unity Catalog or regenerated via DDL scripts stored in Git. |
| **Synapse Spark** | Spark pools do not retain memory state across regions. | Stateless compute design; jobs re-run from checkpoint locations stored in geo-redundant ADLS Gen2. |
| **Unity Catalog Metastore** | Metastore is bound to an Azure region; cross-region multi-metastore linking is limited. | Programmatic metadata extraction and replay via Databricks REST API into secondary metastore. |
| **Delta Lake Storage** | Azure Storage async replication has 5-15 minute lag; uncommitted Delta transactions can occur during sudden regional crash. | Transaction log validation upon restore; Delta `FSCK` or point-in-time time-travel recovery to last known consistent commit timestamp. |
