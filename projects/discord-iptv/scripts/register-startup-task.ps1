param(
  [string]$TaskName = "DiscordIPTVBot",
  [string]$NodeExe = "node",
  [string]$ProjectDir = (Resolve-Path "$PSScriptRoot\..").Path
)

$action = New-ScheduledTaskAction `
  -Execute $NodeExe `
  -Argument "index.js" `
  -WorkingDirectory $ProjectDir

$trigger = New-ScheduledTaskTrigger -AtLogOn
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -StartWhenAvailable

Register-ScheduledTask `
  -TaskName $TaskName `
  -Action $action `
  -Trigger $trigger `
  -Settings $settings `
  -Description "Arranca el bot de Discord IPTV al iniciar sesión." `
  -Force
