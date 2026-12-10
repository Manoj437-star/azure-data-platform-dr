#!/usr/bin/env python3
"""
Azure Databricks Unity Catalog Metadata Export Automation
Disaster Recovery Fast-Track POC

This module connects to Azure Databricks REST APIs to export:
- Unity Catalog Metastore Catalogs
- Schemas and Namespaces
- Tables, Partitions, and Schema Definitions
- Securable Permissions and Grants
- Cluster Policies
- Databricks Workflows / Multi-Task Jobs

Generates timestamped JSON metadata packages, component-wise artifacts,
and synchronizes them to ADLS Gen2 geo-redundant storage.
Supports live Azure Databricks API execution, Azure CLI Entra ID token authentication,
and local mock/simulation mode.
"""

import os
import sys
import json
import logging
import argparse
import datetime
import subprocess
import urllib.request
import urllib.error
from typing import Dict, Any, List, Optional

# Optional imports with graceful fallbacks
try:
    import requests
except ImportError:
    requests = None

try:
    from azure.identity import DefaultAzureCredential
    from azure.storage.blob import BlobServiceClient
except ImportError:
    DefaultAzureCredential = None
    BlobServiceClient = None

# Configure Structured Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("DatabricksMetadataExport")

# Well-known Azure Databricks programmatic resource ID
DATABRICKS_AAD_RESOURCE_ID = "2ff814a6-3304-4ab8-85cb-cd0e6f879c1d"


class DatabricksMetadataExporter:
    """Orchestrates Unity Catalog metadata and Databricks configuration extraction."""

    def __init__(
        self,
        host: Optional[str] = None,
        token: Optional[str] = None,
        config_path: Optional[str] = None,
        mock_mode: Optional[bool] = None,
        output_dir: str = "reports",
        storage_account: Optional[str] = None,
        storage_container: Optional[str] = None,
        workspace_resource_id: Optional[str] = None
    ):
        self.output_dir = output_dir
        self.config = self._load_config(config_path)

        # Resolve mock mode: explicit argument takes highest precedence, then env, then config
        if mock_mode is not None:
            self.mock_mode = mock_mode
        else:
            env_mock = os.getenv("MOCK_MODE", "").lower() in ("true", "1", "yes")
            cfg_mock = self.config.get("mockMode", False)
            self.mock_mode = env_mock or cfg_mock

        # Resolve credentials & endpoints from parameters, environment, or configuration
        self.host = (
            host
            or os.getenv("PRIMARY_DATABRICKS_HOST")
            or self.config.get("databricks", {}).get("primaryWorkspaceUrl")
            or "https://adb-1234567890123456.7.azuredatabricks.net"
        ).rstrip("/")

        # Workspace ARM Resource ID for Entra ID multi-tenant header
        self.workspace_resource_id = (
            workspace_resource_id
            or os.getenv("DATABRICKS_WORKSPACE_RESOURCE_ID")
            or "/subscriptions/634797e9-e825-4199-b9c1-40fc24dc3400/resourceGroups/rg-dataplatform-prod-eastus/providers/Microsoft.Databricks/workspaces/adb-prod-eastus-01"
        )

        # Resolve authentication token
        self.token = token or os.getenv("DATABRICKS_TOKEN")
        if not self.token:
            if self.mock_mode:
                self.token = "dapi-mock-token-sample"
            else:
                self.token = self._acquire_aad_token() or "dapi-unauthenticated"

        self.storage_account = (
            storage_account
            or os.getenv("PRIMARY_STORAGE_ACCOUNT")
            or self.config.get("databricks", {}).get("targetBackupStorage", {}).get("storageAccount")
            or "stgdataplatformeastus"
        )
        self.storage_container = (
            storage_container
            or os.getenv("STORAGE_CONTAINER_METADATA")
            or self.config.get("databricks", {}).get("targetBackupStorage", {}).get("container")
            or "dr-metadata-backups"
        )

        logger.info(
            f"Initialized Exporter: Host={self.host}, MockMode={self.mock_mode}, "
            f"TargetStorage={self.storage_account}/{self.storage_container}"
        )

    def _acquire_aad_token(self) -> Optional[str]:
        """Silently acquires a Databricks Microsoft Entra ID token via Azure CLI."""
        try:
            cmd = [
                "az", "account", "get-access-token",
                "--resource", DATABRICKS_AAD_RESOURCE_ID,
                "--query", "accessToken",
                "-o", "tsv"
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, check=True, shell=True)
            token = result.stdout.strip()
            if token:
                logger.info("Successfully acquired Databricks Entra ID token via Azure CLI.")
                return token
        except Exception as e:
            logger.warning(f"Could not acquire Entra ID token via Azure CLI: {e}")
        return None

    def _load_config(self, config_path: Optional[str]) -> Dict[str, Any]:
        """Loads optional configuration JSON."""
        default_path = os.path.join(
            os.path.dirname(__file__), "..", "..", "config", "config.example.json"
        )
        path = config_path or default_path
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"Could not parse configuration file at {path}: {e}")
        return {}

    def _api_get(self, endpoint: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Performs authenticated HTTP GET to Databricks REST API with fallback."""
        url = f"{self.host}{endpoint}"
        if params:
            query_str = urllib.parse.urlencode(params)
            url = f"{url}?{query_str}"

        headers = {
            "Authorization": f"Bearer {self.token}",
            "X-Databricks-Azure-Workspace-Resource-Id": self.workspace_resource_id,
            "Content-Type": "application/json"
        }

        # 1. Prefer requests library if available
        if requests is not None:
            response = requests.get(url, headers=headers, timeout=30)
            if response.status_code != 200:
                logger.warning(f"API request warning: {endpoint} -> Status {response.status_code}: {response.text[:200]}")
                response.raise_for_status()
            return response.json()

        # 2. Native fallback using urllib.request
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data
        except urllib.error.HTTPError as e:
            err_body = e.read().decode("utf-8")
            logger.warning(f"API HTTPError on {endpoint}: {e.code} - {err_body[:200]}")
            raise RuntimeError(f"HTTP {e.code}: {err_body}")

    # --------------------------------------------------------------------------
    # Unity Catalog Metadata Extraction
    # --------------------------------------------------------------------------
    def export_catalogs(self) -> List[Dict[str, Any]]:
        """Exports Unity Catalog catalogs."""
        logger.info("Exporting Unity Catalog Catalogs...")
        if self.mock_mode:
            return [
                {
                    "name": "corporate_dw",
                    "comment": "Enterprise production analytical data warehouse",
                    "owner": "account_admin_group",
                    "storage_root": f"abfss://business-gold@{self.storage_account}.dfs.core.windows.net/catalogs/corporate_dw",
                    "metastore_id": "ms-eastus-001"
                },
                {
                    "name": "analytics_sandbox",
                    "comment": "Data science and exploratory analytical workspace",
                    "owner": "data_science_leads",
                    "storage_root": f"abfss://curated-silver@{self.storage_account}.dfs.core.windows.net/catalogs/analytics_sandbox",
                    "metastore_id": "ms-eastus-001"
                }
            ]
        try:
            data = self._api_get("/api/2.1/unity-catalog/catalogs")
            return data.get("catalogs", [])
        except Exception as e:
            logger.warning(f"Unity Catalog catalogs query returned: {e}")
            return []

    def export_schemas(self, catalog_name: str) -> List[Dict[str, Any]]:
        """Exports schemas within a catalog."""
        logger.info(f"Exporting Schemas for Catalog: {catalog_name}...")
        if self.mock_mode:
            return [
                {
                    "name": "silver",
                    "catalog_name": catalog_name,
                    "comment": "Curated conformed dimensional schemas",
                    "owner": "data_engineers",
                    "properties": {"delta.autoOptimize.optimizeWrite": "true"}
                },
                {
                    "name": "gold",
                    "catalog_name": catalog_name,
                    "comment": "Aggregated business metrics and BI reporting marts",
                    "owner": "bi_engineers",
                    "properties": {"delta.autoOptimize.autoCompact": "true"}
                }
            ]
        try:
            data = self._api_get("/api/2.1/unity-catalog/schemas", params={"catalog_name": catalog_name})
            return data.get("schemas", [])
        except Exception as e:
            logger.warning(f"Schemas query failed for {catalog_name}: {e}")
            return []

    def export_tables(self, catalog_name: str, schema_name: str) -> List[Dict[str, Any]]:
        """Exports tables and table metadata within a schema."""
        logger.info(f"Exporting Tables for Schema: {catalog_name}.{schema_name}...")
        if self.mock_mode:
            return [
                {
                    "name": "dim_customer",
                    "catalog_name": catalog_name,
                    "schema_name": schema_name,
                    "table_type": "EXTERNAL",
                    "data_source_format": "DELTA",
                    "columns": [
                        {"name": "customer_id", "type_text": "string", "nullable": False, "comment": "Primary Surrogate Key"},
                        {"name": "company_name", "type_text": "string", "nullable": True},
                        {"name": "country", "type_text": "string", "nullable": True},
                        {"name": "updated_at", "type_text": "timestamp", "nullable": False}
                    ],
                    "storage_location": f"abfss://curated-silver@{self.storage_account}.dfs.core.windows.net/{catalog_name}/{schema_name}/dim_customer",
                    "owner": "data_engineers"
                },
                {
                    "name": "fact_daily_orders",
                    "catalog_name": catalog_name,
                    "schema_name": schema_name,
                    "table_type": "EXTERNAL",
                    "data_source_format": "DELTA",
                    "partition_columns": ["order_date"],
                    "columns": [
                        {"name": "order_id", "type_text": "string", "nullable": False},
                        {"name": "customer_id", "type_text": "string", "nullable": False},
                        {"name": "order_date", "type_text": "date", "nullable": False},
                        {"name": "gross_amount", "type_text": "decimal(18,2)", "nullable": True},
                        {"name": "net_amount", "type_text": "decimal(18,2)", "nullable": True}
                    ],
                    "storage_location": f"abfss://business-gold@{self.storage_account}.dfs.core.windows.net/{catalog_name}/{schema_name}/fact_daily_orders",
                    "owner": "data_engineers"
                }
            ]
        try:
            data = self._api_get(
                "/api/2.1/unity-catalog/tables",
                params={"catalog_name": catalog_name, "schema_name": schema_name}
            )
            return data.get("tables", [])
        except Exception as e:
            logger.warning(f"Tables query failed for {catalog_name}.{schema_name}: {e}")
            return []

    def export_grants(self, securable_type: str, full_name: str) -> Dict[str, Any]:
        """Exports permissions/grants for a securable object."""
        logger.info(f"Exporting Permissions for {securable_type}: {full_name}...")
        if self.mock_mode:
            return {
                "securable_type": securable_type,
                "full_name": full_name,
                "privilege_assignments": [
                    {
                        "principal": "aad-group-data-platform-admins",
                        "privileges": ["ALL_PRIVILEGES"]
                    },
                    {
                        "principal": "aad-group-bi-analysts",
                        "privileges": ["SELECT", "USE_CATALOG", "USE_SCHEMA"]
                    }
                ]
            }
        try:
            endpoint = f"/api/2.1/unity-catalog/permissions/{securable_type}/{full_name}"
            return self._api_get(endpoint)
        except Exception as e:
            logger.warning(f"Could not retrieve grants for {full_name}: {e}")
            return {"securable_type": securable_type, "full_name": full_name, "privilege_assignments": []}

    # --------------------------------------------------------------------------
    # Compute Policies & Job Workflow Extraction
    # --------------------------------------------------------------------------
    def export_cluster_policies(self) -> List[Dict[str, Any]]:
        """Exports cluster policies."""
        logger.info("Exporting Databricks Cluster Policies...")
        if self.mock_mode:
            return [
                {
                    "policy_id": "POL-ETL-STANDARD-01",
                    "name": "Standard-DataEngineering-Policy",
                    "definition": json.dumps({
                        "spark_version": {"type": "fixed", "value": "14.3.x-scala2.12"},
                        "node_type_id": {"type": "allowlist", "values": ["Standard_D4ds_v5", "Standard_D8ds_v5"]},
                        "autoscale.min_workers": {"type": "fixed", "value": 2},
                        "autoscale.max_workers": {"type": "range", "maxValue": 16},
                        "autotermination_minutes": {"type": "fixed", "value": 30}
                    })
                },
                {
                    "policy_id": "POL-ML-SINGLE-02",
                    "name": "SingleNode-ML-Policy",
                    "definition": json.dumps({
                        "spark_version": {"type": "fixed", "value": "14.3.x-cpu-ml-scala2.12"},
                        "spark_conf.spark.databricks.cluster.profile": {"type": "fixed", "value": "singleNode"},
                        "autotermination_minutes": {"type": "fixed", "value": 20}
                    })
                }
            ]
        try:
            data = self._api_get("/api/2.0/policies/clusters/list")
            return data.get("policies", [])
        except Exception as e:
            logger.warning(f"Failed to query cluster policies: {e}")
            return []

    def export_jobs(self) -> List[Dict[str, Any]]:
        """Exports job definitions and workflow task DAGs."""
        logger.info("Exporting Databricks Workflows / Jobs...")
        if self.mock_mode:
            return [
                {
                    "job_id": 101,
                    "settings": {
                        "name": "Daily_Gold_Aggregation_Workflow",
                        "schedule": {
                            "quartz_cron_expression": "0 0 4 * * ?",
                            "timezone_id": "UTC",
                            "pause_status": "PAUSED"
                        },
                        "tasks": [
                            {
                                "task_key": "silver_to_gold_orders",
                                "notebook_task": {
                                    "notebook_path": "/Production/ETL/TransformOrdersGold"
                                },
                                "timeout_seconds": 3600
                            }
                        ],
                        "email_notifications": {
                            "on_failure": ["dataops-oncall@enterprise.com"]
                        }
                    }
                },
                {
                    "job_id": 202,
                    "settings": {
                        "name": "Hourly_Telemetry_Ingestion",
                        "schedule": {
                            "quartz_cron_expression": "0 0 * * * ?",
                            "timezone_id": "UTC",
                            "pause_status": "UNPAUSED"
                        },
                        "tasks": [
                            {
                                "task_key": "stream_telemetry",
                                "notebook_task": {
                                    "notebook_path": "/Production/Streaming/ProcessTelemetry"
                                }
                            }
                        ]
                    }
                }
            ]
        try:
            data = self._api_get("/api/2.1/jobs/list", params={"expand_tasks": "true"})
            return data.get("jobs", [])
        except Exception as e:
            logger.warning(f"Failed to query jobs: {e}")
            return []

    # --------------------------------------------------------------------------
    # Complete Export Bundle Orchestration
    # --------------------------------------------------------------------------
    def export_all(self) -> Dict[str, Any]:
        """Runs complete metadata and configuration extraction."""
        export_timestamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
        logger.info(f"Starting complete Databricks export at {export_timestamp} UTC")

        # 1. Catalogs, Schemas, Tables, and Grants
        catalogs = self.export_catalogs()
        catalogs_manifest = []
        all_schemas = []
        all_tables = []
        all_grants = []

        for cat in catalogs:
            cat_name = cat.get("name")
            cat_grants = self.export_grants("catalog", cat_name)
            all_grants.append(cat_grants)

            schemas = self.export_schemas(cat_name)
            schemas_manifest = []

            for sch in schemas:
                sch_name = sch.get("name")
                full_sch_name = f"{cat_name}.{sch_name}"
                sch_grants = self.export_grants("schema", full_sch_name)
                all_grants.append(sch_grants)

                tables = self.export_tables(cat_name, sch_name)
                tables_manifest = []

                for tbl in tables:
                    tbl_name = tbl.get("name")
                    full_tbl_name = f"{cat_name}.{sch_name}.{tbl_name}"
                    tbl_grants = self.export_grants("table", full_tbl_name)
                    all_grants.append(tbl_grants)

                    tbl_entry = dict(tbl)
                    tbl_entry["grants"] = tbl_grants
                    tables_manifest.append(tbl_entry)
                    all_tables.append(tbl_entry)

                sch_entry = dict(sch)
                sch_entry["grants"] = sch_grants
                sch_entry["tables"] = tables_manifest
                schemas_manifest.append(sch_entry)
                all_schemas.append(sch_entry)

            cat_entry = dict(cat)
            cat_entry["grants"] = cat_grants
            cat_entry["schemas"] = schemas_manifest
            catalogs_manifest.append(cat_entry)

        # 2. Cluster Policies
        policies = self.export_cluster_policies()

        # 3. Workflows / Jobs
        jobs = self.export_jobs()

        bundle = {
            "metadata_version": "1.0.0",
            "export_timestamp_utc": export_timestamp,
            "source_workspace": self.host,
            "execution_mode": "MockMode" if self.mock_mode else "LiveAzure",
            "schedule_frequency": "Every 6 Hours (0 */6 * * *)",
            "target_storage": {
                "account": self.storage_account,
                "container": self.storage_container,
                "base_path": "databricks/unity-catalog/"
            },
            "unity_catalog": {
                "catalog_count": len(catalogs_manifest),
                "catalogs": catalogs_manifest,
                "schemas_summary": all_schemas,
                "tables_summary": all_tables,
                "grants_summary": all_grants
            },
            "cluster_policies": {
                "count": len(policies),
                "policies": policies
            },
            "jobs_workflows": {
                "count": len(jobs),
                "jobs": jobs
            }
        }

        logger.info(
            f"Export completed successfully: {len(catalogs_manifest)} catalogs, "
            f"{len(policies)} cluster policies, {len(jobs)} jobs."
        )
        return bundle

    # --------------------------------------------------------------------------
    # Persistence & Cloud Upload
    # --------------------------------------------------------------------------
    def save_to_file(self, data: Dict[str, Any], custom_filename: Optional[str] = None) -> str:
        """Saves metadata bundle to timestamped JSON file, individual component files, and a latest reference."""
        os.makedirs(self.output_dir, exist_ok=True)
        ts_slug = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%S")

        # 1. Consolidated timestamped bundle
        filename = custom_filename or f"databricks_metadata_export_{ts_slug}.json"
        filepath = os.path.join(self.output_dir, filename)

        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

        # 2. Write latest pointer file
        latest_path = os.path.join(self.output_dir, "databricks_metadata_export_latest.json")
        with open(latest_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

        # 3. Individual component files in timestamped backup directory
        backup_dir = os.path.join(self.output_dir, f"databricks_backup_{ts_slug}")
        os.makedirs(backup_dir, exist_ok=True)

        components = {
            "catalogs.json": data.get("unity_catalog", {}).get("catalogs", []),
            "schemas.json": data.get("unity_catalog", {}).get("schemas_summary", []),
            "tables.json": data.get("unity_catalog", {}).get("tables_summary", []),
            "grants.json": data.get("unity_catalog", {}).get("grants_summary", []),
            "cluster-policies.json": data.get("cluster_policies", {}).get("policies", []),
            "jobs.json": data.get("jobs_workflows", {}).get("jobs", []),
            "manifest.json": {
                "metadata_version": data.get("metadata_version"),
                "export_timestamp_utc": data.get("export_timestamp_utc"),
                "source_workspace": data.get("source_workspace"),
                "execution_mode": data.get("execution_mode"),
                "target_storage": data.get("target_storage"),
                "counts": {
                    "catalogs": data.get("unity_catalog", {}).get("catalog_count", 0),
                    "cluster_policies": data.get("cluster_policies", {}).get("count", 0),
                    "jobs": data.get("jobs_workflows", {}).get("count", 0)
                }
            }
        }

        for comp_name, comp_data in components.items():
            comp_path = os.path.join(backup_dir, comp_name)
            with open(comp_path, "w", encoding="utf-8") as f:
                json.dump(comp_data, f, indent=2)

        logger.info(f"Metadata export saved locally to: {filepath}, {latest_path}, and directory {backup_dir}")
        return filepath

    def upload_to_adls(self, local_filepath: str) -> bool:
        """Uploads export file and timestamped component files to ADLS Gen2 geo-redundant storage."""
        blob_name = f"databricks/unity-catalog/{os.path.basename(local_filepath)}"
        logger.info(f"Initiating upload of {local_filepath} to ADLS: {self.storage_container}/{blob_name}")

        if self.mock_mode:
            logger.info(f"[MockMode] Emulated upload of {blob_name} to ADLS Gen2 ({self.storage_account}). Status: HTTP 201 Created.")
            return True

        # Extract timestamp slug from filename (e.g. databricks_metadata_export_20261124_102500.json)
        ts_slug = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%S")
        backup_dir = os.path.join(self.output_dir, f"databricks_backup_{ts_slug}")
        if not os.path.exists(backup_dir):
            # Find latest matching backup dir
            subdirs = [d for d in os.listdir(self.output_dir) if d.startswith("databricks_backup_")]
            if subdirs:
                subdirs.sort()
                backup_dir = os.path.join(self.output_dir, subdirs[-1])
                ts_slug = subdirs[-1].replace("databricks_backup_", "")

        # 1. Try Azure Storage SDK if available
        if BlobServiceClient and DefaultAzureCredential:
            try:
                account_url = f"https://{self.storage_account}.blob.core.windows.net"
                credential = DefaultAzureCredential()
                blob_service_client = BlobServiceClient(account_url=account_url, credential=credential)

                # Upload consolidated bundle
                blob_client = blob_service_client.get_blob_client(container=self.storage_container, blob=blob_name)
                with open(local_filepath, "rb") as data:
                    blob_client.upload_blob(data, overwrite=True)
                logger.info(f"Successfully uploaded {blob_name} to ADLS Gen2 via Azure SDK.")

                # Upload component files to dr-metadata-backups/<timestamp>/
                if os.path.exists(backup_dir):
                    for fname in os.listdir(backup_dir):
                        fpath = os.path.join(backup_dir, fname)
                        if os.path.isfile(fpath):
                            c_blob = f"{ts_slug}/{fname}"
                            cb_client = blob_service_client.get_blob_client(container=self.storage_container, blob=c_blob)
                            with open(fpath, "rb") as c_data:
                                cb_client.upload_blob(c_data, overwrite=True)
                            logger.info(f"Uploaded component {c_blob} to ADLS Gen2.")
                return True
            except Exception as e:
                logger.warning(f"Azure SDK upload failed ({e}); falling back to Azure CLI...")

        # 2. Azure CLI upload fallback (using authenticated CLI session)
        try:
            logger.info("Uploading metadata backup via Azure CLI (auth-mode login)...")
            # Upload consolidated file
            cmd_main = [
                "az", "storage", "blob", "upload",
                "--account-name", self.storage_account,
                "-c", self.storage_container,
                "--name", blob_name,
                "--file", local_filepath,
                "--auth-mode", "login",
                "--overwrite"
            ]
            subprocess.run(cmd_main, check=True, capture_output=True, text=True, shell=True)
            logger.info(f"Uploaded {blob_name} via Azure CLI.")

            # Upload directory components to <timestamp_slug>/
            if os.path.exists(backup_dir):
                for fname in os.listdir(backup_dir):
                    fpath = os.path.join(backup_dir, fname)
                    if os.path.isfile(fpath):
                        c_blob = f"{ts_slug}/{fname}"
                        cmd_comp = [
                            "az", "storage", "blob", "upload",
                            "--account-name", self.storage_account,
                            "-c", self.storage_container,
                            "--name", c_blob,
                            "--file", fpath,
                            "--auth-mode", "login",
                            "--overwrite"
                        ]
                        subprocess.run(cmd_comp, check=True, capture_output=True, text=True, shell=True)
                        logger.info(f"Uploaded component {c_blob} via Azure CLI.")
            return True
        except Exception as ex:
            logger.error(f"Failed to upload to ADLS Gen2 via Azure CLI: {ex}")
            return False


def main():
    parser = argparse.ArgumentParser(description="Azure Databricks Unity Catalog Metadata Exporter")
    parser.add_argument("--mock", action="store_true", help="Run in mock/simulation mode")
    parser.add_argument("--config", type=str, help="Path to config.example.json")
    parser.add_argument("--output-dir", type=str, default="reports", help="Output directory for reports")
    parser.add_argument("--host", type=str, help="Databricks workspace URL")
    parser.add_argument("--token", type=str, help="Databricks access token")
    parser.add_argument("--upload", action="store_true", help="Upload metadata bundle to ADLS Gen2")
    parser.add_argument("--log-level", type=str, default="INFO", choices=["DEBUG", "INFO", "WARN", "ERROR"])

    args = parser.parse_args()

    if args.log_level:
        logger.setLevel(getattr(logging, args.log_level))

    exporter = DatabricksMetadataExporter(
        host=args.host,
        token=args.token,
        config_path=args.config,
        mock_mode=args.mock,
        output_dir=args.output_dir
    )

    data = exporter.export_all()
    saved_path = exporter.save_to_file(data)

    if args.upload or exporter.mock_mode:
        exporter.upload_to_adls(saved_path)

    print("\n=================== DATABRICKS METADATA EXPORT SUMMARY ===================")
    print(f"Timestamp (UTC): {data['export_timestamp_utc']}")
    print(f"Execution Mode:  {data['execution_mode']}")
    print(f"Catalogs:        {data['unity_catalog']['catalog_count']}")
    print(f"Cluster Policies:{data['cluster_policies']['count']}")
    print(f"Jobs / Workflows:{data['jobs_workflows']['count']}")
    print(f"Export File:     {saved_path}")
    print("==========================================================================\n")


if __name__ == "__main__":
    main()
