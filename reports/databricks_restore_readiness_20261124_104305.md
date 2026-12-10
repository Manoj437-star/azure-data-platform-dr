# Databricks Metadata Restore-Readiness Report

**Validation Timestamp:** `2026-11-24T10:43:05.327405+00:00`  
**Overall Status:** **RESTORE_READY**  
**Backup Source:** `D:\DevOps\azure-data-platform-dr\reports\databricks_metadata_export_latest.json`  
**Target Failover Workspace:** `https://adb-7405611043289383.3.azuredatabricks.net`  
**Target Failover Storage:** `stgdataplatformwestus`  

---

## 1. Executive Summary

| Metric | Value |
| :--- | :--- |
| **Total Validation Checks** | `8` |
| **Passed Checks** | `8` |
| **Warnings** | `0` |
| **Failures** | `0` |
| **Source Workspace** | `https://adb-1234567890123456.7.azuredatabricks.net` |
| **Execution Mode** | `MockMode` |
| **Export Timestamp** | `2026-11-24T10:43:03.863253+00:00` |
| **Metadata Version** | `1.0.0` |

---

## 2. Check Results Matrix

| Check ID | Verification Item | Status | Details |
| :--- | :--- | :--- | :--- |
| `CHK-01` | **Backup Package Parsing** | `PASS` | JSON parsed successfully. |
| `CHK-02` | **Root Schema Validation** | `PASS` | All 8 required root keys present. |
| `CHK-03` | **Metadata Version & Timestamp** | `PASS` | Version=1.0.0, ExportTimestamp=2026-11-24T10:43:03.863253+00:00 |
| `CHK-04` | **Unity Catalog Content** | `PASS` | Validated 2 catalog definition(s) with schema and storage root structures. |
| `CHK-05` | **Cluster Policies Content** | `PASS` | Validated 2 cluster policy definition(s). |
| `CHK-06` | **Jobs & Workflows Content** | `PASS` | Validated 2 job DAG definition(s). |
| `CHK-07` | **Secondary Region Storage Remapping** | `PASS` | Storage root remapping identified: Primary 'stgdataplatformeastus' -> Secondary 'stgdataplatformwestus'. |
| `CHK-08` | **Target Workspace Configuration** | `PASS` | Secondary failover target resolved: https://adb-7405611043289383.3.azuredatabricks.net |

---

## 3. Secondary Region Storage Remapping Plan

When restoring metadata to Secondary Region (`westus`), storage root URIs must be mapped to the West US storage account:

- **Primary Source URI:** `abfss://<container>@stgdataplatformeastus.dfs.core.windows.net/<path>`
- **Secondary Target URI:** `abfss://<container>@stgdataplatformwestus.dfs.core.windows.net/<path>`

---

## 4. Restore Execution Recommendation

- **Verdict:** **RESTORE_READY**
- The metadata backup package has been parsed and verified for structural integrity.
- Safe for dry-run simulation or live replay into `https://adb-7405611043289383.3.azuredatabricks.net`.
