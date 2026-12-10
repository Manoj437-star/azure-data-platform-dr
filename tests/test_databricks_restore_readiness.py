"""
Unit tests for Databricks Restore-Readiness Validator.
Validates backup integrity checking, schema verification, storage remapping,
and error handling for invalid or corrupt packages.
"""

import os
import sys
import json
import shutil
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from scripts.databricks.validate_restore_readiness import DatabricksRestoreReadinessValidator


class TestDatabricksRestoreReadiness(unittest.TestCase):
    """Test suite for DatabricksRestoreReadinessValidator."""

    def setUp(self):
        """Creates temporary test workspace and valid mock backup files."""
        self.test_dir = tempfile.mkdtemp(prefix="dr_test_readiness_")
        self.output_dir = os.path.join(self.test_dir, "reports")

        # Create a valid consolidated backup
        self.valid_data = {
            "metadata_version": "1.0.0",
            "export_timestamp_utc": "2026-11-24T10:00:00.000000+00:00",
            "source_workspace": "https://adb-test-eastus.azuredatabricks.net",
            "execution_mode": "MockMode",
            "target_storage": {
                "account": "stgdataplatformeastus",
                "container": "dr-metadata-backups",
                "base_path": "databricks/unity-catalog/"
            },
            "unity_catalog": {
                "catalog_count": 1,
                "catalogs": [
                    {
                        "name": "corporate_dw",
                        "comment": "Test Warehouse",
                        "storage_root": "abfss://business-gold@stgdataplatformeastus.dfs.core.windows.net/catalogs/corporate_dw"
                    }
                ],
                "schemas_summary": [],
                "tables_summary": [],
                "grants_summary": []
            },
            "cluster_policies": {
                "count": 1,
                "policies": [
                    {"policy_id": "POL-01", "name": "Standard-Policy", "definition": "{}"}
                ]
            },
            "jobs_workflows": {
                "count": 1,
                "jobs": [
                    {"job_id": 1, "settings": {"name": "Test-Job"}}
                ]
            }
        }

        self.valid_file = os.path.join(self.test_dir, "valid_backup.json")
        with open(self.valid_file, "w", encoding="utf-8") as f:
            json.dump(self.valid_data, f, indent=2)

    def tearDown(self):
        """Cleans up temporary directory."""
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir)

    def test_valid_backup_file(self):
        """Tests validation of a valid consolidated backup file."""
        validator = DatabricksRestoreReadinessValidator(
            backup_input=self.valid_file,
            target_storage="stgdataplatformwestus",
            output_dir=self.output_dir
        )
        report = validator.validate()
        self.assertEqual(report["overall_readiness"], "RESTORE_READY")
        self.assertEqual(report["summary"]["failures"], 0)
        self.assertEqual(report["summary"]["passed"], 8)

    def test_missing_root_keys(self):
        """Tests detection of missing mandatory root keys."""
        invalid_data = dict(self.valid_data)
        del invalid_data["unity_catalog"]
        invalid_file = os.path.join(self.test_dir, "missing_keys.json")
        with open(invalid_file, "w", encoding="utf-8") as f:
            json.dump(invalid_data, f)

        validator = DatabricksRestoreReadinessValidator(
            backup_input=invalid_file,
            output_dir=self.output_dir
        )
        report = validator.validate()
        self.assertEqual(report["overall_readiness"], "NOT_READY")
        self.assertGreaterEqual(report["summary"]["failures"], 1)

    def test_corrupt_json_file(self):
        """Tests handling of unparseable JSON file."""
        corrupt_file = os.path.join(self.test_dir, "corrupt.json")
        with open(corrupt_file, "w", encoding="utf-8") as f:
            f.write("{ invalid json [")

        validator = DatabricksRestoreReadinessValidator(
            backup_input=corrupt_file,
            output_dir=self.output_dir
        )
        report = validator.validate()
        self.assertEqual(report["overall_readiness"], "FAIL")
        self.assertEqual(report["summary"]["failures"], 1)

    def test_directory_backup_input(self):
        """Tests validation of a backup directory containing component JSON files."""
        backup_subdir = os.path.join(self.test_dir, "backup_components")
        os.makedirs(backup_subdir, exist_ok=True)

        manifest = {
            "metadata_version": "1.0.0",
            "export_timestamp_utc": "2026-11-24T10:00:00.000000+00:00",
            "source_workspace": "https://adb-test.azuredatabricks.net",
            "execution_mode": "MockMode",
            "target_storage": {"account": "stgdataplatformeastus", "container": "dr-metadata-backups"}
        }
        with open(os.path.join(backup_subdir, "manifest.json"), "w", encoding="utf-8") as f:
            json.dump(manifest, f)
        with open(os.path.join(backup_subdir, "catalogs.json"), "w", encoding="utf-8") as f:
            json.dump([], f)
        with open(os.path.join(backup_subdir, "cluster-policies.json"), "w", encoding="utf-8") as f:
            json.dump([], f)
        with open(os.path.join(backup_subdir, "jobs.json"), "w", encoding="utf-8") as f:
            json.dump([], f)

        validator = DatabricksRestoreReadinessValidator(
            backup_input=backup_subdir,
            output_dir=self.output_dir
        )
        report = validator.validate()
        self.assertEqual(report["overall_readiness"], "RESTORE_READY")
        self.assertEqual(report["summary"]["failures"], 0)

    def test_report_saving(self):
        """Tests JSON and Markdown report emission to disk."""
        validator = DatabricksRestoreReadinessValidator(
            backup_input=self.valid_file,
            output_dir=self.output_dir
        )
        report = validator.validate()
        json_path, md_path = validator.save_reports(report)
        self.assertTrue(os.path.exists(json_path))
        self.assertTrue(os.path.exists(md_path))


if __name__ == "__main__":
    unittest.main()
