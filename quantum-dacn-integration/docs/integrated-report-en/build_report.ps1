param([string]$OutputDirectory)

$ErrorActionPreference = 'Stop'
$reportDirectory = $PSScriptRoot
$projectDirectory = [IO.Path]::GetFullPath((Join-Path $reportDirectory '..\..'))
$buildDirectory = Join-Path $projectDirectory 'build\integrated-latex-report-en'
if (-not $OutputDirectory) { $OutputDirectory = Join-Path $projectDirectory 'output\pdf' }
$OutputDirectory = [IO.Path]::GetFullPath($OutputDirectory)
$stem = 'integrated_dacn_quantum_report_en'
$sourceFile = Join-Path $reportDirectory "$stem.tex"
foreach ($tool in @('xelatex', 'biber')) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { throw "Missing $tool. Install MiKTeX/TeX Live with XeLaTeX and Biber." }
}
New-Item -ItemType Directory -Force -Path $buildDirectory, $OutputDirectory | Out-Null
Copy-Item -LiteralPath (Join-Path $reportDirectory 'references.bib') -Destination (Join-Path $buildDirectory 'references.bib')
Push-Location $reportDirectory
try {
    $latexArguments = @('-interaction=nonstopmode', '-halt-on-error', '-file-line-error', "-output-directory=$buildDirectory", $sourceFile)
    & xelatex @latexArguments *> (Join-Path $buildDirectory 'xelatex-pass1.console.log')
    if ($LASTEXITCODE -ne 0) { throw "XeLaTeX failed; inspect $buildDirectory\xelatex-pass1.console.log" }
    & biber "--input-directory=$buildDirectory" "--output-directory=$buildDirectory" $stem *> (Join-Path $buildDirectory 'biber.console.log')
    if ($LASTEXITCODE -ne 0) { throw "Biber failed; inspect $buildDirectory\biber.console.log" }
    foreach ($pass in @(2, 3)) {
        & xelatex @latexArguments *> (Join-Path $buildDirectory "xelatex-pass$pass.console.log")
        if ($LASTEXITCODE -ne 0) { throw "XeLaTeX pass $pass failed; inspect $buildDirectory" }
    }
    $log = Get-Content -LiteralPath (Join-Path $buildDirectory "$stem.log") -Raw -Encoding UTF8
    $issues = [regex]::Matches($log, 'Overfull \\[hv]box|Missing character:|ignored error:|Citation.+undefined|Reference.+undefined|There were undefined references|LaTeX Font Warning')
    if ($issues.Count) { throw "Report still has layout, glyph or reference warnings; inspect $buildDirectory\$stem.log" }
    $targetFile = Join-Path $OutputDirectory "$stem.pdf"
    Copy-Item -LiteralPath (Join-Path $buildDirectory "$stem.pdf") -Destination $targetFile
    Write-Output "Built and checked: $targetFile"
} finally {
    Pop-Location
}
