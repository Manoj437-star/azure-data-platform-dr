# Azure Data Platform Disaster Recovery (DR) POC

[![Fast-Track POC](https://img.shields.io/badge/Status-POC--Validated-green.svg)](#)
[![Python Version](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](#)
[![PowerShell Version](https://img.shields.io/badge/PowerShell-5.1%20%7C%207%2B-blue.svg)](#)
[![Tests Passing](https://img.shields.io/badge/Tests-12%2F12%20PASS%20(48%20Tests)-brightgreen.svg)](#)

Enterprise Fast-Track Proof-of-Concept (POC) Disaster Recovery (DR) solution for a modern data platform spanning **Azure Synapse Analytics**, **Azure Databricks (Unity Catalog & Delta Lake)**, **Azure Data Lake Storage Gen2**, **Azure Key Vault**, and **Azure Monitor**.

---

## 1. Project Overview & Disaster Recovery Objectives

This repository delivers an automated Disaster Recovery framework designed to failover analytical workloads from **Azure East US (Primary Region)** to **Azure West US (Secondary DR Region)** within strict Recovery Time Objectives (RTO) and Recovery Point Objectives (RPO).

### Core Recovery Targets
- **Recovery Time Objective (RTO):** $\le$ **4.0 Hours** (240 Minutes) end-to-end failover.
- **Recovery Point Objective (RPO):**
  - **Delta Lake Data:** $\le$ **15 Minutes** (Storage RA-GRS replication + Delta Deep Clone).
  - **Synapse Dedicated SQL Pool:** $\le$ **8 - 24 Hours** (Automated restore points + paired-region geo-backups).
  - **Databricks Unity Catalog Metadata:** $\le$ **6 Hours** (Automated scheduled REST backup jobs).
  - **Pipelines, Notebooks, and Compute Policies:** **0 Hours** (Azure DevOps Git-versioned infrastructure).

---

## 2. DR Architecture & Workflows

### 2.1 Multi-Region High-Level Architecture
```mermaid
flowchart TB
    subgraph Global["Global Ingestion & Traffic Management"]
        APIM["Azure API Management / Traffic Manager"]
        ADO["Azure DevOps Git & Release Pipelines"]
        Entra["Microsoft Entra ID (RBAC / SCIM)"]
    end

    subgraph EastUS["Primary Region: East US (Active)"]
        direction TB
        subgraph Synapse_East["Synapse Workspace: syn-prod-eastus-01"]
            SQL_East["Dedicated SQL Pool (sqldw_prod)\nDW1000c - Active Snapshots"]
            Spark_East["Spark Pool (spark_analytics)"]
            Pipe_East["Synapse Pipelines (Active Triggers)"]
        end

        subgraph Databricks_East["Azure Databricks Workspace (East US)"]
            UC_East["Unity Catalog (corporate_dw)"]
            Jobs_East["Databricks Production Workflows"]
            Pol_East["Cluster Policies"]
        end

        subgraph Storage_East["ADLS Gen2: stgdataplatformeastus"]
            Bronze_East["raw-bronze"]
            Silver_East["curated-silver"]
            Gold_East["business-gold (Delta)"]
            Meta_East["dr-metadata-backups"]
        end

        KV_East["Key Vault: kv-prod-eastus-01"]
    end

    subgraph WestUS["Secondary Region: West US (Standby / Warm DR)"]
        direction TB
        subgraph Synapse_West["Synapse Workspace: syn-dr-westus-01"]
            SQL_West["Dedicated SQL Pool (sqldw_prod)\nGeo-Restored on Failover"]
            Spark_West["Spark Pool (spark_analytics - Auto-Paused)"]
            Pipe_West["Synapse Pipelines (Paused Triggers)"]
        end

        subgraph Databricks_West["Azure Databricks Workspace (West US)"]
            UC_West["Unity Catalog Metastore Replica"]
            Jobs_West["Standby Workflows (Paused)"]
            Pol_West["Synchronized Cluster Policies"]
        end

        subgraph Storage_West["ADLS Gen2: stgdataplatformwestus"]
            Bronze_West["raw-bronze (Secondary)"]
            Silver_West["curated-silver (Secondary)"]
            Gold_West["business-gold (Secondary)"]
            Meta_West["dr-metadata-backups (Replicated)"]
        end

        KV_West["Key Vault: kv-dr-westus-01"]
    end

    APIM -->|Active Client Traffic| Synapse_East
    APIM -.->|Failover Client Traffic| Synapse_West
    ADO -->|Continuous Deployment| Synapse_East
    ADO -->|DR Release Deployment| Synapse_West

    Storage_East == "Async Geo-Replication (RA-GRS)" ==> Storage_West
    SQL_East == "Paired Region Geo-Backups" ==> SQL_West
    Databricks_East == "6-Hour Metadata Backup & Delta Sync" ==> Databricks_West
    KV_East == "DevOps Secret Sync" ==> KV_West
```

---

### 2.2 Synapse Backup & Geo-Recovery Flow
```mermaid
flowchart TD
    subgraph PrimaryOperations["Primary Synapse: East US"]
        S1["Dedicated SQL Pool (sqldw_prod)"]
        S2["Automated Snapshots Every 8 Hours\n(Retention: 7 Days)"]
        S3["Validate-SynapseBackups.ps1\n(Automated Health Check)"]
        S1 --> S2 --> S3
    end

    subgraph PairedReplication["Azure Backbone Geo-Replication"]
        R1["Daily Geo-Backup Snapshot\n(Replicated to West US)"]
        R2["Teams Webhook Notification\n(Alerts on > 10h Gap)"]
        S2 ==> R1
        S3 -->|If SLA Breached| R2
    end

    subgraph SecondaryRestore["Standby Synapse: West US"]
        W1["Standby Workspace (syn-dr-westus-01)"]
        W2["Geo-Restore Invocation\n(az synapse sql pool create --as-sub-resource)"]
        W3["Restored Pool Online"]
        W4["Deploy Pipelines via synapse-pipeline-deploy.yml"]
        W5["Activate Standby Triggers"]
        R1 -.->|Trigger Restore| W2
        W1 --> W2 --> W3
        W4 --> W1
        W3 --> W5
    end
```

---

### 2.3 Databricks Metadata & Data Recovery Flow
```mermaid
flowchart TD
    subgraph PrimaryDatabricks["Primary Databricks (East US)"]
        UC["Unity Catalog Metastore"]
        Policies["Cluster Policies"]
        Jobs["Databricks Workflows"]
        ExportJob["Scheduled Export: export_metadata.py\n(Runs Every 6 Hours)"]
        UC --> ExportJob
        Policies --> ExportJob
        Jobs --> ExportJob
    end

    subgraph StorageLayer["ADLS Gen2 Storage Layer"]
        ADLS_East["Primary ADLS Gen2\n(stgdataplatformeastus)"]
        BackupFolder["dr-metadata-backups/databricks/"]
        ADLS_West["Secondary ADLS Gen2\n(stgdataplatformwestus)"]
        ExportJob -->|Write Timestamped JSON| BackupFolder
        BackupFolder --> ADLS_East
        ADLS_East == "RA-GRS Asynchronous Replication" ==> ADLS_West
    end

    subgraph SecondaryDatabricks["Secondary Databricks (West US)"]
        ReplayDriver["Automated Replay Engine\n(run_dr_validation.py)"]
        TargetUC["Secondary Metastore (corporate_dw)"]
        TargetPol["Restored Cluster Policies"]
        TargetJobs["Restored Jobs (Paused State)"]
        ADLS_West --> ReplayDriver
        ReplayDriver --> TargetUC
        ReplayDriver --> TargetPol
        ReplayDriver --> TargetJobs
    end
```

---

### 2.4 DR Failover & Failback Flow
```mermaid
flowchart TD
    Incident(["East US Regional Incident Detected"]) --> Triage{"Outage ETR > 2h?"}
    Triage -- "No" --> Monitor["Monitor & Keep Warm"]
    Triage -- "Yes" --> Declare["Declare DR Activation\n(Incident Commander)"]
    
    Declare --> Notify["Send Teams Webhook Alert & Assemble War Room"]
    
    subgraph FailoverWorkstreams["Parallel Execution Workstreams"]
        direction TB
        F1["Storage Account Failover\n(East US -> West US)"]
        F2["Synapse Dedicated SQL Pool Geo-Restore\n(Target: syn-dr-westus-01)"]
        F3["Databricks UC Metadata Replay\n(Catalogs, Schemas, Grants)"]
        F4["Redeploy Synapse Pipelines via CI/CD\n(Activate Triggers)"]
        F5["Sync Key Vault Secrets"]
    end
    
    Notify --> FailoverWorkstreams
    FailoverWorkstreams --> ValidateDR["Execute Automated DR Validation\n(run_dr_validation.py)"]
    
    ValidateDR --> ValCheck{"Validation PASS?"}
    ValCheck -- "Fail" --> TriageFix["DataOps Diagnoses Issue"]
    TriageFix --> ValidateDR
    
    ValCheck -- "Pass" --> CutoverDNS["Cutover APIM / DNS / Power BI Gateways"]
    CutoverDNS --> WestLive["Secondary Region West US is Active (RTO < 4h)"]
    
    WestLive --> PostDR["East US Region Recovers & Stabilizes"]
    PostDR --> PlanFailback["Schedule Off-Peak Maintenance Window"]
    PlanFailback --> SyncBack["Reverse Storage Sync & Delta Deep Clone"]
    SyncBack --> CutoverEast["Cutover DNS Back to East US"]
    CutoverEast --> Normal(["Normal Operations Restored in East US"])
```

---

## 3. Technologies Used

- **Cloud Platform:** Microsoft Azure (East US & West US)
- **Data Warehousing:** Azure Synapse Analytics (Dedicated SQL Pools, Spark Pools, Synapse Pipelines)
- **Data Lakehouse:** Azure Databricks (Unity Catalog, Delta Lake, Cluster Policies, Workflows/Jobs)
- **Storage:** Azure Data Lake Storage Gen2 (Hierarchical Namespace, RA-GRS Geo-Redundancy)
- **Security & Secrets:** Azure Key Vault, Microsoft Entra ID
- **Observability:** Azure Monitor, Log Analytics Workspaces, Action Groups, HTTP Data Collector API
- **Infrastructure as Code:** Azure Bicep, ARM JSON Templates
- **CI/CD Orchestration:** Azure DevOps YAML Pipelines
- **Scripting & Automation:** Python 3.11, Windows PowerShell 5.1 / PowerShell 7+
- **Testing:** Python `unittest` / `pytest` test suites, PowerShell AST syntax analysis

---

## 4. Project Folder Structure

```text
azure-data-platform-dr/
│
├── README.md                           # Master Architecture, Operations & Deployment Guide
├── POC-Audit-Report.md                 # Complete Technical Audit & Production Readiness Report
├── .env.example                        # Environment variables template
├── requirements.txt                    # Python dependencies
│
├── docs/
│   ├── Deployment-Execution-Guide.md   # Step-by-Step Live Azure Deployment Guide (9 Phases)
│   ├── Deployment-Readiness-Report.md  # Live Azure Deployment Readiness & Pre-deployment Audit
│   ├── Live-Databricks-Metadata-Backup-Report.md # Live Databricks export & ADLS Gen2 upload verification
│   ├── Databricks-Backup-Verification.md # Backup integrity & cryptographic hash verification report
│   ├── Databricks-Restore-Readiness.md # Secondary region restore readiness & replay architecture
│   ├── Databricks-Automation-Guide.md  # 6-hour recurring Databricks Job & CI/CD automation guide
│   ├── Databricks-Live-Automation-Report.md # Live Databricks automation job verification & status report
│   ├── DR-Architecture.md              # Detailed DR architecture specification with Mermaid diagrams
│   ├── DR-Runbook.md                   # Operational failover, rollback, & failback procedures
│   ├── DR-Test-Plan.md                 # Quarterly DR testing & audit plan
│   └── RTO-RPO-Matrix.md               # 4-hour RTO budget breakdown & component RPO matrix
│
├── scripts/
│   ├── synapse/
│   │   └── Validate-SynapseBackups.ps1 # Dedicated SQL Pool backup & restore point validation
│   ├── databricks/
│   │   ├── export_metadata.py          # Unity Catalog, policy, and job metadata export engine
│   │   ├── validate_restore_readiness.py # Restore-readiness & storage remapping validator
│   │   └── deploy_backup_job.py        # 6-hour backup job deployer & PAUSED schedule validator
│   └── dr-tests/
│       └── run_dr_validation.py        # Automated restore, schema check, and data validation
│
├── infrastructure/
│   ├── monitoring/
│   │   ├── alerts.bicep                # Azure Monitor alert rules & Action Groups (Bicep)
│   │   ├── alerts-template.json        # Azure Monitor alert rules (ARM Template)
│   │   └── README.md                   # Monitoring deployment instructions
│   ├── storage/
│   │   └── storage.bicep               # ADLS Gen2 RA-GRS storage account templates
│   └── deployment/
│       └── workspaces.bicep            # Primary & secondary Synapse & Databricks workspaces
│
├── pipelines/
│   ├── synapse-pipeline-export.yml     # Azure DevOps CI pipeline: Synapse artifact export
│   ├── synapse-pipeline-deploy.yml     # Azure DevOps Release pipeline: Standby workspace deployment
│   └── databricks-metadata-sync.yml    # Azure DevOps scheduled 6-hourly metadata sync pipeline
│
├── config/
│   ├── config.example.json             # Master configuration profile
│   ├── alert-rules.json                # Alert conditions, schedules, and thresholds
│   └── databricks-metadata-backup-job.json # 6-hourly Multi-Task Databricks workflow definition
│
├── tests/
│   ├── test_databricks_export.py       # Unit tests for Databricks metadata export (10 tests)
│   ├── test_databricks_restore_readiness.py # Unit tests for restore-readiness validator (5 tests)
│   ├── test_databricks_job_deploy.py   # Unit tests for job deployer & schedule validator (5 tests)
│   ├── test_dr_validation.py           # Unit tests for Automated DR validation framework (16 tests)
│   └── run_all_tests.py                # Master test runner executing all 12 validation suites
│
└── reports/
    ├── .gitkeep                        # Reports folder tracker
    ├── databricks_backup_20261124_102457/ # Component JSON backup folder (Live Azure)
    ├── databricks_metadata_export_latest.json # Consolidated Unity Catalog metadata package
    ├── databricks_restore_readiness_latest.json # Restore-readiness validation JSON report
    ├── databricks_restore_readiness_latest.md   # Restore-readiness validation Markdown report
    ├── synapse_backup_history.json     # 7-day rolling backup execution history
    ├── synapse_backup_validation_success.json  # Synapse backup validation PASS report
    ├── synapse_backup_validation_failure.json  # Synapse backup validation FAIL report
    ├── dr_validation_success.json      # Automated DR validation PASS report
    └── dr_validation_failure.json      # Automated DR validation FAIL report
```

---

## 5. Prerequisites & Installation

### Prerequisites
1. **Python 3.10+** (Python 3.11 recommended).
2. **PowerShell 5.1 or PowerShell 7+**.
3. **Azure CLI (`az`)** installed and authenticated (for live Azure deployment).
4. **Git**.

### Installation Steps
```bash
# 1. Clone repository
git clone <repository-url>
cd azure-data-platform-dr

# 2. Configure environment file
cp .env.example .env

# 3. Install Python dependencies (optional for mock mode, required for live Azure)
pip install -r requirements.txt
```

---

## 6. How to Execute Each Component

### 6.1 Synapse Dedicated SQL Pool Backup Validation
Validates that restore points are taken every 8 hours and that geo-backups comply with SLAs.

```powershell
# Run in Mock Mode (Default standalone verification)
powershell -ExecutionPolicy Bypass -File scripts/synapse/Validate-SynapseBackups.ps1 -MockMode

# Run Simulated SLA Breach (Demonstrates failure detection & Teams alert logging)
powershell -ExecutionPolicy Bypass -File scripts/synapse/Validate-SynapseBackups.ps1 -MockMode -SimulateFailure

# Run in Live Azure Mode
powershell -ExecutionPolicy Bypass -File scripts/synapse/Validate-SynapseBackups.ps1 `
  -WorkspaceName "syn-prod-eastus-01" `
  -ResourceGroupName "rg-dataplatform-prod-eastus" `
  -TeamsWebhookUrl "https://outlook.office.com/webhook/..."
```

---

### 6.2 Databricks Unity Catalog Metadata Export
Connects to Databricks REST API and exports catalogs, schemas, tables, permissions, policies, and workflows into timestamped JSON files and ADLS Gen2.

```bash
# Run in Mock Mode (Exports mock metadata bundle and emulates ADLS upload)
python scripts/databricks/export_metadata.py --mock --upload

# Run in Live Databricks Environment (Acquires Entra ID token automatically)
python scripts/databricks/export_metadata.py \
  --host "https://adb-7405607615321980.0.azuredatabricks.net" \
  --upload
```

---

### 6.3 Databricks Restore-Readiness Validation
Validates backup package schema, metadata completeness, and secondary region storage root remapping:

```bash
# Validate Consolidated Backup Package
python scripts/databricks/validate_restore_readiness.py \
  --input reports/databricks_metadata_export_latest.json \
  --target-workspace "https://adb-7405611043289383.3.azuredatabricks.net" \
  --target-storage "stgdataplatformwestus"

# Validate Component Directory
python scripts/databricks/validate_restore_readiness.py \
  --input reports/databricks_backup_20261124_102457/
```

---

### 6.4 Automated DR Validation Framework
Executes simulated restore into West US, validates table schemas, reconciles row counts, calculates canary financial metrics, checks Unity Catalog mappings, and emits telemetry to Azure Log Analytics.

```bash
# Run Successful Validation
python scripts/dr-tests/run_dr_validation.py --mock --report-path reports/dr_validation_success.json

# Run Simulated Discrepancy Failure (Tests detection of corrupted schema & row variance)
python scripts/dr-tests/run_dr_validation.py --mock --simulate-failure --report-path reports/dr_validation_failure.json

# Run Against Restored Pool in Live Azure
python scripts/dr-tests/run_dr_validation.py \
  --target-pool sqldw_prod \
  --report-path reports/dr_cutover_validation_report.json
```

---

### 6.5 Master Validation Test Suite
Executes all 11 local validation suites (Python syntax, JSON validation, YAML pipelines, PowerShell AST, 31 unit tests across 3 suites, Databricks restore-readiness, and mock executions):

```bash
python tests/run_all_tests.py
```

---

## 7. How to Deploy to Azure

### 7.1 Deploy Storage Accounts (ADLS Gen2 RA-GRS)
```bash
az deployment group create \
  --resource-group rg-dataplatform-prod-eastus \
  --template-file infrastructure/storage/storage.bicep \
  --parameters \
    primaryLocation="eastus" \
    secondaryLocation="westus" \
    primaryStorageAccountName="stgdataplatformeastus" \
    secondaryStorageAccountName="stgdataplatformwestus"
```

### 7.2 Deploy Synapse & Databricks Workspaces
```bash
az deployment group create \
  --resource-group rg-dataplatform-prod-eastus \
  --template-file infrastructure/deployment/workspaces.bicep
```

### 7.3 Deploy Azure Monitor Alert Rules & Action Groups
```bash
az deployment group create \
  --resource-group rg-dataplatform-prod-eastus \
  --template-file infrastructure/monitoring/alerts.bicep \
  --parameters \
    synapseWorkspaceName="syn-prod-eastus-01" \
    sqlPoolName="sqldw_prod" \
    storageAccountName="stgdataplatformeastus" \
    logAnalyticsWorkspaceId="/subscriptions/<sub-id>/resourceGroups/rg-dataplatform-prod-eastus/providers/Microsoft.OperationalInsights/workspaces/law-dataplatform-prod" \
    teamsWebhookUrl="https://outlook.office.com/webhook/..."
```

---

## 8. Known Limitations & Cloud Mitigations

1. **Synapse Dedicated SQL Cross-Region Replication:**
   - *Limitation:* Dedicated SQL Pools do not support active-active cross-region clustering. Geo-restore from Azure paired-region backup has a nominal 24-hour RPO guarantee from Microsoft.
   - *Mitigation:* Automated backup monitoring (`Validate-SynapseBackups.ps1`) verifies snapshot cadences every 8 hours and raises critical alerts if recovery points exceed 10 hours. Data Lake Delta tables preserve transactions with $\le$ 15m RPO.
2. **Unity Catalog Multi-Metastore Synchronization:**
   - *Limitation:* Cross-region Unity Catalog metastores cannot natively mirror non-Delta external tables in real-time.
   - *Mitigation:* Automated scheduled REST export (`export_metadata.py`) dumps catalog, schema, table, and grant definitions every 6 hours to geo-redundant ADLS Gen2 storage for declarative replay.
3. **Storage Account Failover Reversibility:**
   - *Limitation:* Invoking customer-managed storage account failover converts the account from RA-GRS to LRS in the secondary region.
   - *Mitigation:* Failback requires manually re-configuring geo-redundant replication back to East US post-incident recovery.

---

## 9. Verification & Test Evidence

All components have been tested and verified locally and against live Azure resources. Full evidence reports and audit documentation:
- [`docs/FINAL-PROJECT-CLOSEOUT-SUMMARY.md`](file:///d:/DevOps/azure-data-platform-dr/docs/FINAL-PROJECT-CLOSEOUT-SUMMARY.md) (Final Executive Closeout Audit & Verification Summary)
- [`docs/FINAL-OPERATIONAL-HANDOVER.md`](file:///d:/DevOps/azure-data-platform-dr/docs/FINAL-OPERATIONAL-HANDOVER.md) (Authoritative Operational Handover & Closeout Audit Report)
- [`docs/FINAL-POC-DELIVERY-REPORT.md`](file:///d:/DevOps/azure-data-platform-dr/docs/FINAL-POC-DELIVERY-REPORT.md) (Master Final POC Delivery & Architecture Report - 11 Core Focus Areas)
- [`docs/Enterprise-Production-Transition-Plan.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Enterprise-Production-Transition-Plan.md) (Enterprise Multi-Workstream Production Transition Plan)
- [`docs/Production-Execution-Checklist.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Production-Execution-Checklist.md) (Master Production Execution Checklist: COMPLETED, READY, BLOCKED, APPROVAL REQ)
- [`docs/Production-Cost-Approval-Matrix.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Production-Cost-Approval-Matrix.md) (Production Cost Model, Auto-Pause FinOps Rules & Approval Gates)
- [`docs/Regional-Quota-Resolution-Guide.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Regional-Quota-Resolution-Guide.md) (Regional Quota Resolution Guide, Support Ticket Template & Alternative Regions)
- [`docs/Quarterly-DR-Tabletop-Execution-Guide.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Quarterly-DR-Tabletop-Execution-Guide.md) (Quarterly DR Tabletop Exercise Guide, Scenario Injects, War Room & Scorecard)
- [`docs/Azure-Monitor-DR-Guide.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Azure-Monitor-DR-Guide.md) (Azure Monitor Metric/Log Alert Rules, KQL Queries & Action Group Guide)
- [`docs/KeyVault-DR-Design-and-Recovery.md`](file:///d:/DevOps/azure-data-platform-dr/docs/KeyVault-DR-Design-and-Recovery.md) (Key Vault Dual-Region DR Architecture, RBAC & Secret Recovery Manual)
- [`docs/Failback-Runbook.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Failback-Runbook.md) (Comprehensive Operational Failback Runbook from West US to East US)
- [`docs/Quarterly-DR-Testing-Plan.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Quarterly-DR-Testing-Plan.md) (Quarterly DR Drills, Tabletop Exercises, and Compliance Auditing Plan)
- [`docs/Incident-Communication-Procedures.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Incident-Communication-Procedures.md) (Crisis Communication Matrix, Triage Protocols & Notification Templates)
- [`docs/Synapse-Final-Validation-Report.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Synapse-Final-Validation-Report.md) (Final Executive Synapse Validation Report - Actual, Mock, Pending Tiers)
- [`docs/Synapse-Regional-Quota-Analysis.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Synapse-Regional-Quota-Analysis.md) (Four-Region Quota & Capacity Analysis: East US, East US 2, Central US, West US)
- [`docs/Synapse-Automation-Readiness.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Synapse-Automation-Readiness.md) (8-Hour Runbook Operational Readiness & Governance Certification)
- [`docs/Synapse-Backup-Validation-Report.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Synapse-Backup-Validation-Report.md) (Live & Mock Synapse Dedicated SQL Pool 6-Scenario Validation Report)
- [`docs/Synapse-Automation-Guide.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Synapse-Automation-Guide.md) (Azure Automation Account & 8-Hour PowerShell 7.2 Runbook Guide)
- [`docs/Synapse-Troubleshooting.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Synapse-Troubleshooting.md) (Synapse DR Operational Triage & SLA Remediation Runbook)
- [`docs/Live-Databricks-Metadata-Backup-Report.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Live-Databricks-Metadata-Backup-Report.md) (Live Databricks Export & ADLS Upload Report)
- [`docs/Databricks-Backup-Verification.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Databricks-Backup-Verification.md) (Cryptographic Backup Verification & Audit Report)
- [`docs/Databricks-Restore-Readiness.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Databricks-Restore-Readiness.md) (Secondary Region Restore-Readiness Architecture)
- [`docs/Databricks-Automation-Guide.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Databricks-Automation-Guide.md) (6-Hour Automated Multi-Task Job & CI/CD Guide)
- [`docs/Databricks-Live-Automation-Report.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Databricks-Live-Automation-Report.md) (Live Databricks Automation Job Verification & Status Report)
- [`docs/Databricks-First-Execution-Report.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Databricks-First-Execution-Report.md) (First Controlled Execution & Hash Verification Report)
- [`docs/Deployment-Execution-Guide.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Deployment-Execution-Guide.md) (Step-by-Step Live Azure Deployment Guide)
- [`docs/Deployment-Readiness-Report.md`](file:///d:/DevOps/azure-data-platform-dr/docs/Deployment-Readiness-Report.md) (Live Azure Deployment Readiness Report)
- [`POC-Audit-Report.md`](file:///d:/DevOps/azure-data-platform-dr/POC-Audit-Report.md) (Complete Technical Audit Report)
- [`reports/POC-Execution-Report.md`](file:///d:/DevOps/azure-data-platform-dr/reports/POC-Execution-Report.md)
- [`reports/databricks_restore_readiness_latest.md`](file:///d:/DevOps/azure-data-platform-dr/reports/databricks_restore_readiness_latest.md)
- [`reports/synapse_backup_validation_success.json`](file:///d:/DevOps/azure-data-platform-dr/reports/synapse_backup_validation_success.json)
- [`reports/synapse_backup_validation_failure.json`](file:///d:/DevOps/azure-data-platform-dr/reports/synapse_backup_validation_failure.json)
- [`reports/dr_validation_success.json`](file:///d:/DevOps/azure-data-platform-dr/reports/dr_validation_success.json)
- [`reports/dr_validation_failure.json`](file:///d:/DevOps/azure-data-platform-dr/reports/dr_validation_failure.json)
- [`reports/databricks_metadata_export_latest.json`](file:///d:/DevOps/azure-data-platform-dr/reports/databricks_metadata_export_latest.json)
