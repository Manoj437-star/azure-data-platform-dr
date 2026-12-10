#!/usr/bin/env python3
"""
Unit and integration tests for Synapse Dedicated SQL Pool Backup Validation.
Tests Validate-SynapseBackups.ps1 across all fault-injection and normal scenarios:
1. Three valid restore points (Healthy) - Exit Code 0, Status PASS
2. Missing restore points (<3 available) - Exit Code 1, Status FAIL
3. Delayed restore point (>10h delay) - Exit Code 1, Status FAIL
4. Authentication failure (AAD token error) - Exit Code 1, Status FAIL
5. Azure API failure (HTTP 503 error) - Exit Code 1, Status FAIL
6. Notification failure (HTTP 500 webhook) - Exit Code 1, Status FAIL
7. Webhook URL masking security check
8. Report and 7-day history schema structure validation
"""

import os
import sys
import json
import shutil
import tempfile
import subprocess
import unittest

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PS_SCRIPT = os.path.join(ROOT_DIR, "scripts", "synapse", "Validate-SynapseBackups.ps1")


class TestSynapseBackupValidation(unittest.TestCase):
    """Test suite for Synapse Backup Validation PowerShell script."""

    def setUp(self):
        """Create isolated sandbox directory for report outputs."""
        self.test_dir = tempfile.mkdtemp(prefix="synapse_test_")
        self.report_path = os.path.join(self.test_dir, "test_report.json")
        self.history_path = os.path.join(self.test_dir, "test_history.json")

    def tearDown(self):
        """Clean up temporary sandbox."""
        if os.path.exists(self.test_dir):
            shutil.rmtree(self.test_dir)

    def _run_ps_script(self, scenario: str, extra_args: list = None) -> subprocess.CompletedProcess:
        """Helper to invoke Validate-SynapseBackups.ps1 with parameters."""
        cmd = [
            "powershell", "-ExecutionPolicy", "Bypass", "-File", PS_SCRIPT,
            "-MockMode",
            "-MockScenario", scenario,
            "-ReportPath", self.report_path,
            "-HistoryPath", self.history_path
        ]
        if extra_args:
            cmd.extend(extra_args)
        return subprocess.run(cmd, capture_output=True, text=True)

    def test_scenario_1_healthy(self):
        """Scenario 1: Three valid restore points on an 8-hour cadence within SLA."""
        res = self._run_ps_script("Healthy")
        self.assertEqual(res.returncode, 0, f"Expected 0, got {res.returncode}. Output:\n{res.stdout}")
        self.assertIn("Overall Result: PASS", res.stdout)
        self.assertIn("SLA Verification Successful", res.stdout)

        # Verify report JSON
        self.assertTrue(os.path.exists(self.report_path))
        with open(self.report_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["OverallStatus"], "PASS")
        self.assertEqual(len(data["DedicatedSqlPools"]), 2)
        for pool in data["DedicatedSqlPools"]:
            self.assertEqual(pool["Status"], "PASS")
            self.assertEqual(pool["AvailableRestorePointsCount"], 3)
            self.assertLessEqual(pool["LatestRestorePointAgeHours"], 10.0)

    def test_scenario_2_missing_restore_point(self):
        """Scenario 2: Missing restore point (<3 retained, buffer depleted)."""
        res = self._run_ps_script("MissingRestorePoint")
        self.assertEqual(res.returncode, 1, "Expected exit code 1 on missing restore point SLA breach")
        self.assertIn("Overall Result: FAIL", res.stdout)
        self.assertIn("Retention buffer depleted", res.stdout)

        # Verify report JSON
        self.assertTrue(os.path.exists(self.report_path))
        with open(self.report_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["OverallStatus"], "FAIL")
        sqldw_prod = next(p for p in data["DedicatedSqlPools"] if p["PoolName"] == "sqldw_prod")
        self.assertEqual(sqldw_prod["Status"], "FAIL")
        self.assertIn("Retention buffer depleted", sqldw_prod["BreachReasons"][0])

    def test_scenario_3_delayed_restore_point(self):
        """Scenario 3: Delayed restore point (>10h delay, SLA breach)."""
        res = self._run_ps_script("DelayedRestorePoint")
        self.assertEqual(res.returncode, 1, "Expected exit code 1 on delayed restore point SLA breach")
        self.assertIn("Overall Result: FAIL", res.stdout)
        self.assertIn("exceeds maximum allowed delay", res.stdout)

        # Verify report JSON
        self.assertTrue(os.path.exists(self.report_path))
        with open(self.report_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["OverallStatus"], "FAIL")
        sqldw_prod = next(p for p in data["DedicatedSqlPools"] if p["PoolName"] == "sqldw_prod")
        self.assertEqual(sqldw_prod["Status"], "FAIL")
        self.assertGreater(sqldw_prod["LatestRestorePointAgeHours"], 10.0)

    def test_scenario_4_authentication_failure(self):
        """Scenario 4: Authentication failure (AAD error injected)."""
        res = self._run_ps_script("AuthFailure")
        self.assertEqual(res.returncode, 1, "Expected exit code 1 on authentication failure")
        self.assertIn("Authentication failed", res.stdout)
        self.assertIn("AADSTS700016", res.stdout)

        # Verify report JSON
        self.assertTrue(os.path.exists(self.report_path))
        with open(self.report_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["OverallStatus"], "FAIL")
        self.assertIn("Authentication failed", data["Error"])

    def test_scenario_5_api_failure(self):
        """Scenario 5: Azure API failure (HTTP 503 ServiceUnavailable)."""
        res = self._run_ps_script("ApiFailure")
        self.assertEqual(res.returncode, 1, "Expected exit code 1 on API failure")
        self.assertIn("HTTP 503", res.stdout)

        # Verify report JSON
        self.assertTrue(os.path.exists(self.report_path))
        with open(self.report_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["OverallStatus"], "FAIL")
        self.assertIn("HTTP 503", data["Error"])

    def test_scenario_6_notification_failure(self):
        """Scenario 6: Notification failure (HTTP 500 Webhook delivery error)."""
        res = self._run_ps_script("NotificationFailure")
        self.assertEqual(res.returncode, 1, "Expected exit code 1 on SLA breach with notification failure")
        self.assertIn("Injected Teams Webhook Delivery Failure", res.stdout)
        self.assertIn("Notification failure simulated as expected", res.stdout)

        # Verify report JSON
        self.assertTrue(os.path.exists(self.report_path))
        with open(self.report_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["OverallStatus"], "FAIL")

    def test_scenario_invalid_restore_point(self):
        """Scenario: Invalid restore point (corrupted / unparseable timestamp)."""
        res = self._run_ps_script("InvalidRestorePoint")
        self.assertEqual(res.returncode, 1, "Expected exit code 1 on invalid restore point timestamp")
        self.assertIn("Overall Result: FAIL", res.stdout)
        self.assertIn("Invalid restore point timestamp detected", res.stdout)

        # Verify report JSON
        self.assertTrue(os.path.exists(self.report_path))
        with open(self.report_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["OverallStatus"], "FAIL")
        sqldw_prod = next(p for p in data["DedicatedSqlPools"] if p["PoolName"] == "sqldw_prod")
        self.assertEqual(sqldw_prod["Status"], "FAIL")
        self.assertIn("Invalid or malformed restore point creation timestamp", sqldw_prod["BreachReasons"][0])

    def test_scenario_regional_provisioning_restriction(self):
        """Scenario: Regional provisioning restriction (SqlServerRegionDoesNotAllowProvisioning)."""
        res = self._run_ps_script("RegionalProvisioningRestriction")
        self.assertEqual(res.returncode, 1, "Expected exit code 1 on regional provisioning restriction")
        self.assertIn("SqlServerRegionDoesNotAllowProvisioning", res.stdout)

        # Verify report JSON
        self.assertTrue(os.path.exists(self.report_path))
        with open(self.report_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["OverallStatus"], "FAIL")
        self.assertEqual(data["ErrorCode"], "SqlServerRegionDoesNotAllowProvisioning")
        self.assertTrue(data["RegionalQuotaRestricted"])
        self.assertEqual(data["AffectedRegion"], "eastus")

    def test_webhook_url_masking(self):
        """Security Check: Verify webhook secret tokens are never logged in plain text."""
        secret_webhook = "https://outlook.office.com/webhook/12345678-abcd-1234-ef01-123456789abc@tenant/IncomingWebhook/SECRET_TOKEN_XYZ/98765432"
        res = self._run_ps_script("Healthy", extra_args=["-TeamsWebhookUrl", secret_webhook])
        self.assertNotIn("SECRET_TOKEN_XYZ", res.stdout)
        self.assertIn("[MASKED]", res.stdout)

    def test_history_retention_structure(self):
        """Verifies 7-day rolling validation history file structure and accumulation."""
        # Execute two consecutive healthy runs
        self._run_ps_script("Healthy")
        self._run_ps_script("Healthy")

        self.assertTrue(os.path.exists(self.history_path))
        with open(self.history_path, "r", encoding="utf-8") as f:
            history = json.load(f)

        self.assertIsInstance(history, list)
        self.assertEqual(len(history), 2)
        for entry in history:
            self.assertIn("RunId", entry)
            self.assertIn("TimestampUtc", entry)
            self.assertEqual(entry["OverallStatus"], "PASS")
            self.assertEqual(entry["PoolCount"], 2)


if __name__ == "__main__":
    unittest.main()
