# Cartoon Studio - turn OFF automatic startup (the studio itself and its episodes are not touched).
$name = "Cartoon Studio"
try { Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction Stop; Write-Output "Removed the Task Scheduler task." } catch { }
$lnk = Join-Path ([Environment]::GetFolderPath("Startup")) "$name.lnk"
if (Test-Path $lnk) { Remove-Item $lnk -Confirm:$false; Write-Output "Removed the Startup-folder shortcut." }
Write-Output "Automatic startup is OFF. Start it by hand with 'Start Cartoon Studio.bat'."
