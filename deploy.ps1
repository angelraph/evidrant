# Builds the website and puts it online. Vercel serves the finished pages from the public folder.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
npm --prefix web run build
if ($LASTEXITCODE) { exit 1 }
if (Test-Path public) { Remove-Item public -Recurse -Force }
Copy-Item web/dist public -Recurse
$ErrorActionPreference = "Continue"     # Vercel writes ordinary notices to the error stream.
vercel deploy --prod --yes
