# Azure Key Vault Disaster Recovery Design & Secret Recovery Guide

**Document ID:** `SEC-KEYVAULT-DR-001`  
**Classification:** Enterprise Security & Secret Management  
**Primary Vault:** `kv-prod-eastus-01` (East US)  
**Secondary Vault:** `kv-dr-westus-01` (West US)  
**Authentication Standard:** System-Assigned Managed Identity & Azure RBAC  
**Status:** Approved Architecture & Operational Manual  

---

## 1. Executive Summary & Core Principles

Azure Key Vault provides critical secret, key, and certificate management for the Azure Data Platform, safeguarding storage account access keys, service principal tokens, Microsoft Teams webhooks, and database connection strings.

This document details the multi-region Disaster Recovery (DR) design for Azure Key Vault, verifying regional redundancy assumptions, RBAC governance, Managed Identity integration, and cryptographic secret recovery workflows without exposing plaintext credentials.

### Strict Security Guardrails
1. **Zero Hardcoded Secrets:** Credentials, connection strings, and tokens must never be committed to source code or logged in execution streams.
2. **Azure RBAC Authorization:** Vault access policies are replaced with Azure Role-Based Access Control (RBAC) to enforce centralized, fine-grained access.
3. **Dual-Region Vault Architecture:** A dedicated Key Vault is provisioned in each region to guarantee local availability during catastrophic regional isolation.
4. **Soft-Delete & Purge Protection Enforced:** 90-day retention with purge protection prevents malicious or accidental destruction of cryptographic material.

---

## 2. Regional Redundancy & Architectural Design

```mermaid
flowchart TD
    subgraph PrimaryRegion["Primary Region: East US (Active)"]
        KV_East["Primary Key Vault<br/>kv-prod-eastus-01<br/>(RBAC, Soft-Delete 90d, Purge Protection)"]
        Syn_East["Azure Synapse<br/>(syn-prod-eastus-01)"]
        ADB_East["Azure Databricks<br/>(adb-prod-eastus-01)"]
        Auto_East["Azure Automation<br/>(aa-dataplatform-dr-eastus-01)"]
    end

    subgraph SecondaryRegion["Secondary Region: West US (Standby DR)"]
        KV_West["Secondary Key Vault<br/>kv-dr-westus-01<br/>(RBAC, Soft-Delete 90d, Purge Protection)"]
        Syn_West["Azure Synapse<br/>(syn-dr-westus-01)"]
        ADB_West["Azure Databricks<br/>(adb-dr-westus-01)"]
    end

    subgraph SynchronizationLayer["DevOps-Managed Secret Sync & Backup"]
        ADO["Azure DevOps CD Pipeline /<br/>az keyvault secret backup"]
    end

    Syn_East -->|"Managed Identity"| KV_East
    ADB_East -->|"Access Connector"| KV_East
    Auto_East -->|"Managed Identity"| KV_East

    KV_East -.->|"Encrypted Cryptographic Blob (.bin)<br/>Zero Plaintext Exposure"| ADO
    ADO -.->|"az keyvault secret restore"| KV_West

    Syn_West -->|"Managed Identity"| KV_West
    ADB_West -->|"Access Connector"| KV_West
```

### 2.1 Understanding Azure Key Vault Regionality
- **Platform Regional Behavior:** Key Vault data is replicated within the region and to a secondary paired region by Microsoft for internal durability. However, **the vault endpoint (`https://<vault>.vault.azure.net`) does not failover automatically to secondary read/write access** unless Microsoft declares an official platform disaster.
- **Enterprise DR Pattern:** To guarantee RTO &le; 15 minutes during regional outages, the data platform provisions an independent vault in the secondary region (`kv-dr-westus-01`). Applications in West US are pre-configured to point to the local secondary vault endpoint during DR cutover.

---

## 3. Secret Storage Strategy & Data Classification

Key Vault stores only the minimal set of credentials required to bootstrap the platform:

| Secret Identifier (Name) | Target Consumer | Purpose | Rotation Cadence |
| :--- | :--- | :--- | :---: |
| `TeamsWebhookUrl` | Synapse / Automation / Databricks | Incident War Room alerting webhook URL | 90 Days |
| `DatabricksApiToken` | Azure DevOps CI/CD | Automation deployment token (scoped) | 60 Days |
| `SqlAdminPassword` | DBA Emergency Break-Glass | Dedicated SQL Pool administrator password | 180 Days |
| `LogAnalyticsSharedKey` | Custom Log Ingestion Agents | HMAC authentication key for telemetry | 180 Days |

> [!NOTE]
> Workload-to-storage authentication (Databricks to ADLS Gen2, Synapse to ADLS Gen2) uses **System-Assigned Managed Identity** exclusively, requiring zero stored storage account keys.

---

## 4. Access Control: Azure RBAC Architecture

The platform standardizes on Azure RBAC (`enableRbacAuthorization: true`) rather than legacy Key Vault access policies.

### Standard RBAC Role Mapping
| Identity / Workload | Assigned Azure RBAC Role | Scope |
| :--- | :--- | :--- |
| **Azure Automation Identity** | `Key Vault Secrets User` | Key Vault root or secret-specific |
| **Azure Databricks Access Connector** | `Key Vault Secrets User` | Key Vault root |
| **Synapse Workspace Identity** | `Key Vault Secrets User` | Key Vault root |
| **Azure DevOps Service Connection (OIDC)** | `Key Vault Secrets Officer` | Key Vault root |
| **Cloud Security Administrator** | `Key Vault Administrator` | Key Vault root |

### Azure CLI Assignment Example:
```powershell
# Retrieve Automation Account Principal ID
$automationPrincipal = $(az automation account show `
  --name aa-dataplatform-dr-eastus-01 `
  --resource-group rg-dataplatform-prod-eastus `
  --query identity.principalId -o tsv)

# Assign 'Key Vault Secrets User'
az role assignment create `
  --assignee $automationPrincipal `
  --role "Key Vault Secrets User" `
  --scope "/subscriptions/634797e9-e825-4199-b9c1-40fc24dc3400/resourceGroups/rg-dataplatform-prod-eastus/providers/Microsoft.KeyVault/vaults/kv-prod-eastus-01"
```

---

## 5. Secret Backup, Replication & Recovery Procedures

### 5.1 Encrypted Secret Backup Workflow (Zero Plaintext Exposure)
Azure Key Vault provides native cryptographic backup APIs that download an encrypted blob containing the secret value and its complete version history. **The blob is mathematically unreadable outside an Azure Key Vault in the same subscription/tenant.**

```powershell
# 1. Backup secret to encrypted binary file (Does NOT expose plaintext)
az keyvault secret backup `
  --vault-name kv-prod-eastus-01 `
  --name "TeamsWebhookUrl" `
  --file "C:\SecOps\backups\TeamsWebhookUrl.bin"

# 2. Restore secret to Secondary Key Vault in West US
az keyvault secret restore `
  --vault-name kv-dr-westus-01 `
  --file "C:\SecOps\backups\TeamsWebhookUrl.bin"
```

### 5.2 Automated Secret Sync via Azure DevOps Pipeline
During regular CI/CD runs, non-sensitive secret metadata is synchronized across both regional Key Vaults. Secret values updated in `kv-prod-eastus-01` are backed up as encrypted blobs and restored to `kv-dr-westus-01` automatically.

---

## 6. Disaster Recovery Secret Recovery Runbook

In the event of an East US outage:
1. **Verify Secondary Key Vault Status:**
   ```powershell
   az keyvault show --name kv-dr-westus-01 --query "properties.provisioningState" -o tsv
   ```
2. **Validate Secret Availability in West US:**
   ```powershell
   az keyvault secret list --vault-name kv-dr-westus-01 --query "[].{Name:name, Enabled:attributes.enabled}" -o table
   ```
3. **If Secrets are Missing (Break-Glass Restore):**
   Restore encrypted secret backups from secured storage:
   ```powershell
   Get-ChildItem -Path ".\secops-backups\*.bin" | ForEach-Object {
       Write-Host "Restoring encrypted secret: $($_.BaseName)..."
       az keyvault secret restore --vault-name kv-dr-westus-01 --file $_.FullName
   }
   ```
4. **Soft-Deleted Secret Recovery (Accidental Deletion):**
   If a secret or vault is accidentally deleted:
   ```powershell
   # List deleted secrets
   az keyvault secret list-deleted --vault-name kv-prod-eastus-01 -o table

   # Recover deleted secret
   az keyvault secret recover --vault-name kv-prod-eastus-01 --name "TeamsWebhookUrl"
   ```

---

## 7. Compliance & Audit Verification

- **Soft-Delete:** Verified enabled (`90` days retention).
- **Purge Protection:** Verified enabled.
- **RBAC Authorization:** Verified enabled.
- **Audit Logging:** Integrated with Log Analytics (`AuditEvent` diagnostic category).
