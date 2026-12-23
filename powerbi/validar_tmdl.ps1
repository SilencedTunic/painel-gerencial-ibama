# Confere o modelo TMDL com a biblioteca do próprio Power BI Desktop (o mesmo leitor que o Desktop usa ao abrir).
# Uso: powershell -ExecutionPolicy Bypass -File powerbi/validar_tmdl.ps1 [-Pasta <...SemanticModel\definition>]
param(
    [string]$Pasta = (Join-Path $PSScriptRoot "PainelGerencialIbama.SemanticModel\definition"),
    [string]$Bin = "C:\Program Files\Microsoft Power BI Desktop\bin"
)
$ErrorActionPreference = "Stop"
if (-not (Test-Path (Join-Path $Bin "Microsoft.PowerBI.Tabular.dll"))) {
    Write-Output "Power BI Desktop não encontrado em $Bin"; exit 2
}
[AppDomain]::CurrentDomain.add_AssemblyResolve({
    param($s, $e)
    $nome = (New-Object Reflection.AssemblyName($e.Name)).Name
    $dll = Join-Path $Bin "$nome.dll"
    if (Test-Path $dll) { return [Reflection.Assembly]::LoadFrom($dll) }
    return $null
})
Add-Type -Path (Join-Path $Bin "Microsoft.PowerBI.Tabular.dll")
try {
    $db = [Microsoft.AnalysisServices.Tabular.TmdlSerializer]::DeserializeDatabaseFromFolder($Pasta)
} catch {
    Write-Output ("TMDL inválido: " + $_.Exception.InnerException.Message + " " + $_.Exception.Message)
    exit 1
}
$medidas = ($db.Model.Tables | ForEach-Object { $_.Measures.Count } | Measure-Object -Sum).Sum
Write-Output ("TMDL ok: {0} tabelas, {1} medidas, {2} relações, compatibilidade {3}" -f `
    $db.Model.Tables.Count, $medidas, $db.Model.Relationships.Count, $db.CompatibilityLevel)
exit 0
