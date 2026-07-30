$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
python scripts/build_release.py
exit $LASTEXITCODE
