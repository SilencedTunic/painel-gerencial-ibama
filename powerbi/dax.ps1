# Executa DAX (ou atualiza os dados) no modelo aberto no Power BI Desktop, pela porta local do msmdsrv.
#   powershell -File powerbi/dax.ps1 -Atualizar
#   powershell -File powerbi/dax.ps1 -Consultas consultas.json -Saida respostas.json
# consultas.json: {"nome": "EVALUATE ..."}; respostas.json: {"nome": [[linha], ...]} ou {"nome": {"erro": "..."}}
param([switch]$Atualizar, [string]$Consultas, [string]$Saida, [int]$Segundos = 600)
$ErrorActionPreference = 'Stop'
$bin = 'C:\Program Files\Microsoft Power BI Desktop\bin'
[void][Reflection.Assembly]::LoadFrom((Join-Path $bin 'Microsoft.PowerBI.AdomdClient.dll'))
$srv = @(Get-CimInstance Win32_Process -Filter "Name='msmdsrv.exe'")
if ($srv.Count -ne 1) { throw "esperado um Power BI Desktop aberto; encontrados $($srv.Count)" }
$porta = (Get-NetTCPConnection -OwningProcess $srv[0].ProcessId -State Listen | Select-Object -First 1).LocalPort
$con = New-Object Microsoft.AnalysisServices.AdomdClient.AdomdConnection "Data Source=localhost:$porta"
$con.Open()
$cmd = $con.CreateCommand(); $cmd.CommandTimeout = $Segundos
$cmd.CommandText = 'SELECT [CATALOG_NAME] FROM $SYSTEM.DBSCHEMA_CATALOGS'
$r = $cmd.ExecuteReader(); [void]$r.Read(); $base = $r.GetString(0); $r.Close()
if ($Atualizar) {
    $t = Get-Date
    $cmd.CommandText = '{"refresh": {"type": "full", "objects": [{"database": "' + $base + '"}]}}'
    [void]$cmd.ExecuteNonQuery()
    "atualizado em $([int]((Get-Date) - $t).TotalSeconds) s"
}
if ($Consultas) {
    $q = [IO.File]::ReadAllText($Consultas) | ConvertFrom-Json
    $res = [ordered]@{}
    foreach ($p in $q.PSObject.Properties) {
        try {
            $cmd.CommandText = $p.Value
            $r = $cmd.ExecuteReader(); $linhas = New-Object System.Collections.ArrayList
            while ($r.Read()) {
                $l = @(); for ($i = 0; $i -lt $r.FieldCount; $i++) {
                    $v = $r.GetValue($i)
                    if ($v -is [datetime]) { $v = $v.ToString('yyyy-MM-dd') } elseif ($v -is [DBNull]) { $v = $null }
                    $l += , $v }
                [void]$linhas.Add($l) }
            $r.Close(); $res[$p.Name] = $linhas
        } catch { if ($r -and -not $r.IsClosed) { $r.Close() }; $res[$p.Name] = @{ erro = $_.Exception.InnerException.Message + $_.Exception.Message } }
    }
    [IO.File]::WriteAllText($Saida, (ConvertTo-Json $res -Depth 6 -Compress), (New-Object Text.UTF8Encoding $false))
}
$con.Close()
