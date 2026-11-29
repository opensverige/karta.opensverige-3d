$ErrorActionPreference = "Stop"
Set-Location (Resolve-Path (Join-Path $PSScriptRoot ".."))
node --experimental-strip-types --experimental-detect-module renderer/render-tile.ts --district sodermalm
