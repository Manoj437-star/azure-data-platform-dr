"""
Unit tests for Automated DR Validation Framework.
Compatible with both `pytest` and Python standard `unittest`.
Validates restore invocation, schema validation, data integrity checks,
HMAC signature generation, and Log Analytics telemetry dispatch.
"""

import os
import sys
import json
import base64
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock, patch

# Ensure project root and scripts/dr-tests are in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "scripts", "dr-tests")))
from run_dr_validation import DRValidationRunner


class TestDRValidationFramework(unittest.TestCase):
    """Test suite for DRValidationRunner."""

    def setUp(self):
        """Creates a temporary sandbox environment for validation tests."""
        self.test_dir = tempfile.mkdtemp(prefix="dr_test_val_")
        self.report_path = os.path.join(self.test_dir, "test_dr_report.json")
        self.runner = DRValidationRunner(
            mock_mode=True,
            simulate_failure=False,
            report_path=self.report_path,
            target_pool="test_pool_validation"
        )

    def tearDown(self):
        """Cleans up temporary directory after each test."""
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir)

    def test_runner_initialization(self):
        """Verifies initialization and target parameter mapping."""
        self.assertTrue(self.runner.mock_mode)
        self.assertFalse(self.runner.simulate_failure)
        self.assertEqual(self.runner.target_pool, "test_pool_validation")
        self.assertIn("syn-dr-westus-01", self.runner.secondary_workspace)

    def test_trigger_synapse_restore_mock(self):
        """Verifies simulated Dedicated SQL Pool restore output."""
        restore_info = self.runner.trigger_synapse_restore()
        self.assertEqual(restore_info["status"], "Succeeded")
        self.assertEqual(restore_info["provisioning_state"], "Online")
        self.assertEqual(restore_info["target_pool"], "test_pool_validation")
        self.assertIn(".sql.azuresynapse.net", restore_info["endpoint"])
        self.assertGreater(restore_info["elapsed_seconds"], 0)

    def test_schema_validation_success(self):
        """Verifies schema validation succeeds with compliant tables."""
        passed, checks = self.runner.validate_schema()
        self.assertTrue(passed)
        self.assertEqual(len(checks), 3)
        for check in checks:
            self.assertEqual(check["status"], "PASS")
            self.assertIsNone(check["error"])

    def test_schema_validation_simulated_failure(self):
        """Verifies schema check detects missing columns when simulated failure is enabled."""
        failing_runner = DRValidationRunner(
            mock_mode=True,
            simulate_failure=True,
            report_path=self.report_path
        )
        passed, checks = failing_runner.validate_schema()
        self.assertFalse(passed)
        dim_product_check = next(c for c in checks if c["table_name"] == "dim_product")
        self.assertEqual(dim_product_check["status"], "FAIL")
        self.assertIsNotNone(dim_product_check["error"])

    def test_data_integrity_success(self):
        """Verifies table row counts and canary queries succeed."""
        passed, checks = self.runner.validate_data_integrity()
        self.assertTrue(passed)
        self.assertEqual(len(checks), 4)  # 3 tables + 1 canary query
        for check in checks:
            self.assertEqual(check["status"], "PASS")

    def test_data_integrity_simulated_failure(self):
        """Verifies data integrity check detects row variance and canary checksum error."""
        failing_runner = DRValidationRunner(
            mock_mode=True,
            simulate_failure=True,
            report_path=self.report_path
        )
        passed, checks = failing_runner.validate_data_integrity()
        self.assertFalse(passed)
        fact_orders = next(c for c in checks if c.get("table_name") == "fact_daily_orders")
        self.assertEqual(fact_orders["status"], "FAIL")
        self.assertGreater(fact_orders["variance_percent"], 5.0)

    def test_databricks_uc_replay_validation(self):
        """Verifies Unity Catalog metastore secondary path mapping."""
        passed, details = self.runner.validate_databricks_uc_replay()
        self.assertTrue(passed)
        self.assertEqual(details["status"], "PASS")
        self.assertTrue(details["external_storage_validated"])
        self.assertTrue(details["target_adls_path"].startswith("abfss://"))

    def test_log_analytics_signature_builder(self):
        """Verifies RFC1123 HMAC-SHA256 authorization signature generation."""
        # Use known test values
        self.runner.law_id = "11111111-2222-3333-4444-555555555555"
        self.runner.law_key = base64.b64encode(b"01234567890123456789012345678901").decode("utf-8")
        date_str = "Mon, 24 Nov 2026 01:00:00 GMT"
        signature = self.runner._build_log_analytics_signature(date_str, 128)
        self.assertTrue(signature.startswith(f"SharedKey {self.runner.law_id}:"))
        self.assertGreater(len(signature), 40)

    def test_send_to_log_analytics_mock(self):
        """Verifies mock telemetry dispatch succeeds."""
        dummy_payload = {"test_metric": 42, "event": "DRValidation"}
        success = self.runner.send_to_log_analytics(dummy_payload)
        self.assertTrue(success)

    def test_end_to_end_validation_run_success(self):
        """Verifies full execution pipeline generating passing JSON report."""
        report = self.runner.run_all_validations()
        self.assertEqual(report["overall_status"], "PASS")
        self.assertTrue(os.path.exists(self.report_path))
        with open(self.report_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["overall_status"], "PASS")
        self.assertEqual(data["schema_validation"]["status"], "PASS")
        self.assertEqual(data["data_integrity_validation"]["status"], "PASS")


if __name__ == "__main__":
    unittest.main()
