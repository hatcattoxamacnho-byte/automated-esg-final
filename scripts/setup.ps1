# One-time setup for Windows PowerShell
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "Installing Python packages..."
pip install -r requirements.txt

Write-Host "Building GRI Standards knowledge base..."
python scripts/build_gri_kb.py

Write-Host "Running demo pipeline..."
python scripts/run_pipeline.py --demo

Write-Host ""
Write-Host "Setup complete. Outputs in data/output/"
Write-Host "Launch UI: python -m streamlit run app.py"
