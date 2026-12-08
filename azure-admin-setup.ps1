# ============================================================================
# ChatUI - Azure admin setup (run ONCE as a Global Admin / Application Admin)
# ============================================================================
# The ChatUI service principal cannot configure the tenant itself (it has no
# directory roles). This script, run from an ADMIN account, does everything
# the app needs:
#   1. Adds SSO sign-in readiness to the app registration
#      (redirect URI + ID token issuance) - enables OIDC single sign-on
#   2. Grants + admin-consents Sites.Read.All (SharePoint connector)
#   3. Checks SharePoint root access and seeds an existing test site
#
# Usage:  powershell -ExecutionPolicy Bypass -File azure-admin-setup.ps1
# Needs:  Azure CLI (az) installed and an admin account in tenant
#         bfaed439-ceab-4fbf-8c43-b2cde39e6320
# ============================================================================

param([string]$TestSitePath = "/sites/ChatUITestSite")

$ErrorActionPreference = "Stop"

$TenantId  = "bfaed439-ceab-4fbf-8c43-b2cde39e6320"
$AppId     = "62a20703-522d-44e6-80d9-db11df271076"


function Get-GraphToken {
    # Delegated Graph token for the logged-in admin (via az)
    $tokenJson = az account get-access-token --tenant $TenantId --resource-type ms-graph 2>$null
    if ($LASTEXITCODE -ne 0) {
        az login --tenant $TenantId --allow-no-subscriptions | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "Azure admin sign-in failed." }
        $tokenJson = az account get-access-token --tenant $TenantId --resource-type ms-graph
        if ($LASTEXITCODE -ne 0) { throw "Could not acquire a Microsoft Graph token." }
    }
    $tok = $tokenJson | ConvertFrom-Json
    return $tok.accessToken
}

function Invoke-Graph {
    param($Method, $Uri, $Body = $null)
    $headers = @{ Authorization = "Bearer $script:GraphToken"; "Content-Type" = "application/json" }
    if ($Body) {
        return Invoke-RestMethod -Method $Method -Uri $Uri -Headers $headers -Body ($Body | ConvertTo-Json -Depth 10)
    }
    return Invoke-RestMethod -Method $Method -Uri $Uri -Headers $headers
}

Write-Host "=== ChatUI Azure admin setup ===" -ForegroundColor Cyan
$script:GraphToken = Get-GraphToken

# ---------------------------------------------------------------- 1. SSO ---
Write-Host "`n[1/3] Configuring app registration for single sign-on (OIDC)..." -ForegroundColor Cyan
$appUri  = "https://graph.microsoft.com/v1.0/applications?`$filter=appId eq '$AppId'"
$app     = (Invoke-Graph -Method GET -Uri $appUri).value[0]
if (-not $app) { throw "App registration $AppId not found" }
$appObjectId = $app.id
$clientSp = Invoke-Graph -Method GET -Uri "https://graph.microsoft.com/v1.0/servicePrincipals(appId='$AppId')"
$spObjectId = $clientSp.id
if (-not $spObjectId) { throw "Enterprise application for $AppId was not found." }

# Microsoft Graph service principal (resource for permission grants)
$graphSp = (Invoke-Graph -Method GET -Uri "https://graph.microsoft.com/v1.0/servicePrincipals?`$filter=appId eq '00000003-0000-0000-c000-000000000000'").value[0]

# Sites.Read.All (application) app role on Microsoft Graph
$sitesRole = $graphSp.appRoles | Where-Object {
    $_.value -eq "Sites.Read.All" -and $_.isEnabled -and $_.allowedMemberTypes -contains "Application"
}
if (-not $sitesRole.id) { throw "Microsoft Graph application role Sites.Read.All was not found." }

$newRedirects = @("http://localhost:8000/auth/callback") + @($app.web.redirectUris | Where-Object { $_ -and $_ -cne "http://localhost:8000/auth/callback" })
$required = @($app.requiredResourceAccess | Where-Object { $_.resourceAppId -ne "00000003-0000-0000-c000-000000000000" })
$graphAccess = @{
    resourceAppId = "00000003-0000-0000-c000-000000000000"
    resourceAccess = @(
        @{ id = $sitesRole.id; type = "Role" },                            # Sites.Read.All (application)
        @{ id = ($graphSp.oauth2PermissionScopes | Where-Object { $_.value -eq "User.Read" }).id; type = "Scope" }  # User.Read (delegated, for SSO sign-in)
    )
}
# keep any existing Graph access entries that are not Sites.Read.All / User.Read
foreach ($existing in ($app.requiredResourceAccess | Where-Object { $_.resourceAppId -eq "00000003-0000-0000-c000-000000000000" })) {
    foreach ($ra in $existing.resourceAccess) {
        $dup = $graphAccess.resourceAccess | Where-Object { $_.id -eq $ra.id }
        if (-not $dup) { $graphAccess.resourceAccess += $ra }
    }
}
$required += $graphAccess

$patchBody = @{
    web = @{
        redirectUris = $newRedirects
        implicitGrantSettings = @{ enableIdTokenIssuance = $true; enableAccessTokenIssuance = [bool]$app.web.implicitGrantSettings.enableAccessTokenIssuance }
    }
    requiredResourceAccess = $required
}
Invoke-Graph -Method PATCH -Uri "https://graph.microsoft.com/v1.0/applications/$appObjectId" -Body $patchBody | Out-Null
Write-Host "[OK] Redirect URI http://localhost:8000/auth/callback added; ID-token (SSO) issuance enabled." -ForegroundColor Green

# ------------------------------------------------- 2. Admin consent -------
Write-Host "`n[2/3] Granting admin consent for Sites.Read.All..." -ForegroundColor Cyan
$already = (Invoke-Graph -Method GET -Uri "https://graph.microsoft.com/v1.0/servicePrincipals/$SpObjectId/appRoleAssignments").value |
           Where-Object { $_.resourceId -eq $graphSp.id -and $_.appRoleId -eq $sitesRole.id }
if ($already) {
    Write-Host "[OK] Sites.Read.All was already consented." -ForegroundColor Green
} else {
    Invoke-Graph -Method POST -Uri "https://graph.microsoft.com/v1.0/servicePrincipals/$SpObjectId/appRoleAssignments" -Body @{
        principalId = $SpObjectId; resourceId = $graphSp.id; appRoleId = $sitesRole.id
    } | Out-Null
    Write-Host "[OK] Admin consent granted for Sites.Read.All (application)." -ForegroundColor Green
}

# --------------------------------------------- 3. SharePoint test data ----
Write-Host "`n[3/3] SharePoint test content..." -ForegroundColor Cyan
$root = Invoke-Graph -Method GET -Uri "https://graph.microsoft.com/v1.0/sites/root"
Write-Host "[OK] SharePoint root is accessible to the signed-in admin." -ForegroundColor Green
$siteHost = ([uri]$root.webUrl).Host
if ($TestSitePath -notmatch '^/(sites|teams)/[^/?#]+$') { throw "Use a server-relative test site path such as /sites/ChatUITestSite." }
try {
    $site = Invoke-Graph -Method GET -Uri "https://graph.microsoft.com/v1.0/sites/${siteHost}:$TestSitePath"
} catch {
    if ($_.Exception.Response.StatusCode.value__ -ne 404) { throw }
    Write-Host "Optional test site $TestSitePath was not found. To seed another test site, pass -TestSitePath with its path." -ForegroundColor Yellow
    return
}

Write-Host "[OK] Site found: $($site.displayName)" -ForegroundColor Green
$drive = (Invoke-Graph -Method GET -Uri "https://graph.microsoft.com/v1.0/sites/$($site.id)/drives").value | Select-Object -First 1
# Create test folder
$folder = Invoke-Graph -Method POST -Uri "https://graph.microsoft.com/v1.0/drives/$($drive.id)/root/children" -Body @{
    name = "ChatUI-Test"; folder = @{}; "@microsoft.graph.conflictBehavior" = "replace"
}
Write-Host "[OK] Folder 'ChatUI-Test' created in '$($drive.name)'." -ForegroundColor Green
# Upload small test files
$files = @{
    "meeting_notes.txt" = "ChatUI test file. The Acme rollout review happens on 12 January 2027. Budget approval is EUR 120,000."
    "prices.csv" = "product,price`nWidget,19.99`nGadget,49.5`nGizmo,7.25"
    "readme.md" = "# ChatUI test corpus`nThese files exist so the SharePoint sync can be tested end to end."
}
foreach ($name in $files.Keys) {
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($files[$name])
    $upUri = "https://graph.microsoft.com/v1.0/drives/$($drive.id)/root:/ChatUI-Test/$($name):/content"
    Invoke-RestMethod -Method PUT -Uri $upUri -Headers @{ Authorization = "Bearer $script:GraphToken" } -Body $bytes | Out-Null
    Write-Host "   uploaded $name" -ForegroundColor Green
}
Write-Host "`nNow open the ChatUI UI > Knowledge sources > SharePoint, search for the site," -ForegroundColor Cyan
Write-Host "browse to the ChatUI-Test folder and click 'Sync this folder'." -ForegroundColor Cyan

Write-Host "`n=== Done. Restart the ChatUI backend to pick up permission changes. ===" -ForegroundColor Cyan
