# Registers a per-user Windows scheduled task that starts the cooler screen app at logon.
# No admin rights needed. Run from anywhere:  powershell -ExecutionPolicy Bypass -File scripts\install-startup.ps1
$proj = Split-Path -Parent $PSScriptRoot
$exe  = Join-Path $proj '.venv\Scripts\pythonw.exe'
if (-not (Test-Path $exe)) { Write-Error "Create the virtual environment first (see README: Install)."; exit 1 }
$action   = New-ScheduledTaskAction -Execute $exe -Argument 'run.py' -WorkingDirectory $proj
$trigger  = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$trigger.Delay = 'PT20S'      # let USB settle after logon
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
            -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'CoolerScreen' -Action $action -Trigger $trigger -Settings $settings `
    -Description 'Cooler LCD screen app' -Force | Out-Null
Start-ScheduledTask -TaskName 'CoolerScreen'
Write-Host "Installed: CoolerScreen starts at logon (and is running now)."
