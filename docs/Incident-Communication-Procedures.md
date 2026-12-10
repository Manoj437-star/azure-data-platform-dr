# Enterprise Incident Communication & Crisis Protocol
## Azure Data Platform Disaster Recovery Operations

**Document ID:** `PRO-DATA-INC-COMMS-001`  
**Classification:** Enterprise Operational Governance & Crisis Management  
**Applicability:** Major Outages, Regional Azure Failures, DR Declarations  
**Primary Notification Hub:** Microsoft Teams (`#bridge-dataplatform-dr`) & Azure Monitor Action Groups  
**Document Owner:** Disaster Recovery Incident Management Committee  

---

## 1. Executive Summary & Communication Objectives

During a catastrophic regional disaster, rapid, unambiguous, and structured communication is as essential as technical infrastructure recovery.

This protocol defines the escalation hierarchy, War Room activation procedures, stakeholder communication matrix, and standardized notification templates to ensure:
1. **Immediate Situational Awareness:** Core engineering leads and executives are notified within **15 minutes** of disaster onset.
2. **Predictable Update Cadence:** Business stakeholders receive status updates every **30 minutes** throughout the 4-hour RTO window.
3. **No Mixed Messaging:** All external and internal communications are routed through a designated **Communications Lead** following pre-approved templates.

---

## 2. Incident Classification & Severity Levels

| Severity Level | Operational Impact | Disaster Recovery Action | Broadcast Frequency |
| :--- | :--- | :--- | :---: |
| **P1 &ndash; Critical (DR Declaration)** | Complete regional outage in East US; primary data platform, Synapse, or Databricks offline. | **Activate Disaster Recovery Failover to West US.** | Every 30 Minutes |
| **P2 &ndash; Major** | Severe latency or single-component failure (e.g., ADLS replication lag > 1h) with risk to SLA. | Activate Engineering Triage Bridge; standby for DR failover. | Every 60 Minutes |
| **P3 &ndash; Moderate** | Non-critical component error (e.g., scheduled report delay, single job failure). | Handled via standard DataOps on-call procedures. | Incident Ticket only |

---

## 3. Incident Command Structure & Roles

```mermaid
flowchart TD
    IC["Incident Commander<br/>(Head of Cloud Architecture / Director)"] --> CL["Communications Lead<br/>(DataOps Program Manager)"]
    IC --> TL["Technical Lead<br/>(Lead Cloud Architect)"]

    TL --> S1["Workstream 1: Storage & Key Vault<br/>(Cloud Infrastructure Lead)"]
    TL --> S2["Workstream 2: Synapse SQL Warehouse<br/>(Lead DBA & Data Platform Eng)"]
    TL --> S3["Workstream 3: Databricks & Delta Lake<br/>(Databricks / DataOps Admin)"]
    TL --> S4["Workstream 4: Validation & Quality<br/>(QA & Telemetry Engineer)"]

    CL --> SH1["Executive Leadership (CIO, CISO, VP Data)"]
    CL --> SH2["Business Stakeholders & BI Consumers"]
    CL --> SH3["Microsoft Teams Emergency War Room"]
```

---

## 4. War Room Activation Protocol

When a P1 regional disaster is suspected:
1. **Launch Emergency Incident Bridge:** The on-call engineer opens Microsoft Teams War Room: `#bridge-dataplatform-dr`.
2. **Audio Bridge:** Dedicated emergency dial-in line activated with automated recording.
3. **Automated Alert Broadcast:** Azure Monitor Action Group `ag-dataplatform-dr-ops` dispatches webhooks to `#disaster-recovery-alerts`.
4. **Attendance Quorum (Within 10 Minutes):**
   - Incident Commander
   - Lead Cloud Architect
   - Storage Administrator
   - Lead DBA
   - Communications Lead

---

## 5. Standardized Stakeholder Notification Templates

### 5.1 Template 1: T+00m Initial Disaster Declaration Broadcast
```text
INCIDENT STATUS: P1 CRITICAL - AZURE REGIONAL DISASTER DECLARED
INCIDENT ID: INC-DR-[YYYYMMDD]-01
AFFECTED REGION: Azure East US (Primary)
TARGET DR REGION: Azure West US (Secondary)
TIME OF DECLARATION: [YYYY-MM-DD HH:MM UTC]
ESTIMATED RECOVERY TIME (RTO): 4.0 Hours (240 Minutes)

SUMMARY:
A major platform disruption has occurred in Azure East US impacting analytical services (ADLS Gen2, Synapse, Databricks). 
The Disaster Recovery Committee has formally authorized emergency failover to Azure West US.

OPERATIONAL IMPACT:
- Primary data pipelines and BI reporting are currently suspended.
- Ingestion data is safely buffering or preserved in geo-redundant storage.
- Technical workstreams are actively executing the failover runbook.

NEXT UPDATE: In 30 minutes ([HH:MM UTC]).
WAR ROOM: Teams Channel #bridge-dataplatform-dr
```

### 5.2 Template 2: T+30m & Ongoing Hourly Progress Update
```text
INCIDENT STATUS: P1 CRITICAL - DISASTER RECOVERY IN PROGRESS (UPDATE #[X])
INCIDENT ID: INC-DR-[YYYYMMDD]-01
TIME: [YYYY-MM-DD HH:MM UTC]
ELAPSED TIME: [XX] Minutes | REMAINING RTO BUDGET: [YY] Minutes

CURRENT WORKSTREAM STATUS:
1. Storage Account Failover: [COMPLETED / IN PROGRESS / PENDING]
2. Key Vault Secret Recovery: [COMPLETED / IN PROGRESS / PENDING]
3. Synapse Dedicated SQL Pool Geo-Restore: [IN PROGRESS - XX% Restored]
4. Databricks Metadata & Job Synchronization: [COMPLETED / IN PROGRESS]
5. Automated Data Validation: [PENDING SQL RESTORE]

DATA LOSS ASSESSMENT (RPO):
- Delta Lake Transactional Loss: < 15 Minutes (RA-GRS Verified)
- Dedicated SQL Pool Lag: [X.X] Hours (Within SLA Threshold)

NEXT UPDATE: In 30 minutes ([HH:MM UTC]).
```

### 5.3 Template 3: Service Restoration & Cutover Complete Notice
```text
INCIDENT STATUS: RESOLVED - DISASTER RECOVERY CUTOVER COMPLETED
INCIDENT ID: INC-DR-[YYYYMMDD]-01
TIME OF RESTORATION: [YYYY-MM-DD HH:MM UTC]
TOTAL RECOVERY TIME (ACTUAL RTO): [XX] Minutes (Target: 240 Minutes - SLA MET)

SUMMARY:
The Azure Data Platform has successfully failed over to Azure West US. All core services are verified healthy:
- ADLS Gen2 Storage: Online & Read/Write in West US
- Azure Databricks: Workflows resumed; Unity Catalog accessible
- Synapse Dedicated SQL Pool: Restored and operational
- Automated Validation: 100% PASS on schema, row counts, and canary queries

USER ADVISORY:
All BI dashboards, Power BI semantic models, and reporting pipelines are now directed to the secondary region. 
Users may resume normal query execution.

POST-MORTEM & FAILBACK:
A formal Post-Mortem will be held within 48 hours. Operational failback to East US will be scheduled as a planned maintenance activity once regional stability is certified.
```

---

## 6. Microsoft Teams Webhook JSON Schema (Actionable Card)

Azure Monitor and PowerShell validation scripts emit actionable cards using this payload schema:

```json
{
  "@type": "MessageCard",
  "@context": "http://schema.org/extensions",
  "themeColor": "FF0000",
  "summary": "P1 DR DECLARATION - Azure East US",
  "sections": [
    {
      "activityTitle": "🚨 AZURE DATA PLATFORM DISASTER RECOVERY DECLARED",
      "activitySubtitle": "Automated DR Notification Hub",
      "facts": [
        { "name": "Incident Level", "value": "P1 - Critical" },
        { "name": "Outage Origin", "value": "East US (Primary)" },
        { "name": "Failover Target", "value": "West US (Standby)" },
        { "name": "Target RTO", "value": "4.0 Hours" },
        { "name": "Declared At", "value": "2026-11-24 19:15:00 UTC" }
      ],
      "markdown": true,
      "text": "The primary Azure region has experienced catastrophic loss of service. Emergency failover runbook execution is in progress."
    }
  ],
  "potentialAction": [
    {
      "@type": "OpenUri",
      "name": "Join Teams War Room",
      "targets": [{ "os": "default", "uri": "https://teams.microsoft.com/l/meetup-join/bridge-dataplatform-dr" }]
    },
    {
      "@type": "OpenUri",
      "name": "View Live Azure Service Health",
      "targets": [{ "os": "default", "uri": "https://portal.azure.com/#blade/Microsoft_Azure_Health/AzureHealthBrowseBlade" }]
    }
  ]
}
```

---

## 7. Escalation Contacts & On-Call Roster

| Role | Primary Contact | Secondary Contact | Escalation Channel |
| :--- | :--- | :--- | :--- |
| **Incident Commander** | VP of Cloud Engineering | Director of Infrastructure | PagerDuty: `DR-Commander-Escalation` |
| **Lead Cloud Architect** | Senior Cloud Architect | Enterprise Architect | Teams / Mobile Phone |
| **Data Platform Lead** | Lead Data Engineer | Senior DataOps Engineer | Teams: `#dataplatform-oncall` |
| **DBA / SQL Lead** | Lead Database Administrator | Senior Data Warehouse Eng | Teams: `#dba-oncall` |
| **Storage / SecOps Lead** | Principal Cloud Security Eng | Storage Infrastructure Eng | Teams: `#cloud-security-oncall` |
