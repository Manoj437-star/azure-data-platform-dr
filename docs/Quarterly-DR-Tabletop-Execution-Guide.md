# Quarterly DR Tabletop Execution Guide

**Document ID:** `DR-GUIDE-TABLETOP-01`  
**Classification:** Confidential &mdash; Enterprise Operations  
**Target Architecture:** Azure Synapse Analytics & Azure Databricks Business Continuity & Disaster Recovery (BCDR)  
**Drill Frequency:** Quarterly (Q1, Q2, Q3, Q4)  
**Primary Region:** East US (`rg-dataplatform-prod-eastus`)  
**Secondary Region:** West US (`rg-dataplatform-dr-westus`)  
**Approved Secondary Failover Alternative:** East US 2 / Central US  

---

## 1. Executive Summary & Purpose

The Quarterly Disaster Recovery Tabletop Exercise is a scheduled, multi-disciplinary simulation designed to validate operational readiness, team coordination, communication protocols, and procedural runbooks during a catastrophic regional outage.

Unlike a live failover drill that disrupts production traffic, the tabletop exercise tests decision-making velocity, role clarity, recovery sequence orchestration, and technical decision gates under structured stress injects without impacting live workloads or incurring unnecessary cloud costs.

### Target Recovery Objectives

| Metric | Target SLA | Business Rationale | Verification Mechanism |
| :--- | :--- | :--- | :--- |
| **Recovery Time Objective (RTO)** | **&le; 4.0 Hours** | Maximum tolerable downtime for data pipelines and analytical reporting. | Stop-clock tracking from formal disaster declaration ($T_0$) to secondary smoke test completion. |
| **Recovery Point Objective (RPO)** | **&le; 6.0 Hours** | Maximum tolerable data/metadata loss based on automated backup schedules. | Delta between primary incident timestamp and newest verified secondary backup snapshot. |
| **Mean Time to Detect (MTTD)** | **&le; 15 Minutes** | Time from regional telemetry degradation to Azure Monitor alert firing. | Automated Metric / Log Analytics Alert Rule triggering to Action Groups. |
| **Mean Time to Acknowledge (MTTA)** | **&le; 10 Minutes** | Time from alert firing to Incident Commander acknowledging the page. | PagerDuty incident acknowledgment and War Room bridge establishment. |

---

## 2. Incident Command System (ICS) Roles & Responsibilities

The tabletop drill uses standard Incident Command System (ICS) structuring to ensure clear ownership and avoid overlapping authority.

```mermaid
flowchart TD
    IC[Incident Commander<br/>Head of DevOps / Platform Lead]
    TechLead[Technical Recovery Lead<br/>Lead Data / Cloud Architect]
    CommLead[Communications Officer<br/>Operations Manager]
    Scribe[Scribe / Timekeeper<br/>Senior DevOps Engineer]
    
    IC --> TechLead
    IC --> CommLead
    IC --> Scribe
    
    subgraph Technical Strike Team
        EngSynapse[Synapse Recovery Engineer]
        EngDatabricks[Databricks Recovery Engineer]
        EngStorage[Storage & Network Engineer]
        EngSec[Security & IAM Engineer]
    end
    
    TechLead --> EngSynapse
    TechLead --> EngDatabricks
    TechLead --> EngStorage
    TechLead --> EngSec
```

### Role Matrix

| ICS Role | Primary Assignee | Backup Assignee | Key Responsibilities During Exercise | Authority |
| :--- | :--- | :--- | :--- | :--- |
| **Incident Commander (IC)** | Platform Operations Director | Principal Cloud Architect | - Declares formal DR State.<br/>- Assesses business impact and operational risk.<br/>- Approves or vetos failover and failback actions.<br/>- Maintains command of the primary incident bridge. | Absolute veto and failover declaration authority. |
| **Technical Recovery Lead (TRL)** | Lead Cloud Architect | Staff DevOps Engineer | - Orchestrates technical recovery workstreams.<br/>- Assigns task cards to platform engineers.<br/>- Validates technical prerequisites before cutover.<br/>- Advises IC on technical risks and blockers. | Approves technical recovery steps and runbook variations. |
| **Communications Officer (CO)** | Enterprise Operations Manager | Senior Product Manager | - Broadcasts executive status updates.<br/>- Coordinates internal stakeholder notifications.<br/>- Drafts customer/partner advisories (if applicable).<br/>- Posts periodic updates to `#data-platform-dr-warroom`. | Controls all external and enterprise communications. |
| **Incident Scribe / Timekeeper** | Senior DevOps Engineer | QA / Reliability Engineer | - Records precise chronological timestamps ($T_0$, $T_1$, etc.).<br/>- Logs all decisions, approvals, and rationale.<br/>- Tracks RTO and RPO metrics in real time.<br/>- Compiles raw notes for the Post-Mortem Report. | Enforces timekeeping and logs official timeline. |
| **Synapse Recovery Engineer** | Data Warehouse Engineer | Azure Data Specialist | - Executes Synapse restore point validation.<br/>- Triggers geo-restore or secondary pool resumption.<br/>- Verifies DWU scaling and pipeline endpoint cutover. | Executes Synapse recovery runbooks. |
| **Databricks Recovery Engineer** | Databricks Platform Admin | Data Platform Engineer | - Retrieves latest verified metadata backup bundle.<br/>- Executes workspace metadata restore script.<br/>- Validates cluster policies, secrets, and job status. | Executes Databricks restore runbooks. |
| **Storage & Network Engineer** | Senior Infrastructure Engineer | Cloud Network Specialist | - Validates ADLS Gen2 geo-replication status.<br/>- Assesses Last Sync Time (LST) and calculates RPO delta.<br/>- Manages DNS cutover and Private Endpoint bindings. | Manages ADLS replication and DNS failover. |
| **Security & IAM Engineer** | Cloud Security Specialist | SecOps Lead | - Validates secondary Key Vault access policies.<br/>- Audits Managed Identity bindings and permissions.<br/>- Confirms workspace admin SSO and MFA posture. | Enforces security standards during recovery. |

---

## 3. Communication Matrix & War Room Protocols

### Notification Escalation Hierarchy

```mermaid
sequenceDiagram
    autonumber
    participant Mon as Azure Monitor / Alert Rule
    participant PD as PagerDuty / On-Call
    participant IC as Incident Commander
    participant WR as War Room Bridge (Teams)
    participant Exec as Executive Leadership
    
    Mon->>PD: High Severity Alert (Sev 1 - Regional Failure)
    PD->>IC: Page Sent (Target MTTA <= 10m)
    IC->>WR: Open Incident Bridge (#data-platform-dr-warroom)
    IC->>Exec: Initial Incident Broadcast (Template COMM-01)
    WR->>WR: Technical Assessment & Drill Execution (T0 to T+180m)
    IC->>Exec: Status Update (Hourly Cadence)
    IC->>Exec: Final Resolution & Scorecard Report
```

### Action Group Notification Channels

1. **Urgent Escalations (Sev 0 / Sev 1):**
   - **PagerDuty:** Service `Azure-DataPlatform-Critical` &rarr; Escalation Policy `DataPlatform-OnCall-Tier1`.
   - **SMS / Voice:** Direct emergency escalation to Incident Commander.
2. **War Room Bridge (Microsoft Teams):**
   - Channel: `#data-platform-dr-warroom`
   - Meeting: Recurring emergency incident bridge with live call recording and transcript capture.
3. **Executive Broadcast:**
   - Distribution List: `leadership-dataplatform@enterprise.com`, `ciso-alerts@enterprise.com`.
   - Cadence: Initial broadcast within 15 minutes of declaration; status updates every 45 minutes; resolution broadcast upon smoke test sign-off.

### Microsoft Teams Incident Card Template (Adaptive Card JSON)

When an incident is declared, the Communications Officer or automated webhook posts the following Adaptive Card to `#data-platform-dr-warroom`:

```json
{
  "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
  "type": "AdaptiveCard",
  "version": "1.4",
  "msteams": {
    "width": "Full"
  },
  "body": [
    {
      "type": "Container",
      "style": "attention",
      "bleed": true,
      "items": [
        {
          "type": "TextBlock",
          "text": "🚨 SEV-1 DR INCIDENT DECLARED: AZURE EAST US REGIONAL DEGRADATION",
          "weight": "Bolder",
          "size": "Medium",
          "color": "Attention"
        }
      ]
    },
    {
      "type": "FactSet",
      "facts": [
        { "title": "Incident ID:", "value": "DR-INC-2026-Q1-001" },
        { "title": "Incident Commander:", "value": "Platform Operations Director" },
        { "title": "Technical Lead:", "value": "Lead Cloud Architect" },
        { "title": "Affected Region:", "value": "East US (Primary)" },
        { "title": "Target DR Region:", "value": "West US (Secondary)" },
        { "title": "Declaration Time:", "value": "2026-11-24 14:00:00 UTC" },
        { "title": "Target RTO:", "value": "<= 4.0 Hours" },
        { "title": "Target RPO:", "value": "<= 6.0 Hours" }
      ]
    },
    {
      "type": "TextBlock",
      "text": "**War Room Audio Bridge:** [Join Teams Incident Bridge](https://teams.microsoft.com/l/meetup-join/incident-bridge-dr)",
      "wrap": true
    },
    {
      "type": "TextBlock",
      "text": "**Documentation:** [Failback Runbook](file:///d:/DevOps/azure-data-platform-dr/docs/Failback-Runbook.md) | [Regional Quota Guide](file:///d:/DevOps/azure-data-platform-dr/docs/Regional-Quota-Resolution-Guide.md)",
      "wrap": true
    }
  ],
  "actions": [
    {
      "type": "Action.OpenUrl",
      "title": "Open Azure Portal DR Dashboard",
      "url": "https://portal.azure.com"
    },
    {
      "type": "Action.OpenUrl",
      "title": "Acknowledge in PagerDuty",
      "url": "https://pagerduty.com"
    }
  ]
}
```

---

## 4. Chronological Scenario Injects ($T_0$ to $T + 180\text{ min}$)

The tabletop exercise simulates a catastrophic loss of Microsoft Azure East US data centers impacting compute and storage services.

```mermaid
gantt
    title Tabletop Exercise Timeline (180 Minutes Total)
    dateFormat X
    axisFormat %s min
    
    section Detection & Triage
    Inject 1 - Initial Telemetry Loss ($T_0$) :0, 15
    Inject 2 - Azure Service Health Outage ($T_{15}$) :15, 30
    
    section Strategy & Assessment
    Inject 3 - Storage RPO Assessment ($T_{30}$) :30, 45
    Inject 4 - Failover Declaration Gate ($T_{45}$) :45, 60
    
    section Technical Recovery
    Inject 5 - Storage Failover & DNS Cutover ($T_{60}$) :60, 90
    Inject 6 - Synapse Secondary Pool Recovery ($T_{90}$) :90, 120
    Inject 7 - Databricks Metadata Restoration ($T_{120}$) :120, 150
    
    section Verification & Closure
    Inject 8 - End-to-End Smoke Test & Sign-Off ($T_{150}$) :150, 180
```

### Detailed Scenario Walkthrough

#### Inject 1 ($T_0$ &mdash; 00:00): Primary Telemetry Degradation
- **Event:** Azure Monitor fires alert `Alert-Synapse-DWU-Critical` and `Alert-ADLS-ReplicationLag-EastUS`. Data ingestion pipelines report timeout errors.
- **Expected Actions:**
  1. Monitoring on-call receives Sev 1 page via PagerDuty.
  2. On-call engineer logs into Azure Portal and confirms synthetic probes failing across East US resources.
  3. Escalates to Incident Commander within 10 minutes.
- **Decision Point:** Has an outage occurred or is this transient network jitter? Scribe starts incident timer.

#### Inject 2 ($T_{15}$ &mdash; 00:15): Official Azure Service Health Confirmation
- **Event:** Azure Service Health publishes an advisory: *"Customers in East US may experience severe degradation impacting Storage, Synapse Analytics, and Azure Databricks due to power disruption at a primary facility. Estimated recovery time is unknown."*
- **Expected Actions:**
  1. Incident Commander convenes the Emergency War Room on Teams.
  2. Communications Officer issues internal status bulletin (`COMM-01`).
  3. Technical Recovery Lead dispatches technical strike team members to inspect secondary region readiness.

#### Inject 3 ($T_{30}$ &mdash; 00:30): ADLS Gen2 Geo-Replication & RPO Assessment
- **Event:** Storage Engineer queries `stgdataplatformeastus` replication telemetry:
  ```powershell
  # Query Last Sync Time (LST)
  $storage = Get-AzStorageAccount -ResourceGroupName "rg-dataplatform-prod-eastus" -Name "stgdataplatformeastus"
  $lst = $storage.GeoReplicationStats.LastSyncTime
  $rpoDeltaMinutes = (New-TimeSpan -Start $lst -End (Get-Date)).TotalMinutes
  Write-Host "Replication Status: $($storage.GeoReplicationStats.Status)"
  Write-Host "Last Sync Time: $lst (Lag: [math]::Round($rpoDeltaMinutes, 1) minutes)"
  ```
- **Simulated Condition:** LST is 42 minutes prior to $T_0$.
- **Evaluation:** $42\text{ minutes} \le 360\text{ minutes}$ (Target RPO of 6 hours). **PASS**.
- **Risk Assessment:** Unsynchronized delta data is limited to the last 42 minutes of streaming logs. Batch data partitions are fully synchronized.

#### Inject 4 ($T_{45}$ &mdash; 00:45): Formal Failover Declaration Gate
- **Event:** Incident Commander reviews the 4 Mandatory Failover Criteria:
  1. Primary region outage confirmed by Microsoft with ETTR $> 4$ hours.
  2. Business critical SLA breach imminent for daily financial reporting.
  3. Secondary region (`rg-dataplatform-dr-westus`) infrastructure is verified online.
  4. ADLS Gen2 replication lag is within the 6-hour RPO boundary.
- **Decision:** IC formally declares **STATE: REGIONAL FAILOVER AUTHORIZED**. Scribe logs approval at $T_{48}$.

#### Inject 5 ($T_{60}$ &mdash; 01:00): Storage Account Failover & DNS Realignment
- **Event:** Storage Engineer executes customer-controlled storage failover to promote West US secondary to primary:
  ```powershell
  # Initiate Account Failover (Simulated in Tabletop)
  # Invoke-AzStorageAccountFailover -ResourceGroupName "rg-dataplatform-prod-eastus" -Name "stgdataplatformeastus" -Force
  ```
- **Technical Consideration:** After failover, the secondary storage becomes primary Read-Write. Redundancy is converted to LRS. Secondary DNS records automatically resolve to West US IP ranges.
- **Elapsed Time:** 25 minutes. Current Time: $T_{85}$.

#### Inject 6 ($T_{90}$ &mdash; 01:30): Synapse Analytics Secondary Recovery
- **Event:** Synapse Engineer executes recovery sequence in `rg-dataplatform-dr-westus`:
  - *Option A (Geo-Restore from automated restore point):*
    ```powershell
    # Query available geo-backup restore points
    $points = Get-AzSynapseSqlPoolGeoBackup -WorkspaceName "syn-prod-eastus-01" -ResourceGroupName "rg-dataplatform-prod-eastus"
    # Restore to West US secondary workspace
    Restore-AzSynapseSqlPool -ResourceGroupName "rg-dataplatform-dr-westus" -WorkspaceName "syn-dr-westus-01" `
        -Name "sqlpool_dr_westus" -PerformanceLevel "DW1000c" -FromGeoBackup -ResourceId $points[0].ResourceId
    ```
  - *Option B (Pre-provisioned Standby Pool Resumption):*
    ```powershell
    Resume-AzSynapseSqlPool -ResourceGroupName "rg-dataplatform-dr-westus" -WorkspaceName "syn-dr-westus-01" -Name "syndw_dr_westus"
    ```
- **Verification:** Pool reaches `Online` status. Connectivity validated via `sqlcmd` through private endpoint.
- **Elapsed Time:** 35 minutes. Current Time: $T_{120}$.

#### Inject 7 ($T_{120}$ &mdash; 02:00): Databricks Metadata Restoration
- **Event:** Databricks Recovery Engineer restores workspace metadata into `adb-dr-westus-01`:
  1. Authenticates against West US workspace using Service Principal / Managed Identity.
  2. Fetches the latest backup bundle from `stgdataplatformeastus` container `dr-metadata-backups` (or West US mirror).
  3. Executes restore readiness validation:
     ```bash
     python scripts/databricks/validate_restore_readiness.py \
       --backup-file reports/databricks_backup_20261124_102457/consolidated_metadata_bundle.json \
       --target-workspace https://adb-secondary-westus.azuredatabricks.net \
       --mock-execute
     ```
  4. Restores cluster policies, global init scripts, secret scopes, and scheduled job definitions.
- **Elapsed Time:** 28 minutes. Current Time: $T_{148}$.

#### Inject 8 ($T_{150}$ &mdash; 02:30): End-to-End Pipeline Smoke Test & Service Sign-Off
- **Event:** Technical strike team triggers end-to-end integration tests:
  1. Trigger test pipeline job in secondary Databricks workspace.
  2. Ingest test payload into ADLS Gen2 `raw` container.
  3. Query transformed data in Synapse Dedicated SQL Pool via external table / COPY INTO.
  4. Verify Power BI reporting dataset refresh points to `syn-dr-westus-01.sql.azuresynapse.net`.
- **Completion:** All 4 validation checks return `PASS`.
- **Clock Stopped:** $T_{168}$ (2 Hours, 48 Minutes). RTO target of $\le 4.0$ Hours achieved.

---

## 5. Technical Decision Trees & Failover Checklists

### Disaster Declaration Decision Logic

```mermaid
flowchart TD
    A[Azure Regional Telemetry Incident] --> B{Service Health Outage Confirmed?}
    B -- No --> C[Monitor for 15 min / Transient Alert]
    B -- Yes --> D{Estimated Time to Repair > 4 Hours?}
    D -- No --> E[Wait for Primary Recovery / Pause Ingestion]
    D -- Yes --> F{Critical Business SLA at Risk?}
    F -- No --> E
    F -- Yes --> G[Query ADLS Geo-Replication Lag]
    G --> H{RPO Lag <= 6 Hours?}
    H -- No --> I[ESCALATE TO C-SUITE: Data Loss Risk Assessment]
    H -- Yes --> J[DECLARE DISASTER: Authorize West US Failover]
    I --> J
```

### Pre-Failover Readiness Checklist

| Category | Item ID | Verification Requirement | Responsible Role | Pass / Fail |
| :--- | :--- | :--- | :--- | :--- |
| **Governance** | `CHK-GOV-01` | Executive disaster declaration approved by Incident Commander. | Incident Commander | [ ] PASS |
| **Governance** | `CHK-GOV-02` | War Room bridge established with all ICS roles represented. | Communications Lead | [ ] PASS |
| **Storage** | `CHK-STG-01` | ADLS Gen2 Last Sync Time verified $\le 6.0$ hours from incident onset. | Storage Engineer | [ ] PASS |
| **Storage** | `CHK-STG-02` | Secondary containers (`raw`, `curated`, `workspace`, `dr-metadata-backups`) accessible. | Storage Engineer | [ ] PASS |
| **Key Vault** | `CHK-SEC-01` | Secondary Key Vault (`kv-dataplatform-dr-westus`) secrets verified in sync. | Security Engineer | [ ] PASS |
| **Key Vault** | `CHK-SEC-02` | Managed Identity access policies active in secondary subscription scope. | Security Engineer | [ ] PASS |
| **Synapse** | `CHK-SYN-01` | Secondary workspace `syn-dr-westus-01` online and responding to ARM API. | Synapse Engineer | [ ] PASS |
| **Synapse** | `CHK-SYN-02` | Dedicated SQL Pool provisioning quota verified in West US. | Synapse Engineer | [ ] PASS |
| **Databricks**| `CHK-ADB-01` | Secondary workspace `adb-dr-westus-01` admin SSO authenticated. | Databricks Engineer | [ ] PASS |
| **Databricks**| `CHK-ADB-02` | Metadata backup bundle verified intact (MD5 checksum matched). | Databricks Engineer | [ ] PASS |

---

## 6. Tabletop Performance Evaluation & Scorecard

### Overall Exercise Evaluation Scorecard

```
========================================================================================
                      QUARTERLY DR TABLETOP EXERCISE SCORECARD
========================================================================================
Exercise Date:       2026-11-24                       Quarter:          2026-Q1
Scenario:            Azure East US Regional Outage   Primary Region:   East US
Incident Commander:  Platform Operations Director    Target Region:    West US
========================================================================================

METRIC RESULTS:
----------------------------------------------------------------------------------------
Metric Name              Target SLA       Achieved Value       Variance         Status
----------------------------------------------------------------------------------------
Mean Time to Detect      <= 15 min        12 min               -3 min           [PASS]
Mean Time to Acknowledge <= 10 min        7 min                -3 min           [PASS]
War Room Assembly        <= 15 min        11 min               -4 min           [PASS]
Disaster Declaration     <= 60 min        48 min               -12 min          [PASS]
ADLS Failover Execution  <= 45 min        25 min               -20 min          [PASS]
Synapse Pool Recovery    <= 60 min        35 min               -25 min          [PASS]
Databricks Metadata Rest <= 45 min        28 min               -17 min          [PASS]
Smoke Test Verification  <= 30 min        20 min               -10 min          [PASS]
----------------------------------------------------------------------------------------
TOTAL RTO (Clock Stop)   <= 4.0 Hours     2 Hours 48 Min       -1 Hour 12 Min   [PASS]
TOTAL RPO (Data Delta)   <= 6.0 Hours     42 Minutes           -5 Hours 18 Min  [PASS]
----------------------------------------------------------------------------------------

QUALITATIVE READINESS AUDIT:
----------------------------------------------------------------------------------------
Evaluation Domain                 Weight   Score (1-5)   Weighted   Notes
----------------------------------------------------------------------------------------
1. Incident Leadership & Command   20%         4.8         0.96     Clear command, no hesitation
2. Communication & Stakeholder Mgmt 15%        4.5         0.68     Adaptive card deployed on time
3. Storage & Data Replication      20%         5.0         1.00     LST telemetry verified instantly
4. Synapse Warehouse Restoration   15%         4.2         0.63     Regional quota pre-checks essential
5. Databricks Platform Recovery    15%         4.7         0.71     Restoration script passed 31/31 tests
6. Post-Recovery Validation Tests  15%         4.6         0.69     Smoke tests completed in 20 min
----------------------------------------------------------------------------------------
OVERALL PERFORMANCE RATING:        100%                    4.67 / 5.0  [EXCELLENT / PASS]
========================================================================================
```

---

## 7. Post-Mortem & Corrective Action (CAPA) Template

Following each quarterly drill, the Incident Scribe and Technical Lead must complete the following Corrective and Preventive Actions (CAPA) template within 5 business days:

```markdown
# Disaster Recovery Post-Mortem & CAPA Report

## 1. Incident Overview
- **Drill Identifier:** DR-DRILL-2026-Q1
- **Simulation Window:** 2026-11-24 14:00 UTC - 17:00 UTC
- **Evaluator:** Enterprise Architecture Review Board
- **Final Outcome:** SUCCESSFUL RECOVERY (RTO: 2h 48m, RPO: 42m)

## 2. Root Cause Analysis (Simulation Context)
- Primary power disruption across East US availability zones causing widespread outage of storage, compute, and networking fabrics.

## 3. What Went Well (Strengths)
1. PagerDuty escalation and War Room assembly occurred within 11 minutes of initial alert.
2. ADLS Gen2 RA-GRS replication lag was well within SLA (42 minutes vs. 6-hour ceiling).
3. Databricks restore readiness script executed cleanly with automated dependency sorting.
4. Adaptive Card notification kept executive leadership informed with zero phone escalations.

## 4. Operational Bottlenecks & Gaps Identified
1. **Synapse Regional Quota:** West US regional quota requires confirmation prior to live pool instantiation (`SqlServerRegionDoesNotAllowProvisioning` risk).
2. **Databricks Admin SSO:** Fresh workspace requires manual browser admin login to bind identity before API job execution.
3. **External Table Connection Strings:** Several SQL scripts had hardcoded East US storage endpoints requiring runtime parameter overrides.

## 5. Corrective & Preventive Action Plan (CAPA)

| CAPA ID | Description of Action | Owner | Target Due Date | Verification Method | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `CAPA-01` | Deploy alternative regional parameter files for East US 2 / Central US to mitigate regional quota blocks. | Cloud Architect | 2026-11-28 | Unit tests in `test_bicep_arm_validation.py` | DONE |
| `CAPA-02` | Automate Synapse connection string parameterization in ADF pipelines. | Data Engineer | 2026-12-05 | CI/CD pipeline validation | OPEN |
| `CAPA-03` | Pre-stage secondary workspace admin SSO verification during initial environment setup. | SecOps Lead | 2026-12-10 | SSO checklist verification | OPEN |
| `CAPA-04` | Update PagerDuty on-call roster for secondary region platform engineers. | DevOps Lead | 2026-11-30 | PagerDuty schedule audit | OPEN |

---
**Approved By:**  
- Incident Commander: ___________________________ Date: ______________  
- Enterprise Risk Officer: ______________________ Date: ______________  
```

---

## 8. Cross-Reference Documentation

- [Production Cost Approval Matrix](file:///d:/DevOps/azure-data-platform-dr/docs/Production-Cost-Approval-Matrix.md) &mdash; Detailed cost model and auto-pause savings.
- [Regional Quota Resolution Guide](file:///d:/DevOps/azure-data-platform-dr/docs/Regional-Quota-Resolution-Guide.md) &mdash; Quota root cause analysis and alternative regional pairing.
- [Failback Runbook](file:///d:/DevOps/azure-data-platform-dr/docs/Failback-Runbook.md) &mdash; Reverse replication and primary region restoration.
- [Azure Monitor DR Guide](file:///d:/DevOps/azure-data-platform-dr/docs/Azure-Monitor-DR-Guide.md) &mdash; Complete KQL queries and Action Group specifications.
- [Key Vault DR Design](file:///d:/DevOps/azure-data-platform-dr/docs/KeyVault-DR-Design-and-Recovery.md) &mdash; Key Vault replication and secret synchronization.
