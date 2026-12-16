<#
Deploys the Regional Performance Dashboard to a Fabric workspace with the Fabric CLI - no Power BI Desktop needed.

  1. Creates a Lakehouse (if missing) and uploads the CSVs from .\data to Files/regional_performance
  2. Stages the semantic model so it reads the CSVs from OneLake instead of a local folder
  3. Imports the semantic model and triggers a refresh
  4. Stages the report bound to the deployed model (byConnection) and imports it

Usage (from the project folder):
  .\scripts\deploy_to_fabric.ps1 -Workspace "My Portfolio"
  .\scripts\deploy_to_fabric.ps1 -Workspace "My Portfolio" -RefreshOnly      # after setting data source credentials once

Requires: Fabric CLI (pip install ms-fabric-cli) and `fab auth login`. The workspace must be on a Fabric / trial capacity (Lakehouse).
#>
param(
    [Parameter(Mandatory = $true)][string]$Workspace,
    [string]$Lakehouse = "LH_RegionalPerformance",
    [string]$ModelName = "RegionalPerformance",
    [string]$ReportName = "Regional Performance Dashboard",
    [switch]$RefreshOnly
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$BuildDir    = Join-Path $ProjectRoot '.build'
$WsPath      = "$Workspace.Workspace"
$LhPath      = "$WsPath/$Lakehouse.Lakehouse"
$ModelPath   = "$WsPath/$ModelName.SemanticModel"
$RptPath     = "$WsPath/$ReportName.Report"
$FilesFolder = "regional_performance"

function Write-Step([string]$m) { Write-Host ""; Write-Host "==> $m" -ForegroundColor Cyan }
function Invoke-Fab {
    $out = & fab @args 2>&1
    if ($LASTEXITCODE -ne 0) { throw "fab $($args -join ' ') failed:`n$($out | Out-String)" }
    return $out
}
function Get-FabValue([string]$Path, [string]$Query) { ((Invoke-Fab get $Path -q $Query) | Out-String).Trim().Trim('"') }
function Test-FabItem([string]$Path) { ((& fab exists $Path 2>&1) | Out-String) -match 'true' }
function Write-Utf8NoBom([string]$Path, [string]$Text) { [System.IO.File]::WriteAllText($Path, $Text, (New-Object System.Text.UTF8Encoding($false))) }
function Reset-Folder([string]$Path) { if (Test-Path $Path) { Remove-Item $Path -Recurse -Force }; New-Item -ItemType Directory -Path $Path -Force | Out-Null }

function Start-Refresh {
    $wsId    = Get-FabValue $WsPath 'id'
    $modelId = Get-FabValue $ModelPath 'id'
    New-Item -ItemType Directory -Path $BuildDir -Force | Out-Null
    $body = Join-Path $BuildDir 'refresh_body.json'
    Write-Utf8NoBom $body '{"type":"Full"}'
    Invoke-Fab api -A powerbi "groups/$wsId/datasets/$modelId/refreshes" -X post -i $body | Out-Null
    Write-Host "   Refresh started. Waiting for it to finish (up to 10 minutes)..."
    for ($i = 0; $i -lt 40; $i++) {
        Start-Sleep -Seconds 15
        $raw = (& fab api -A powerbi "groups/$wsId/datasets/$modelId/refreshes?`$top=1" 2>&1) | Out-String
        $status = if ($raw -match '"status"\s*:\s*"(\w+)"') { $Matches[1] } else { 'Unknown' }
        Write-Host "   status: $status"
        if ($status -eq 'Completed') { Write-Host "   Refresh completed." -ForegroundColor Green; return $true }
        if ($status -eq 'Failed') {
            Write-Host "   Refresh failed. Details:" -ForegroundColor Yellow
            Write-Host $raw
            return $false
        }
    }
    Write-Host "   Still running - check the refresh history in the semantic model settings." -ForegroundColor Yellow
    return $false
}

# ------------------------------------------------------------------ checks
$status = (& fab auth status 2>&1) | Out-String
if ($LASTEXITCODE -ne 0 -or $status -match 'Not logged in') { throw "Not signed in. Run: fab auth login" }
if (-not (Test-FabItem $WsPath)) { throw "Workspace '$Workspace' not found. Check the name with: fab ls" }

if ($RefreshOnly) {
    Write-Step "Refreshing $ModelPath"
    if (Start-Refresh) { Write-Host "`nDone. Open the report with:  fab open `"$RptPath`"" -ForegroundColor Green }
    return
}

# ------------------------------------------------------------------ 1. Lakehouse + data
Write-Step "Lakehouse $LhPath"
if (-not (Test-FabItem $LhPath)) { Invoke-Fab mkdir $LhPath | Out-Host } else { Write-Host "   already exists" }
$folder = "$LhPath/Files/$FilesFolder"
if (-not (Test-FabItem $folder)) { Invoke-Fab mkdir $folder | Out-Host }

Write-Step "Uploading CSV files to $folder"
Get-ChildItem (Join-Path $ProjectRoot 'data') -Filter *.csv | ForEach-Object {
    Write-Host "   $($_.Name)  ($([math]::Round($_.Length / 1MB, 1)) MB)"
    Invoke-Fab cp $_.FullName "$folder/$($_.Name)" -f | Out-Null
}

$wsId = Get-FabValue $WsPath 'id'
$lhId = Get-FabValue $LhPath 'id'
$oneLakeFolder = "https://onelake.dfs.fabric.microsoft.com/$wsId/$lhId/Files/$FilesFolder/"
Write-Host "   OneLake folder: $oneLakeFolder"

# ------------------------------------------------------------------ 2. Stage + import the semantic model
Write-Step "Staging semantic model to read from OneLake"
$stagedModel = Join-Path $BuildDir "$ModelName.SemanticModel"
Reset-Folder $stagedModel
Copy-Item -Path (Join-Path $ProjectRoot 'RegionalPerformance.SemanticModel\*') -Destination $stagedModel -Recurse -Force
Copy-Item -Path (Join-Path $ProjectRoot 'RegionalPerformance.SemanticModel\.platform') -Destination $stagedModel -Force
Remove-Item (Join-Path $stagedModel '.pbi') -Recurse -Force -ErrorAction SilentlyContinue

$exprFile = Join-Path $stagedModel 'definition\expressions.tmdl'
$expr = Get-Content $exprFile -Raw
$expr = [regex]::Replace($expr, 'expression DataFolder = "[^"]*"', "expression DataFolder = `"$oneLakeFolder`"")
Write-Utf8NoBom $exprFile $expr

Get-ChildItem (Join-Path $stagedModel 'definition\tables') -Filter *.tmdl | ForEach-Object {
    $t = Get-Content $_.FullName -Raw
    $t2 = $t.Replace('File.Contents(DataFolder & ', 'AzureStorage.DataLakeContents(DataFolder & ')
    if ($t2 -ne $t) { Write-Utf8NoBom $_.FullName $t2 }
}

Write-Step "Importing $ModelPath"
Invoke-Fab import $ModelPath -i $stagedModel -f | Out-Host

# ------------------------------------------------------------------ 3. Stage + import the report
Write-Step "Staging report bound to the deployed model"
$modelId = Get-FabValue $ModelPath 'id'
$stagedReport = Join-Path $BuildDir "RegionalPerformance.Report"
Reset-Folder $stagedReport
Copy-Item -Path (Join-Path $ProjectRoot 'RegionalPerformance.Report\*') -Destination $stagedReport -Recurse -Force
Copy-Item -Path (Join-Path $ProjectRoot 'RegionalPerformance.Report\.platform') -Destination $stagedReport -Force
Remove-Item (Join-Path $stagedReport '.pbi') -Recurse -Force -ErrorAction SilentlyContinue
$pbir = [ordered]@{
    '$schema'        = 'https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json'
    version          = '4.0'
    datasetReference = @{ byConnection = @{ connectionString = "semanticmodelid=$modelId" } }
}
Write-Utf8NoBom (Join-Path $stagedReport 'definition.pbir') ($pbir | ConvertTo-Json -Depth 5)

Write-Step "Importing $RptPath"
Invoke-Fab import $RptPath -i $stagedReport -f | Out-Host

# ------------------------------------------------------------------ 4. First refresh
Write-Step "First refresh"
$ok = Start-Refresh
Write-Host ""
if ($ok) {
    Write-Host "Deployed and refreshed. Open the report with:  fab open `"$RptPath`"" -ForegroundColor Green
} else {
    Write-Host "Deployed. The first refresh usually fails until the data source has credentials:" -ForegroundColor Yellow
    Write-Host "  1. In the Fabric portal open workspace '$Workspace' > semantic model '$ModelName' > Settings"
    Write-Host "  2. Data source credentials > Edit credentials > Authentication method: OAuth2 > Sign in"
    Write-Host "  3. Run:  .\scripts\deploy_to_fabric.ps1 -Workspace `"$Workspace`" -RefreshOnly"
}
