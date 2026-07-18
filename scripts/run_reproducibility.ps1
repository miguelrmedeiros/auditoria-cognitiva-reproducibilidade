param(
    [ValidateSet('verify', 'core-reuse', 'core-api', 'phase3-reuse', 'phase3-api')]
    [string]$Mode = 'verify'
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $Root '.venv\Scripts\python.exe'

if (-not (Test-Path -LiteralPath $Python)) {
    throw "Ambiente ausente. Crie .venv e instale requirements.txt conforme o README."
}

function Invoke-PythonStep {
    param([string[]]$Arguments)
    & $Python @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Etapa Python falhou: $($Arguments -join ' ')"
    }
}

Push-Location $Root
try {
    if ($Mode -eq 'verify') {
        Invoke-PythonStep @('scripts\verify_reproducibility.py', '--check')
        exit 0
    }

    Invoke-PythonStep @('scripts\verify_reproducibility.py', '--check')

    if ($Mode -in @('core-reuse', 'core-api')) {
        Invoke-PythonStep @('src\generate_event_log.py')
        if ($Mode -eq 'core-reuse') {
            Invoke-PythonStep @('src\run_pipeline.py', '--reuse-llm')
        } else {
            if (-not (Test-Path -LiteralPath (Join-Path $Root 'key.txt'))) {
                throw 'key.txt e obrigatorio para o modo core-api.'
            }
            Invoke-PythonStep @('src\run_pipeline.py', '--model', 'gpt-4.1-mini')
        }
        exit 0
    }

    Invoke-PythonStep @('src\prepare_phase3_sample.py')
    if ($Mode -eq 'phase3-api') {
        if (-not (Test-Path -LiteralPath (Join-Path $Root 'key.txt'))) {
            throw 'key.txt e obrigatorio para o modo phase3-api.'
        }
        Invoke-PythonStep @('src\generate_phase3_llm_diagnostics.py', '--model', 'gpt-4.1-mini')
    } else {
        Invoke-PythonStep @('src\generate_phase3_llm_diagnostics.py', '--reuse-jsonl', 'fixtures\llm\fase_3_llm_diagnostics_v0_1.jsonl')
    }
    Invoke-PythonStep @('src\fill_phase3_assisted_evaluation.py')
    Write-Output 'Pacote assistido gerado. A geracao dos graficos exige o arquivo de avaliacao humana validada; consulte o manual.'
} finally {
    Pop-Location
}
