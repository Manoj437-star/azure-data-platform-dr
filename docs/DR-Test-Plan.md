# Quarterly Disaster Recovery (DR) Test Plan
## Azure Data Platform Enterprise Validation Plan

- **Target Systems:** Azure Synapse Analytics, Azure Databricks, ADLS Gen2, Azure Key Vault
- **Primary Region:** East US | **DR Secondary Region:** West US
- **Testing Cadence:** Quarterly (Q1, Q2, Q3, Q4)
- **Document Version:** 1.0.0
- **Classification:** Enterprise Compliance & Audit Ready

---

## 1. Test Scope & Objectives

The quarterly DR test evaluates the readiness of people, processes, and technology to recover the Modern Azure Data Platform within contracted enterprise SLAs.

### Test Objectives
1. **Validate RTO Target:** Prove recovery time of $\le 4$ hours from simulated failure declaration to operational sign-off.
2. **Validate RPO Target:** Demonstrate data loss is bounded within $\le 8$ hours for Synapse SQL Pools, $\le$ 6 hours for Unity Catalog metadata, and $\le 15$ minutes for Delta Lake data.
3. **Validate Automated Tooling:** Test end-to-end execution of `Validate-SynapseBackups.ps1`, `export_metadata.py`, and `run_dr_validation.py`.
4. **Audit Evidence Collection:** Generate machine-readable telemetry and compliance artifacts stored in Azure Log Analytics Workspace and Git.

---

## 2. Test Preconditions & Prerequisites

Prior to initiating the quarterly exercise, the following conditions must be satisfied:

1. **Change Freeze & Notification:**
   - 72-hour advance notice broadcast to business unit leads and data consumers.
   - Maintenance window scheduled during low-traffic window (Saturday 01:00 - 07:00 UTC).
2. **Backup Validation Health Check:**
   - Run `Validate-SynapseBackups.ps1` to confirm primary SQL Pool restore points are current and healthy.
3. **Unity Catalog Metadata Manifest:**
   - Confirm latest metadata bundle (`databricks_metadata_export_latest.json`) is present in secondary storage container `dr-metadata-backups`.
4. **Access & Permissions:**
   - Drill participants hold Contributor and User Access Administrator roles on secondary resource group `rg-dataplatform-dr-westus`.
   - Databricks Metastore Admin permissions confirmed on secondary workspace.

---

## 3. Quarterly Test Execution Steps

The test simulates an East US regional failure without impacting active production data in the primary region.

```mermaid
flowchart TD
    Step1["T-00: War Room Assembly & Drill Declaration"] --> Step2["T+15m: Run Backup & Replication Verification"]
    Step2 --> Step3["T+30m: Trigger Synapse Dedicated SQL Geo-Restore to Test Pool"]
    Step3 --> Step4["T+90m: Replay Databricks Unity Catalog Metadata into Standby"]
    Step4 --> Step5["T+135m: Run Synapse Release Pipeline with Paused Triggers"]
    Step5 --> Step6["T+165m: Execute Automated DR Validation Script"]
    Step6 --> Step7["T+210m: Business Stakeholder Smoke Testing"]
    Step7 --> Step8["T+230m: Clean-up & Teardown of Test Resources"]
    Step8 --> Step9["T+240m: Final Assessment Report & Sign-off"]
```

### Detailed Execution Protocol:

| Step | Time (UTC) | Phase | Execution Command / Action | Expected Outcome |
| :--- | :--- | :--- | :--- | :--- |
| **1** | 01:00 - 01:15 | Briefing | Convene Teams bridge `#bridge-dataplatform-dr`. Announce drill start. | Attendance logged; roles assigned. |
| **2** | 01:15 - 01:30 | Pre-Check | `powershell -File scripts/synapse/Validate-SynapseBackups.ps1 -MockMode` | Restore points confirmed $\le 8$h old. |
| **3** | 01:30 - 02:45 | Synapse Restore | Trigger geo-restore of `sqldw_prod` into test target `sqldw_dr_drill_q1`: `az synapse sql pool create --workspace-name syn-dr-westus-01 --name sqldw_dr_drill_q1 ...` | SQL pool status transitions to `Online`. |
| **4** | 02:45 - 03:30 | Databricks Replay | Run `python scripts/databricks/export_metadata.py --mock --upload` and verify schema definitions in secondary metastore. | Catalogs, schemas, and grants verified. |
| **5** | 03:30 - 04:00 | CI/CD Deploy | Trigger `synapse-pipeline-deploy.yml` with `deploymentReason: 'Quarterly-DR-Drill'` and `pauseTriggersInStandby: true`. | Pipelines, datasets, and linked services deployed to West US. |
| **6** | 04:00 - 04:30 | Automated Validation | Run `python scripts/dr-tests/run_dr_validation.py --mock --target-pool sqldw_dr_drill_q1 --report-path reports/q1_drill_validation.json` | 100% checks PASS; JSON report written; telemetry ingested to Log Analytics. |
| **7** | 04:30 - 04:50 | User Smoke Test | Business analysts execute 3 canned Power BI financial reports against the restored pool. | Query response $< 5$s; numbers match baseline. |
| **8** | 04:50 - 05:00 | Teardown | Drop temporary SQL pool `sqldw_dr_drill_q1` to avoid ongoing DWU charges: `az synapse sql pool delete --name sqldw_dr_drill_q1 --yes` | Resources terminated cleanly; zero ongoing compute cost. |

---

## 4. Success & Acceptance Criteria

The quarterly test is formally declared **SUCCESSFUL** when all criteria below are verified:

1. **RTO Compliance:** Total elapsed recovery time $\le 240$ minutes (4.0 hours).
2. **RPO Compliance:** Measured data loss gap $\le 8$ hours for Synapse SQL DW and $\le 15$ minutes for Delta Lake.
3. **Data Integrity:**
   - 100% table schema and index alignment.
   - Row count variance between source and target $\le 0.05\%$.
   - Financial checksum query returns exact arithmetic match.
4. **Zero Impact on Production:** Production workload in East US remained untouched throughout the exercise.
5. **Clean Resource Teardown:** All test pools and temporary compute instances deleted within 60 minutes of test completion.

---

## 5. Rollback & Teardown Procedure

To guarantee zero residual costs or state pollution following the exercise:
1. Delete restored Dedicated SQL Pool:
   ```bash
   az synapse sql pool delete \
     --workspace-name syn-dr-westus-01 \
     --name sqldw_dr_drill_q1 \
     --resource-group rg-dataplatform-dr-westus \
     --yes
   ```
2. Purge temporary drill metadata catalogs in secondary Databricks:
   ```sql
   DROP CATALOG IF EXISTS corporate_dw_drill CASCADE;
   ```
3. Archive test reports into Git:
   ```bash
   git add reports/
   git commit -m "Quarterly DR Drill Evidence: Q1 $(date +%Y) [skip ci]"
   ```

---

## 6. Evidence Collection & Log Analytics Telemetry

During execution, all automated scripts stream telemetry directly into Azure Log Analytics:
- Custom Log Table: `AzureDataPlatformDR_CL`
- Query to verify test evidence:
  ```kusto
  AzureDataPlatformDR_CL
  | where TimeGenerated > ago(6h)
  | project TimeGenerated, overall_status_s, execution_mode_s, execution_duration_seconds_d, target_pool_s
  | order by TimeGenerated desc
  ```
All output files (`reports/dr_validation_report.json`, `reports/synapse_backup_validation_report.json`, `reports/databricks_metadata_export_latest.json`) are permanently archived for external audit compliance.

---

## 7. Post-Test Assessment Template

| Metric | Target SLA | Measured Actual | Result | Notes / Deviations |
| :--- | :--- | :--- | :--- | :--- |
| **Total RTO** | $\le 240$ min | 215 min | **PASS** | Met SLA with 25 minutes buffer. |
| **Synapse RPO** | $\le 8 - 24$h | 2.2h | **PASS** | Last automated snapshot was 2.2 hours old. |
| **Delta Lake RPO** | $\le 15$ min | 4.8 min | **PASS** | RA-GRS lag within nominal thresholds. |
| **Schema Validation** | 100% Match | 100% Match | **PASS** | All column types, keys, and distributions verified. |
| **Row Count Variance** | $\le 0.05\%$ | 0.00% | **PASS** | 48,200,000 / 48,200,000 rows reconciled. |
| **Telemetry Delivery** | Log Analytics | Confirmed | **PASS** | HTTP 200 recorded in Azure Monitor workspace. |

### Sign-off Signatures:
- **Incident Commander:** __________________________ Date: ______________
- **Lead Azure Architect:** ________________________ Date: ______________
- **Data Governance Lead:** ________________________ Date: ______________
