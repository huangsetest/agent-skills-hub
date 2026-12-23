# 一键把本仓库 skills\* 安装到 WorkBuddy 用户全局技能目录
$ErrorActionPreference = "Stop"
$RepoDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Dest = if ($env:WORKBUDDY_SKILLS_DIR) { $env:WORKBUDDY_SKILLS_DIR } else { Join-Path $env:USERPROFILE ".workbuddy\skills" }
New-Item -ItemType Directory -Force -Path $Dest | Out-Null

$count = 0
Get-ChildItem -Path (Join-Path $RepoDir "skills") -Directory | ForEach-Object {
    if (-not (Test-Path (Join-Path $_.FullName "SKILL.md"))) { return }
    $Target = Join-Path $Dest $_.Name
    if (Test-Path $Target) { Remove-Item -Recurse -Force $Target }
    Copy-Item -Recurse -Force $_.FullName $Target
    Write-Host "installed: $Target"
    $count++
}
Write-Host "done: $count skill(s)"
