# Требуется отдельная сборка с -Psf7bProjectTest=true. Обычное приложение не затрагивается.
param([string]$Adb = "adb")
$ErrorActionPreference = "Stop"
$package = "lab.sf7b.projectcheck"
$runner = "$package.test/androidx.test.runner.AndroidJUnitRunner"
$test = "lab.sf7b.ProjectRestartTest"
function Read-ProjectCheckPid {
    (& $Adb shell pidof $package | Out-String).Trim()
}
function Invoke-ProjectCheck([string]$Phase) {
    $log = & $Adb shell am instrument -w -e class $test -e phase $Phase $runner | Out-String
    Write-Host $log
    if ($log -notmatch 'OK \(1 test\)') { throw "Проверка $Phase не прошла" }
}
$installed = & $Adb shell pm list instrumentation | Out-String
if (!$installed.Contains("instrumentation:$runner (target=$package)")) { throw "Нужна сборка projectcheck" }
$before = Read-ProjectCheckPid
& $Adb shell am instrument -e class $test -e phase save $runner
if ($LASTEXITCODE -ne 0) { throw "Не удалось запустить первую фазу" }
$timeout = [DateTime]::UtcNow.AddMinutes(3)
do {
    Start-Sleep -Milliseconds 750
    $current = Read-ProjectCheckPid
    if (!$current -or $current -eq $before) { continue }
    $ready = (& $Adb shell "run-as $package cat files/restart-check/ready 2>/dev/null" | Out-String).Trim()
    if ($current -match '^\d+$' -and $ready -eq $current) {
        Write-Host "Запись подтверждена в PID $current"
        & $Adb shell am force-stop $package
        if ($LASTEXITCODE -ne 0 -or (Read-ProjectCheckPid)) { throw "Процесс не остановлен" }
        Invoke-ProjectCheck "restore"
        return
    }
} while ([DateTime]::UtcNow -lt $timeout)
throw "Нет подтверждения сохранения. Проверьте журнал Instrumentation."
