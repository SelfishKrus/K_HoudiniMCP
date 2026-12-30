param([string]$Python = "python", [switch]$Codex)
$ErrorActionPreference = 'Stop'
$venv = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
if (!(Test-Path $venv)) {
    & $Python -m venv "$PSScriptRoot/.venv"
    if ($LASTEXITCODE) { throw "Python 3.11+ required" }
}
& $venv -m pip install -r "$PSScriptRoot/requirements.txt"
if ($LASTEXITCODE) { throw "SDK installation failed" }
$packages = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'houdini21.0/packages'
New-Item -ItemType Directory -Force -Path $packages | Out-Null
$descriptor = Join-Path $packages 'K_HoudiniMCP.json'
$plugin = (Join-Path $PSScriptRoot 'plugin').Replace('\','/')
if ((Test-Path $descriptor) -and (Get-Content -Raw $descriptor | ConvertFrom-Json).path -ne $plugin) {
    throw "Existing package points to another checkout"
}
$utf8 = [Text.UTF8Encoding]::new($false)
[IO.File]::WriteAllText($descriptor, (@{path=$plugin} | ConvertTo-Json), $utf8)
$router = (Join-Path $PSScriptRoot 'router.py').Replace('\','/')
$command = $venv.Replace('\','/')
$block = @"

[mcp_servers.K_HoudiniMCP]
command = "$command"
args = ["$router"]
tool_timeout_sec = 320
"@
if ($Codex) {
    $config = Join-Path $HOME '.codex/config.toml'
    $existing = if (Test-Path $config) { Get-Content -Raw $config } else { '' }
    if ($existing -match '\[mcp_servers\.K_HoudiniMCP\]') {
        if (!$existing.Contains($router)) { throw "Review existing Codex registration" }
    } else {
        [IO.File]::AppendAllText($config, [Environment]::NewLine + $block + [Environment]::NewLine, $utf8)
    }
}
Write-Output $block
