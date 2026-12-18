# Stops the app and removes the start-at-logon task.
Stop-ScheduledTask -TaskName 'CoolerScreen' -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName 'CoolerScreen' -Confirm:$false -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'run\.py' -and $_.CommandLine -match 'cooler' -and $_.Name -match 'python' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Write-Host "Removed."
