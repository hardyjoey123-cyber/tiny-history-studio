# Cartoon Studio - turn ON automatic startup. Run:  powershell -ExecutionPolicy Bypass -File install-startup.ps1
# It starts when you SIGN IN to Windows, hidden, about a minute after sign-in.
# First choice is a Windows Task Scheduler task; if Windows refuses that, a shortcut in your Startup folder is used.
# Undo with remove-startup.ps1.
$ErrorActionPreference = "Stop"
$app  = Split-Path -Parent $MyInvocation.MyCommand.Path
$name = "Cartoon Studio"
$pyw  = Join-Path $app ".venv\Scripts\pythonw.exe"
if (-not (Test-Path $pyw)) { Write-Output "The studio's Python environment is missing ($pyw)."; exit 1 }
$arguments = "-m toon run --boot"
$lnk = Join-Path ([Environment]::GetFolderPath("Startup")) "$name.lnk"

try {
    $action   = New-ScheduledTaskAction -Execute $pyw -Argument $arguments -WorkingDirectory $app
    $trigger  = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
    $trigger.Delay = "PT60S"
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
                  -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 5) -MultipleInstances IgnoreNew `
                  -Priority 7
    Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Force `
        -Description "Starts the Cartoon Studio (daily cartoon episodes) when you sign in. Remove with cartoons\remove-startup.ps1." | Out-Null
    if (Test-Path $lnk) { Remove-Item $lnk -Confirm:$false }
    Write-Output "Automatic startup is ON (Windows Task Scheduler task '$name', runs when you sign in)."
}
catch {
    $shell = New-Object -ComObject WScript.Shell
    $s = $shell.CreateShortcut($lnk)
    $s.TargetPath = $pyw
    $s.Arguments = $arguments
    $s.WorkingDirectory = $app
    $s.Description = "Starts the Cartoon Studio when you sign in"
    $s.Save()
    Write-Output "Automatic startup is ON (shortcut in your Startup folder; Task Scheduler said: $($_.Exception.Message))."
}
