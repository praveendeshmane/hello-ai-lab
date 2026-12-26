$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '../..')
try {
    python -m unittest discover -s tests -p 'test_phase_b*.py' -v
    if ($LASTEXITCODE) { throw 'Tests failed' }
    python scripts/phase_b.py eval
    if ($LASTEXITCODE) { throw 'Review offline evaluation' }
    python scripts/phase_b.py validate
    if ($LASTEXITCODE) { throw 'Terraform validation failed' }
} finally { Pop-Location }
