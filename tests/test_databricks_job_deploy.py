"""
Unit tests for Databricks Backup Job Deployer & Validator.
Validates cron schedule parsing, pause_status validation, ephemeral compute checks,
task dependency verification, and mock deployment report emission.
"""

import os
import sys
import json
import shutil
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from scripts.databricks.deploy_backup_job import DatabricksJobDeployer


class TestDatabricksJobDeploy(unittest.TestCase):
    """Test suite for DatabricksJobDeployer."""

    def setUp(self):
        """Creates temporary test workspace and valid mock job config."""
        self.test_dir = tempfile.mkdtemp(prefix="dr_test_job_")
        self.output_report = os.path.join(self.test_dir, "test_job_report.md")

        self.valid_job_config = {
            "name": "DR-Databricks-Metadata-Export-Sync",
            "schedule": {
                "quartz_cron_expression": "0 0 */6 * * ?",
                "timezone_id": "UTC",
                "pause_status": "PAUSED"
            },
            "max_concurrent_runs": 1,
            "job_clusters": [
                {
                    "job_cluster_key": "dr_cluster",
                    "new_cluster": {
                        "spark_version": "14.3.x-scala2.12",
                        "node_type_id": "Standard_D4ds_v5",
                        "autotermination_minutes": 10,
                        "num_workers": 0,
                        "spark_env_vars": {
                            "PRIMARY_STORAGE_ACCOUNT": "stgdataplatformeastus",
                            "STORAGE_CONTAINER_METADATA": "dr-metadata-backups"
                        }
                    }
                }
            ],
            "tasks": [
                {
                    "task_key": "export_databricks_metadata",
                    "job_cluster_key": "dr_cluster"
                },
                {
                    "task_key": "validate_restore_readiness",
                    "job_cluster_key": "dr_cluster",
                    "depends_on": [{"task_key": "export_databricks_metadata"}]
                }
            ],
            "email_notifications": {
                "on_failure": ["dataops@enterprise.com"]
            }
        }

        self.config_file = os.path.join(self.test_dir, "test_job.json")
        with open(self.config_file, "w", encoding="utf-8") as f:
            json.dump(self.valid_job_config, f, indent=2)

    def tearDown(self):
        """Cleans up temporary directory."""
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir)

    def test_load_and_validate_valid_config(self):
        """Verifies that a valid job config passes all checks."""
        deployer = DatabricksJobDeployer(
            config_path=self.config_file,
            mock_mode=True
        )
        cfg = deployer.load_and_validate_config()
        self.assertEqual(cfg["name"], "DR-Databricks-Metadata-Export-Sync")
        failures = [c for c in deployer.validation_checks if c["status"] == "FAIL"]
        self.assertEqual(len(failures), 0)

    def test_invalid_cron_schedule(self):
        """Verifies detection of incorrect cron expression."""
        bad_config = dict(self.valid_job_config)
        bad_config["schedule"]["quartz_cron_expression"] = "0 * * * *"
        bad_file = os.path.join(self.test_dir, "bad_cron.json")
        with open(bad_file, "w", encoding="utf-8") as f:
            json.dump(bad_config, f)

        deployer = DatabricksJobDeployer(config_path=bad_file, mock_mode=True)
        deployer.load_and_validate_config()
        cron_check = next(c for c in deployer.validation_checks if c["check"] == "6-Hour Cron Schedule")
        self.assertEqual(cron_check["status"], "FAIL")

    def test_unpaused_initial_schedule(self):
        """Verifies detection of unpaused initial schedule."""
        unpaused_config = dict(self.valid_job_config)
        unpaused_config["schedule"]["pause_status"] = "UNPAUSED"
        unpaused_file = os.path.join(self.test_dir, "unpaused.json")
        with open(unpaused_file, "w", encoding="utf-8") as f:
            json.dump(unpaused_config, f)

        deployer = DatabricksJobDeployer(config_path=unpaused_file, mock_mode=True)
        deployer.load_and_validate_config()
        pause_check = next(c for c in deployer.validation_checks if c["check"] == "Initial Schedule State")
        self.assertEqual(pause_check["status"], "FAIL")

    def test_permanent_cluster_detection(self):
        """Verifies detection of permanent running compute."""
        perm_config = dict(self.valid_job_config)
        perm_config["tasks"][0]["existing_cluster_id"] = "1024-cluster-id"
        perm_file = os.path.join(self.test_dir, "perm_cluster.json")
        with open(perm_file, "w", encoding="utf-8") as f:
            json.dump(perm_config, f)

        deployer = DatabricksJobDeployer(config_path=perm_file, mock_mode=True)
        deployer.load_and_validate_config()
        comp_check = next(c for c in deployer.validation_checks if c["check"] == "Ephemeral Compute Architecture")
        self.assertEqual(comp_check["status"], "FAIL")

    def test_deploy_mock_mode(self):
        """Verifies mock deployment and report generation."""
        deployer = DatabricksJobDeployer(
            config_path=self.config_file,
            mock_mode=True
        )
        res = deployer.deploy_or_prepare()
        self.assertEqual(res["status"], "DEPLOYED_MOCK")
        self.assertEqual(res["schedule_status"], "PAUSED")
        self.assertEqual(res["job_id"], 104501)

        report = deployer.generate_report(res, output_path=self.output_report)
        self.assertTrue(os.path.exists(report))


if __name__ == "__main__":
    unittest.main()
