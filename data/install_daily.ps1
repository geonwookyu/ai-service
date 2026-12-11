# 담당: 프론트·데이터(karo-oo). Windows 일일 수집 등록, Codex 작성 보조.
[CmdletBinding()]
param([datetime]$At = [datetime]::Today.AddHours(12))

$ErrorActionPreference = 'Stop'
$project = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $project '.venv\Scripts\pythonw.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "프로젝트 .venv를 먼저 설치하세요: $project"
}
$checkPython = Join-Path $project '.venv\Scripts\python.exe'
& $checkPython -c "import requests, pandas, bs4, korean_lunar_calendar, filelock"
if ($LASTEXITCODE -ne 0) { throw 'data/requirements-update.txt의 패키지를 설치하세요.' }
$name = 'AIService-Cabbage-Daily'
$existing = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
if ($existing -and $existing.Actions[0].WorkingDirectory -ne $project) {
    throw "다른 작업 폴더에 연결된 예약이 있습니다: $($existing.Actions[0].WorkingDirectory)"
}
$action = New-ScheduledTaskAction -Execute $python -Argument '-X utf8 -m data.update_live' -WorkingDirectory $project
$trigger = New-ScheduledTaskTrigger -Daily -At $At
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 20)
$identity = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $identity -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
Get-ScheduledTaskInfo -TaskName $name | Select-Object TaskName,NextRunTime,LastTaskResult
