<#
  Instala o quita la tarea programada del bloqueo de webs (se ejecuta con permisos de
  administrador: la app lo lanza con el aviso de Windows, UAC, solo al activar o desactivar).

  Instalar: copia hosts_helper.ps1 a C:\Program Files\SpotifyCoordinator\ (allí solo escriben
  los administradores: nadie puede cambiar lo que ejecuta la tarea) y registra la tarea
  "SpotifyCoordinator-Hosts" para este usuario con privilegios. La app la lanza con
  `schtasks /Run` sin más avisos.
  Quitar: limpia la sección del hosts, borra la tarea y la carpeta.

  -TaskName, -TargetDir, -RunLevel, -HostsPath y -NoFlush existen para los tests (una tarea de
  prueba sin privilegios contra un hosts temporal); la app no los usa.
#>
param(
    [Parameter(Mandatory = $true)][ValidateSet('Install', 'Uninstall')][string]$Action,
    [Parameter(Mandatory = $true)][string]$Helper,
    [Parameter(Mandatory = $true)][string]$Request,
    [Parameter(Mandatory = $true)][string]$Result,
    [string]$TaskName = 'SpotifyCoordinator-Hosts',
    [string]$TargetDir = (Join-Path $env:ProgramFiles 'SpotifyCoordinator'),
    [ValidateSet('Highest', 'Limited')][string]$RunLevel = 'Highest',
    [string]$HostsPath = '',
    [switch]$NoFlush
)
$ErrorActionPreference = 'Stop'
$Target = Join-Path $TargetDir 'hosts_helper.ps1'
$PowerShell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$extra = ''
if ($HostsPath) { $extra += " -HostsPath `"$HostsPath`"" }
if ($NoFlush) { $extra += ' -NoFlush' }

if ($Action -eq 'Install') {
    New-Item -ItemType Directory -Force -Path $TargetDir | Out-Null
    Copy-Item -LiteralPath $Helper -Destination $Target -Force
    $arguments = "-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden " +
                 "-File `"$Target`" -Request `"$Request`" -Result `"$Result`"$extra"
    $taskAction = New-ScheduledTaskAction -Execute $PowerShell -Argument $arguments
    $user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel $RunLevel
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -ExecutionTimeLimit (New-TimeSpan -Minutes 1) -MultipleInstances Queue
    Register-ScheduledTask -TaskName $TaskName -Action $taskAction -Principal $principal `
        -Settings $settings -Description 'Spotify Coordinator: bloqueo de webs durante el estudio' `
        -Force | Out-Null
} else {
    if (Test-Path -LiteralPath $Target) {
        # quitar la sección del hosts antes de borrar el ayudante
        $tmp = Join-Path $env:TEMP ("fsa_remove_" + [guid]::NewGuid().ToString('N') + '.json')
        $id = [guid]::NewGuid().ToString('N')
        [IO.File]::WriteAllText($tmp, (@{ id = $id; action = 'remove'; domains = @() } | ConvertTo-Json))
        $helperArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $Target,
                        '-Request', $tmp, '-Result', "$tmp.out")
        if ($HostsPath) { $helperArgs += @('-HostsPath', $HostsPath) }
        if ($NoFlush) { $helperArgs += '-NoFlush' }
        & $PowerShell @helperArgs | Out-Null
        Remove-Item -LiteralPath $tmp, "$tmp.out" -Force -ErrorAction SilentlyContinue
    }
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $TargetDir -Recurse -Force -ErrorAction SilentlyContinue
}
