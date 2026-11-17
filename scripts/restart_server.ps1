# Start the DOOGEE chatbot on port 8000.
# The server stops any older copy still running on that port by itself, so this is all you need.
$projectRoot = Split-Path $PSScriptRoot -Parent
Set-Location $projectRoot
Write-Host "Starting DOOGEE chatbot on http://127.0.0.1:8000 ..."
python -m app.server --port 8000
