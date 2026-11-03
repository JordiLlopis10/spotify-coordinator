<#
  Bloqueo de webs de Spotify Coordinator (v2.0). Lo ejecuta la tarea programada
  "SpotifyCoordinator-Hosts" con privilegios, desde C:\Program Files\SpotifyCoordinator\.

  Recibe solo DATOS (un JSON con la lista de dominios) desde la carpeta de la app, que es de
  escritura para el usuario, así que no se fía de nada de lo que lee:
  - el id, la acción y cada dominio se validan (solo letras, números, guiones y puntos);
  - si algo no vale, no toca el hosts;
  - solo escribe o quita su propia sección, marcada; el resto del hosts queda igual, byte a byte;
  - no sigue enlaces simbólicos al leer la petición ni al escribir el resultado.

  -HostsPath y -NoFlush existen para los tests (un hosts temporal, sin vaciar la caché DNS).
#>
param(
    [Parameter(Mandatory = $true)][string]$Request,
    [Parameter(Mandatory = $true)][string]$Result,
    [string]$HostsPath = "$env:SystemRoot\System32\drivers\etc\hosts",
    [switch]$NoFlush
)
$ErrorActionPreference = 'Stop'
$StartMarker = '# Focus Study Assistant - Start'
$EndMarker = '# Focus Study Assistant - End'
$Subdomains = @('', 'www.', 'm.', 'mobile.')
$MaxDomains = 500
$Latin1 = [System.Text.Encoding]::GetEncoding(28591)  # byte a byte: no cambia nada al reescribir

function Test-Link([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { return $false }
    $item = Get-Item -LiteralPath $Path -Force
    return [bool]($item.Attributes -band [IO.FileAttributes]::ReparsePoint)
}

function Write-Result([string]$Id, [bool]$Ok, [string]$Message, [int]$Count) {
    $parent = Split-Path -Parent $Result
    if ((Test-Link $Result) -or (Test-Link $parent)) { return }  # no escribir a través de un enlace
    if (Test-Path -LiteralPath $Result) { Remove-Item -LiteralPath $Result -Force }
    $json = @{ id = $Id; ok = $Ok; message = $Message; count = $Count } | ConvertTo-Json -Compress
    [IO.File]::WriteAllText($Result, $json, (New-Object System.Text.UTF8Encoding($false)))
}

function Remove-Section([string]$Text) {
    $start = $Text.IndexOf($StartMarker)
    if ($start -lt 0) { return $Text }
    if ($start -gt 0 -and $Text[$start - 1] -ne "`n") { return $Text }  # no está al inicio de línea
    $end = $Text.IndexOf($EndMarker, $start)
    if ($end -lt 0) { return $Text.Substring(0, $start) }  # sección cortada: se quita hasta el final
    $cutEnd = $end + $EndMarker.Length
    if ($cutEnd -lt $Text.Length -and $Text[$cutEnd] -eq "`r") { $cutEnd++ }
    if ($cutEnd -lt $Text.Length -and $Text[$cutEnd] -eq "`n") { $cutEnd++ }
    $cutStart = $start
    $lineEnd = $Text.IndexOf("`n", $start)
    $firstLine = if ($lineEnd -ge 0) { $Text.Substring($start, $lineEnd - $start) } else { $Text.Substring($start) }
    if ($firstLine.TrimEnd("`r").EndsWith(' +nl')) {
        # al aplicarla se añadió un salto de línea antes de la sección: se quita también
        if ($cutStart -gt 0 -and $Text[$cutStart - 1] -eq "`n") { $cutStart-- }
        if ($cutStart -gt 0 -and $Text[$cutStart - 1] -eq "`r") { $cutStart-- }
    }
    return $Text.Substring(0, $cutStart) + $Text.Substring($cutEnd)
}

function Add-Section([string]$Text, [string[]]$Domains) {
    $base = Remove-Section $Text
    if ($Domains.Count -eq 0) { return $base }
    $nl = if ($base.Contains("`r`n") -or -not $base.Contains("`n")) { "`r`n" } else { "`n" }
    $sep = ''
    $flag = ''
    if ($base.Length -gt 0 -and -not $base.EndsWith("`n")) { $sep = $nl; $flag = ' +nl' }
    $lines = New-Object System.Text.StringBuilder
    [void]$lines.Append("$StartMarker$flag$nl")
    foreach ($domain in $Domains) {
        foreach ($prefix in $Subdomains) {
            [void]$lines.Append("127.0.0.1 $prefix$domain$nl")
            [void]$lines.Append("::1 $prefix$domain$nl")
        }
    }
    [void]$lines.Append("$EndMarker$nl")
    return $base + $sep + $lines.ToString()
}

$id = ''
try {
    if (Test-Link $Request) { throw 'La petición es un enlace simbólico' }
    $req = [IO.File]::ReadAllText($Request) | ConvertFrom-Json
    $id = [string]$req.id
    if ($id -notmatch '^[0-9a-f]{32}$') { $id = ''; throw 'Petición sin id válido' }
    $action = [string]$req.action
    if ($action -ne 'apply' -and $action -ne 'remove') { throw 'Acción desconocida' }

    $domains = @()
    if ($action -eq 'apply') {
        $raw = @($req.domains)
        if ($raw.Count -gt $MaxDomains) { throw "Demasiados dominios (máximo $MaxDomains)" }
        foreach ($d in $raw) {
            if ($d -isnot [string]) { throw 'Dominio no válido' }
            $value = $d.Trim().ToLowerInvariant()
            if ($value.StartsWith('*.')) { $value = $value.Substring(2) }
            if ($value.Length -gt 253 -or $value -cnotmatch '^([a-z0-9-]+\.)+[a-z0-9-]+$') {
                throw 'Dominio no válido'
            }
            $domains += $value
        }
        $domains = @($domains | Sort-Object -Unique)
    }

    $original = ''
    if (Test-Path -LiteralPath $HostsPath) {
        if (Test-Link $HostsPath) { throw 'El fichero hosts es un enlace simbólico' }
        $original = $Latin1.GetString([IO.File]::ReadAllBytes($HostsPath))
    }
    $updated = Add-Section $original $domains
    if ($updated -cne $original) {
        $bytes = $Latin1.GetBytes($updated)
        if (Test-Path -LiteralPath $HostsPath) {
            $tmp = "$HostsPath.fsa.tmp"
            [IO.File]::WriteAllBytes($tmp, $bytes)
            [IO.File]::Replace($tmp, $HostsPath, "$HostsPath.fsa.bak")  # conserva permisos
        } else {
            [IO.File]::WriteAllBytes($HostsPath, $bytes)
        }
        if (-not $NoFlush) { & ipconfig.exe /flushdns | Out-Null }
    }
    Write-Result $id $true '' $domains.Count
    exit 0
} catch {
    Write-Result $id $false ([string]$_.Exception.Message) 0
    exit 1
}
