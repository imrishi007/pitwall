$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$pitwallPython = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $pitwallPython)) {
    throw 'Set up the project environment using the README first.'
}
if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'web/dist/index.html'))) {
    throw 'Build the interface first: npm run build --prefix web'
}
Write-Host 'PitWall: http://127.0.0.1:8765 (Ctrl+C to stop)'
& $pitwallPython -m pitwall.cli serve
