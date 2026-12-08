#!/usr/bin/env pwsh
# Check `npm audit` against documented exceptions in docs/SECURITY-EXCEPTIONS.md.
# Exits 0 if every advisory is accepted, 1 if any new (undocumented) advisory
# appears. Run from anywhere — paths resolve relative to this script.

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$RepoRoot       = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$ExceptionsFile = Join-Path $RepoRoot 'docs\SECURITY-EXCEPTIONS.md'
$FrontendDir    = Join-Path $RepoRoot 'frontend'

if (-not (Test-Path $ExceptionsFile)) {
    Write-Host "ERROR: SECURITY-EXCEPTIONS.md not found at $ExceptionsFile" -ForegroundColor Red
    exit 1
}

$exceptionsText = Get-Content -Raw -Path $ExceptionsFile
$ghsaPattern    = 'GHSA-[a-z0-9]{4}-[a-z0-9]{4}-[a-z0-9]{4}'
$accepted       = @([regex]::Matches($exceptionsText, $ghsaPattern) |
    ForEach-Object { $_.Value } |
    Sort-Object -Unique)

Write-Host "Documented exceptions: $($accepted.Count) GHSA ID(s)"
foreach ($id in $accepted) { Write-Host "  - $id" }
Write-Host ""

Push-Location $FrontendDir
try {
    $auditJson = npm audit --json
    $auditExit = $LASTEXITCODE
} finally {
    Pop-Location
}

if (-not $auditJson) {
    Write-Host "npm audit produced no output (exit=$auditExit)."
    exit 0
}

try {
    $audit = $auditJson | ConvertFrom-Json
} catch {
    Write-Host "ERROR: could not parse npm audit JSON output." -ForegroundColor Red
    Write-Host $auditJson
    exit 1
}

if (-not $audit.PSObject.Properties.Match('vulnerabilities').Count -or
    -not $audit.vulnerabilities -or
    @($audit.vulnerabilities.PSObject.Properties).Count -eq 0) {
    Write-Host "npm audit reports no vulnerabilities. All clear." -ForegroundColor Green
    exit 0
}

# Walk every `via` array and collect GHSA IDs (only `via` objects carry
# the advisory metadata; string entries point to other nodes in the
# dependency graph and would be double-counted).
$found = @{}
foreach ($prop in $audit.vulnerabilities.PSObject.Properties) {
    $vuln = $prop.Value
    foreach ($via in $vuln.via) {
        if ($via -is [string]) { continue }
        if (-not $via.url) { continue }
        $match = [regex]::Match($via.url, $ghsaPattern)
        if (-not $match.Success) { continue }
        $ghsa = $match.Value
        if (-not $found.ContainsKey($ghsa)) { $found[$ghsa] = @() }
        $found[$ghsa] += [pscustomobject]@{
            Package  = $vuln.name
            Severity = $via.severity
            Title    = $via.title
            Url      = $via.url
        }
    }
}

if ($found.Count -eq 0) {
    Write-Host "npm audit reported $(@($audit.vulnerabilities.PSObject.Properties).Count) vulnerable package(s) but no advisories with GHSA URLs were extracted. Inspect manually." -ForegroundColor Yellow
    Write-Host $auditJson
    exit 1
}

$undocumented = @($found.Keys | Where-Object { $accepted -notcontains $_ } | Sort-Object)
$acceptedHits = @($found.Keys | Where-Object { $accepted -contains $_ }    | Sort-Object)

Write-Host "Advisories detected by npm audit:"
foreach ($g in ($found.Keys | Sort-Object)) {
    $status = if ($accepted -contains $g) { 'ACCEPTED' } else { 'NEW     ' }
    $first  = $found[$g][0]
    Write-Host ("  [{0}] {1}  ({2})  {3}" -f $status, $g, $first.Severity, $first.Title)
}
Write-Host ""

if ($undocumented.Count -gt 0) {
    Write-Host "FAIL: $($undocumented.Count) advisory(s) not documented in SECURITY-EXCEPTIONS.md." -ForegroundColor Red
    foreach ($g in $undocumented) {
        Write-Host "  - $g"
        foreach ($entry in $found[$g]) {
            Write-Host "      package=$($entry.Package) severity=$($entry.Severity)"
            Write-Host "      $($entry.Url)"
        }
    }
    Write-Host ""
    Write-Host "Triage and document these in docs/SECURITY-EXCEPTIONS.md before merging." -ForegroundColor Red
    exit 1
}

Write-Host "OK: all $($acceptedHits.Count) advisory(s) are documented as accepted exceptions." -ForegroundColor Green
exit 0
