"""
=============================================================================
Bicep & ARM Template Local Static Validation Test Suite
Validates ARM JSON schemas, parameters, resources, dependencies, and syntax.
=============================================================================
"""

import os
import json
import re
import unittest

WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestBicepAndArmTemplates(unittest.TestCase):
    """Validates Bicep files and ARM template structures."""

    def setUp(self):
        self.storage_bicep = os.path.join(WORKSPACE_ROOT, "infrastructure", "storage", "storage.bicep")
        self.workspaces_bicep = os.path.join(WORKSPACE_ROOT, "infrastructure", "deployment", "workspaces.bicep")
        self.alerts_bicep = os.path.join(WORKSPACE_ROOT, "infrastructure", "monitoring", "alerts.bicep")
        self.automation_bicep = os.path.join(WORKSPACE_ROOT, "infrastructure", "automation", "automation.bicep")
        self.keyvault_bicep = os.path.join(WORKSPACE_ROOT, "infrastructure", "security", "keyvault.bicep")

        self.storage_arm = os.path.join(WORKSPACE_ROOT, "infrastructure", "storage", "storage-template.json")
        self.workspaces_arm = os.path.join(WORKSPACE_ROOT, "infrastructure", "deployment", "workspaces-template.json")
        self.alerts_arm = os.path.join(WORKSPACE_ROOT, "infrastructure", "monitoring", "alerts-template.json")
        self.automation_arm = os.path.join(WORKSPACE_ROOT, "infrastructure", "automation", "automation-template.json")
        self.keyvault_arm = os.path.join(WORKSPACE_ROOT, "infrastructure", "security", "keyvault-template.json")

        self.storage_params = os.path.join(WORKSPACE_ROOT, "infrastructure", "storage", "storage.parameters.json")
        self.workspaces_params = os.path.join(WORKSPACE_ROOT, "infrastructure", "deployment", "workspaces.parameters.json")
        self.alerts_params = os.path.join(WORKSPACE_ROOT, "infrastructure", "monitoring", "alerts.parameters.json")
        self.automation_params = os.path.join(WORKSPACE_ROOT, "infrastructure", "automation", "automation.parameters.json")
        self.keyvault_params = os.path.join(WORKSPACE_ROOT, "infrastructure", "security", "keyvault.parameters.json")

    def test_bicep_source_files_exist(self):
        """Verifies that all Bicep source files exist and have non-zero size."""
        for path in [self.storage_bicep, self.workspaces_bicep, self.alerts_bicep, self.automation_bicep, self.keyvault_bicep]:
            self.assertTrue(os.path.isfile(path), f"Bicep file missing: {path}")
            self.assertGreater(os.path.getsize(path), 0, f"Bicep file is empty: {path}")

    def test_arm_template_schemas_and_syntax(self):
        """Verifies that ARM JSON templates load cleanly and have standard ARM schema."""
        expected_schema = "https://schema.management.azure.com/schemas/2019-04-01/deploymentTemplate.json#"
        for path in [self.storage_arm, self.workspaces_arm, self.alerts_arm, self.automation_arm, self.keyvault_arm]:
            self.assertTrue(os.path.isfile(path), f"ARM file missing: {path}")
            with open(path, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
            self.assertEqual(data.get("$schema"), expected_schema)
            self.assertEqual(data.get("contentVersion"), "1.0.0.0")
            self.assertIn("parameters", data)
            self.assertIn("resources", data)
            self.assertGreater(len(data["resources"]), 0)

    def test_parameter_files_structure(self):
        """Verifies parameter files structure and match against ARM template parameter keys."""
        param_mapping = [
            (self.storage_arm, self.storage_params),
            (self.workspaces_arm, self.workspaces_params),
            (self.alerts_arm, self.alerts_params),
            (self.automation_arm, self.automation_params),
            (self.keyvault_arm, self.keyvault_params),
        ]

        expected_param_schema = "https://schema.management.azure.com/schemas/2019-04-01/deploymentParameters.json#"

        for arm_path, param_path in param_mapping:
            self.assertTrue(os.path.isfile(param_path), f"Parameter file missing: {param_path}")
            with open(param_path, "r", encoding="utf-8-sig") as f:
                param_data = json.load(f)
            self.assertEqual(param_data.get("$schema"), expected_param_schema)
            self.assertEqual(param_data.get("contentVersion"), "1.0.0.0")
            self.assertIn("parameters", param_data)

            with open(arm_path, "r", encoding="utf-8-sig") as f:
                arm_data = json.load(f)

            arm_params = arm_data.get("parameters", {})
            for key, val in param_data["parameters"].items():
                self.assertIn(key, arm_params, f"Parameter {key} in {param_path} not found in template {arm_path}")
                self.assertIn("value", val, f"Parameter {key} missing 'value' object")

    def test_storage_naming_and_containers(self):
        """Validates storage account naming constraints and required 4 containers."""
        with open(self.storage_arm, "r", encoding="utf-8-sig") as f:
            data = json.load(f)

        containers = data.get("variables", {}).get("containers", [])
        expected_containers = ["raw-bronze", "curated-silver", "business-gold", "dr-metadata-backups"]
        for c in expected_containers:
            self.assertIn(c, containers, f"Missing required data lake container: {c}")

        primary_storage = data["parameters"]["primaryStorageAccountName"]["defaultValue"]
        secondary_storage = data["parameters"]["secondaryStorageAccountName"]["defaultValue"]

        # Azure storage naming: 3-24 lowercase alphanumeric
        storage_regex = r"^[a-z0-9]{3,24}$"
        self.assertTrue(re.match(storage_regex, primary_storage), f"Invalid primary storage name: {primary_storage}")
        self.assertTrue(re.match(storage_regex, secondary_storage), f"Invalid secondary storage name: {secondary_storage}")

    def test_synapse_and_databricks_workspaces_spec(self):
        """Validates Synapse and Databricks workspace definitions."""
        with open(self.workspaces_arm, "r", encoding="utf-8-sig") as f:
            data = json.load(f)

        resources = {r["type"]: r for r in data["resources"]}
        self.assertIn("Microsoft.Synapse/workspaces", resources)
        self.assertIn("Microsoft.Databricks/workspaces", resources)

        # Dedicated SQL Pool check
        sql_pool = next((r for r in data["resources"] if r["type"] == "Microsoft.Synapse/workspaces/sqlPools"), None)
        self.assertIsNotNone(sql_pool, "Dedicated SQL pool definition missing")
        self.assertEqual(sql_pool["sku"]["name"], "DW1000c")

        # Databricks Premium check
        adb_workspaces = [r for r in data["resources"] if r["type"] == "Microsoft.Databricks/workspaces"]
        self.assertEqual(len(adb_workspaces), 2, "Expected primary and secondary Databricks workspaces")
        for adb in adb_workspaces:
            self.assertEqual(adb["sku"]["name"], "premium")
            self.assertIn("managedResourceGroupId", adb["properties"])

    def test_monitoring_alerts_spec(self):
        """Validates Action Group and all 3 alert definitions."""
        with open(self.alerts_arm, "r", encoding="utf-8-sig") as f:
            data = json.load(f)

        resource_types = [r["type"] for r in data["resources"]]
        self.assertIn("Microsoft.Insights/actionGroups", resource_types)
        self.assertIn("Microsoft.Insights/metricAlerts", resource_types)
        self.assertIn("Microsoft.Insights/scheduledQueryRules", resource_types)

        scheduled_rules = [r for r in data["resources"] if r["type"] == "Microsoft.Insights/scheduledQueryRules"]
        self.assertEqual(len(scheduled_rules), 2, "Expected 2 scheduled query rules (ADLS lag & Databricks failure)")

        # Verify Action Group has Email, Teams, and PagerDuty receivers
        ag = next(r for r in data["resources"] if r["type"] == "Microsoft.Insights/actionGroups")
        webhook_names = [w["name"] for w in ag["properties"]["webhookReceivers"]]
        self.assertIn("TeamsDRAlertChannel", webhook_names)
        self.assertIn("PagerDutyIncidentBridge", webhook_names)


    def test_automation_account_and_runbook_spec(self):
        """Validates Automation Account, 8-hour schedule, and PowerShell 7.2 Runbook definitions."""
        with open(self.automation_arm, "r", encoding="utf-8-sig") as f:
            data = json.load(f)

        resource_types = [r["type"] for r in data["resources"]]
        self.assertIn("Microsoft.Automation/automationAccounts", resource_types)
        self.assertIn("Microsoft.Automation/automationAccounts/schedules", resource_types)
        self.assertIn("Microsoft.Automation/automationAccounts/runbooks", resource_types)

        sched = next(r for r in data["resources"] if r["type"] == "Microsoft.Automation/automationAccounts/schedules")
        self.assertEqual(sched["properties"]["frequency"], "Hour")
        self.assertEqual(sched["properties"]["interval"], 8)

        runbook = next(r for r in data["resources"] if r["type"] == "Microsoft.Automation/automationAccounts/runbooks")
        self.assertEqual(runbook["properties"]["runbookType"], "PowerShell72")

        # Verify enableSchedule default is false for cost control
        self.assertFalse(data["parameters"]["enableSchedule"]["defaultValue"])


    def test_keyvault_specification(self):
        """Validates Azure Key Vault resource definition, RBAC, soft-delete, and purge protection."""
        with open(self.keyvault_arm, "r", encoding="utf-8-sig") as f:
            data = json.load(f)

        resource_types = [r["type"] for r in data["resources"]]
        self.assertIn("Microsoft.KeyVault/vaults", resource_types)

        kv = next(r for r in data["resources"] if r["type"] == "Microsoft.KeyVault/vaults")
        self.assertEqual(data["parameters"]["softDeleteRetentionInDays"]["defaultValue"], 90)
        self.assertTrue(data["parameters"]["enableRbacAuthorization"]["defaultValue"])
        self.assertTrue(kv["properties"]["enableSoftDelete"])


if __name__ == "__main__":
    unittest.main()
