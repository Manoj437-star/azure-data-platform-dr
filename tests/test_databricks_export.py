"""
Unit tests for Databricks Unity Catalog Metadata Exporter.
Fully compatible with both `pytest` and Python standard `unittest`.
Validates extraction logic, schema formatting, mock behaviors, and file persistence.
"""

import os
import sys
import json
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock, patch

# Ensure project root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from scripts.databricks.export_metadata import DatabricksMetadataExporter


class TestDatabricksMetadataExport(unittest.TestCase):
    """Test suite for DatabricksMetadataExporter."""

    def setUp(self):
        """Creates a temporary directory for each test run."""
        self.test_dir = tempfile.mkdtemp(prefix="dr_test_databricks_")
        self.output_dir = os.path.join(self.test_dir, "reports")
        self.exporter = DatabricksMetadataExporter(
            host="https://adb-mock-test.azuredatabricks.net",
            token="dapi-mock-token",
            mock_mode=True,
            output_dir=self.output_dir
        )

    def tearDown(self):
        """Cleans up temporary directory after each test."""
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir)

    def test_exporter_initialization(self):
        """Verifies default initialization settings."""
        self.assertTrue(self.exporter.mock_mode)
        self.assertIn("adb-mock-test", self.exporter.host)
        self.assertEqual(self.exporter.token, "dapi-mock-token")
        self.assertEqual(self.exporter.storage_container, "dr-metadata-backups")

    def test_export_catalogs(self):
        """Verifies catalog extraction structure in mock mode."""
        catalogs = self.exporter.export_catalogs()
        self.assertIsInstance(catalogs, list)
        self.assertGreaterEqual(len(catalogs), 2)
        cat_names = [c["name"] for c in catalogs]
        self.assertIn("corporate_dw", cat_names)
        self.assertIn("analytics_sandbox", cat_names)

    def test_export_schemas(self):
        """Verifies schema extraction under a given catalog."""
        schemas = self.exporter.export_schemas("corporate_dw")
        self.assertIsInstance(schemas, list)
        schema_names = [s["name"] for s in schemas]
        self.assertIn("silver", schema_names)
        self.assertIn("gold", schema_names)

    def test_export_tables_schema(self):
        """Verifies table schema, columns, partitions, and storage locations."""
        tables = self.exporter.export_tables("corporate_dw", "gold")
        self.assertGreaterEqual(len(tables), 2)
        table_names = [t["name"] for t in tables]
        self.assertIn("dim_customer", table_names)
        self.assertIn("fact_daily_orders", table_names)

        fact_table = next(t for t in tables if t["name"] == "fact_daily_orders")
        self.assertIn("columns", fact_table)
        self.assertEqual(fact_table["data_source_format"], "DELTA")
        self.assertIn("partition_columns", fact_table)
        self.assertIn("order_date", fact_table["partition_columns"])
        self.assertTrue(fact_table["storage_location"].startswith("abfss://"))

    def test_export_grants(self):
        """Verifies securable access control permission extraction."""
        grants = self.exporter.export_grants("table", "corporate_dw.gold.dim_customer")
        self.assertEqual(grants["securable_type"], "table")
        self.assertIn("privilege_assignments", grants)
        assignments = grants["privilege_assignments"]
        principals = [a["principal"] for a in assignments]
        self.assertIn("aad-group-data-platform-admins", principals)

    def test_export_cluster_policies(self):
        """Verifies cluster policy extraction."""
        policies = self.exporter.export_cluster_policies()
        self.assertGreaterEqual(len(policies), 2)
        names = [p["name"] for p in policies]
        self.assertIn("Standard-DataEngineering-Policy", names)
        self.assertIn("SingleNode-ML-Policy", names)

    def test_export_jobs(self):
        """Verifies Databricks workflow/job DAG extraction."""
        jobs = self.exporter.export_jobs()
        self.assertGreaterEqual(len(jobs), 2)
        job_names = [j["settings"]["name"] for j in jobs]
        self.assertIn("Daily_Gold_Aggregation_Workflow", job_names)
        self.assertIn("Hourly_Telemetry_Ingestion", job_names)

    def test_export_all_bundle_and_save(self):
        """Verifies full bundle assembly, timestamping, and JSON serialization."""
        bundle = self.exporter.export_all()
        self.assertIn("metadata_version", bundle)
        self.assertIn("export_timestamp_utc", bundle)
        self.assertGreaterEqual(bundle["unity_catalog"]["catalog_count"], 2)
        self.assertGreaterEqual(bundle["cluster_policies"]["count"], 2)
        self.assertGreaterEqual(bundle["jobs_workflows"]["count"], 2)

        # Save to file
        saved_file = self.exporter.save_to_file(bundle)
        self.assertTrue(os.path.exists(saved_file))
        with open(saved_file, "r", encoding="utf-8") as f:
            loaded = json.load(f)
        self.assertEqual(loaded["metadata_version"], "1.0.0")

        # Verify latest file
        latest_file = os.path.join(self.exporter.output_dir, "databricks_metadata_export_latest.json")
        self.assertTrue(os.path.exists(latest_file))

    def test_upload_to_adls_mock(self):
        """Verifies mock ADLS upload returns True."""
        result = self.exporter.upload_to_adls("dummy_path.json")
        self.assertTrue(result)

    def test_live_api_get_mocking(self):
        """Verifies live API error handling and status code handling via mock."""
        exporter_live = DatabricksMetadataExporter(
            host="https://adb-live.azuredatabricks.net",
            token="dapi-live-token",
            mock_mode=False
        )
        with patch("scripts.databricks.export_metadata.requests") as mock_requests:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = {"catalogs": [{"name": "live_catalog"}]}
            mock_requests.get.return_value = mock_resp

            catalogs = exporter_live.export_catalogs()
            self.assertEqual(len(catalogs), 1)
            self.assertEqual(catalogs[0]["name"], "live_catalog")


if __name__ == "__main__":
    unittest.main()
