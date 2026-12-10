# Disaster Recovery RTO and RPO Matrix

## 1. Executive Summary

This document establishes the Recovery Time Objectives (RTO) and Recovery Point Objectives (RPO) for each architectural component of the Azure Data Platform across East US (Primary) and West US (Secondary).

- **Global Target RTO:** 4.0 Hours (240 Minutes)
- **Global Target RPO:** 
  - Transactional Data (Delta Lake): $\le$ 15 Minutes
  - Relational Data Warehouse (Synapse Dedicated SQL): $\le$ 8 - 24 Hours
  - Governance Metadata (Unity Catalog): $\le$ 6 Hours
  - Infrastructure & Code: 0 Hours (Git versioned)

---

## 2. 4-Hour RTO Budget Breakdown

The table below outlines the sequential and parallel timeline allocations required to achieve the 4-hour recovery SLA during an East US regional outage.

| Timeline (Min) | Workstream / Activity | Primary Ownership | Execution Mode | Dependency |
| :--- | :--- | :--- | :--- | :--- |
| **00:00 - 00:15** | Incident triage, severity assessment, and DR declaration | Incident Commander / Lead Architect | Manual approval gate | Regional outage confirmation |
| **00:15 - 00:30** | Stakeholder alerts, war room setup, Teams webhook broadcast | Operations Lead | Automated / Scripted | DR Declaration |
| **00:30 - 00:45** | ADLS Gen2 Storage Account failover to West US | Cloud Platform Team | Automated via CLI/Portal | Storage team approval |
| **00:45 - 02:15** | Synapse Dedicated SQL Pool Geo-Restore (`sqldw_prod`) | Data Platform Engineer | Automated (`az synapse sql pool create`) | Storage failover initiated |
| **00:45 - 01:15** | Databricks Cluster Policies & Job Definitions Deployment | DataOps Engineer | Automated CI/CD / Databricks CLI | Workspace availability |
| **01:15 - 02:00** | Unity Catalog Metadata, Schemas, & Grants Replay | Databricks Admin | Scripted (`run_dr_validation.py`) | Databricks workspace up |
| **02:00 - 02:30** | Synapse Pipeline & Linked Services CI/CD Deployment | DevOps Engineer | Azure DevOps Release Pipeline | Synapse workspace up |
| **02:30 - 03:15** | Automated DR Testing & Schema/Row Validation | Lead QA / DataOps | Automated (`run_dr_validation.py`) | SQL Pool & UC restored |
| **03:15 - 03:45** | Application connectivity & API Management / DNS rerouting | Network / Cloud Ops | Scripted APIM / DNS update | DR validation passed |
| **03:45 - 04:00** | End-to-end smoke testing & production traffic release | All Leads | Manual verification checklist | DNS propagation complete |
| **Total: 240m** | **Full Data Platform Operational in West US** | **Target RTO SLA Met (< 4 Hours)** | | |

---

## 3. Component-Level RTO & RPO Specifications

| Tier | Component | Target RTO | Target RPO | Backup Cadence | Replication Method | Data Loss Risk Mitigation |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Tier 1** | **ADLS Gen2 (Delta Lake Data)** | 30 Min | $\le$ 15 Min | Continuous | Storage RA-GRS Asynchronous Replication | Delta transaction log recovery; Delta `DEEP CLONE` across regions for Gold marts. |
| **Tier 1** | **Synapse Dedicated SQL Pool** | 90 Min | $\le$ 8 - 24 Hours | Snapshots every 8h; Geo-backup every 24h | Azure Paired Region Geo-Backup | Automated backup monitor alerts if restore points fall behind 8h cadence. |
| **Tier 1** | **Unity Catalog Metastore** | 45 Min | $\le$ 6 Hours | REST Export every 6h | JSON bundles copied to Geo-redundant ADLS | Scheduled Databricks export job + Delta table metadata manifest sync. |
| **Tier 2** | **Unity Catalog Grants / ACLs** | 15 Min | $\le$ 6 Hours | REST Export every 6h | JSON manifest versioned in ADLS / Git | Entra ID group-based RBAC allows declarative re-granting via script. |
| **Tier 2** | **Synapse Orchestration Pipelines** | 30 Min | 0 Hours | On Git commit | Azure DevOps Git multi-region deployment | All pipelines, linked services, datasets, and triggers versioned in Git. |
| **Tier 2** | **Databricks Workflows / Jobs** | 30 Min | $\le$ 6 Hours | Export every 6h & Git repo | JSON bundles in Git & ADLS | Job definitions parameterized with workspace variables. |
| **Tier 3** | **Databricks Cluster Policies** | 15 Min | 0 Hours | On Git commit | Git repository & Databricks CLI sync | Enforced centrally via CI/CD deployment to all regional workspaces. |
| **Tier 3** | **Azure Key Vault Secrets** | 15 Min | $\le$ 1 Hour | On secret rotation | Azure DevOps Secret Sync / Dual-write | CI/CD pipeline synchronizes secret versions between primary & secondary KV. |
| **Tier 3** | **Synapse Spark Pool Compute** | 15 Min | 0 Hours (Stateless) | N/A (Stateless) | Infrastructure as Code (Bicep/ARM) | Spark pools pre-created in secondary workspace with auto-scale down to zero. |

---

## 4. RPO Gap Analysis & Edge Case Management

### 4.1 Synapse Dedicated SQL Pool
- **Standard SLA:** Microsoft guarantees daily geo-backups with up to a 24-hour RPO.
- **Operational Reality:** If East US suffers a catastrophic outage 23 hours after the last geo-snapshot, up to 23 hours of data changes in the dedicated SQL pool could be lost unless replayed.
- **Mitigation Strategy:**
  1. The automated script `Validate-SynapseBackups.ps1` runs every 8 hours to verify local and geo restore point readiness.
  2. For downstream marts requiring $\le$ 4h RPO, the raw data remains preserved in ADLS Gen2 Delta Lake ($\le$ 15 min RPO). Synapse pipelines can replay ETL transformations from the Delta bronze/silver storage into the restored SQL pool.

### 4.2 Unity Catalog Metadata
- **Limitation:** Cross-region Unity Catalog metastores currently require manual or scripted synchronization for object definitions outside of shared cloud storage.
- **Mitigation Strategy:**
  1. Automated 6-hour export writes complete catalog, schema, table definitions, and grant matrices to geo-replicated ADLS Gen2 storage.
  2. Tables are configured as External Tables pointing to ADLS Gen2 paths (`abfss://...`), meaning data itself is not restored—only the catalog pointers to the underlying Delta directories are recreated.

---

## 5. Review & Governance

This matrix is reviewed quarterly during the DR Validation exercise. Any failure to meet either RTO ($\le$ 4 hours) or RPO ($\le$ 8 hours) triggers an immediate architecture review and action item tracking in Azure DevOps.
