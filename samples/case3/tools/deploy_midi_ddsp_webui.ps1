param(
    [Parameter(Mandatory = $true)][string]$SshTarget,
    [switch]$CheckOnly
)
$ErrorActionPreference = "Stop"
$Arguments = @((Join-Path $PSScriptRoot "deploy_webui.py"), $SshTarget)
if ($CheckOnly) { $Arguments += "--check-only" }
& python @Arguments
if ($LASTEXITCODE -ne 0) { throw "Case3 frontend deployment failed" }
