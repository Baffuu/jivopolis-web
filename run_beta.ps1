param(
    [int]$Port = 8010,
    [switch]$SkipBuild,
    [switch]$ResetTestDb
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Создан .env - укажите BOT_TOKEN, ADMIN_IDS и BETA_USER_IDS, затем запустите скрипт снова." -ForegroundColor Yellow
    exit 1
}

$botToken = ""
$betaRaw = ""
Get-Content ".env" | ForEach-Object {
    if ($_ -match '^\s*([^#=]+?)\s*=\s*(.*)\s*$') {
        $k = $Matches[1].Trim()
        $v = $Matches[2].Trim()
        if ($k -eq "BOT_TOKEN") { $botToken = $v }
        elseif ($k -eq "BETA_USER_IDS") { $betaRaw = $v }
    }
}

if ([string]::IsNullOrWhiteSpace($botToken)) {
    Write-Host "Ошибка: в .env не заполнен BOT_TOKEN (получите токен у @BotFather)." -ForegroundColor Red
    exit 1
}

# Search PATH and standard winget / Program Files install paths for optional cloudflared fallback
$cfExe = (Get-Command cloudflared -ErrorAction SilentlyContinue).Source
if (-not $cfExe) {
    foreach ($candidate in @(
        "$env:ProgramFiles\cloudflared\cloudflared.exe",
        "${env:ProgramFiles(x86)}\cloudflared\cloudflared.exe",
        "$env:LOCALAPPDATA\Microsoft\WinGet\Links\cloudflared.exe"
    )) {
        if ($candidate -and (Test-Path $candidate)) {
            $cfExe = $candidate
            break
        }
    }
}

if ($ResetTestDb) {
    foreach ($dbFile in @("jivopolis.db", "jivopolis.db-wal", "jivopolis.db-shm", "jivopolis.db-journal")) {
        if (Test-Path $dbFile) {
            Remove-Item $dbFile -Force
        }
    }
    Write-Host "Тестовая база jivopolis.db очищена для чистого бета-старта." -ForegroundColor Yellow
}

if (-not $SkipBuild) {
    Write-Host "Собираем production-версию Mini App (frontend/dist)..." -ForegroundColor Cyan
    $env:PATH = "C:\Program Files\nodejs;" + $env:PATH
    Push-Location frontend
    try {
        npm run build
        if ($LASTEXITCODE -ne 0) { throw "Ошибка сборки фронтенда" }
    } finally {
        Pop-Location
    }
}

$logFile = Join-Path $env:TEMP "jivopolis_cloudflared.log"
$sshLogFile = Join-Path $env:TEMP "jivopolis_localhostrun.log"
$cfProc = $null
$tunnelUrl = $null

try {
    $sshExe = Get-Command ssh -ErrorAction SilentlyContinue
    if ($sshExe) {
        $sshErrFile = Join-Path $env:TEMP "jivopolis_tunnel_err.log"
        if (Test-Path $sshLogFile) { Remove-Item $sshLogFile -Force }
        if (Test-Path $sshErrFile) { Remove-Item $sshErrFile -Force }
        Write-Host "Поднимаем быстрый HTTPS-туннель Pinggy на http://127.0.0.1:$Port ..." -ForegroundColor Cyan
        $cfProc = Start-Process -FilePath $sshExe.Source `
            -ArgumentList "-n", "-p", "443", "-T", "-o", "ExitOnForwardFailure=yes", "-o", "StrictHostKeyChecking=no", "-o", "ServerAliveInterval=30", "-R", "0:127.0.0.1:$Port", "a.pinggy.io" `
            -RedirectStandardOutput $sshLogFile `
            -RedirectStandardError $sshErrFile `
            -WindowStyle Hidden -PassThru

        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Milliseconds 500
            foreach ($lf in @($sshLogFile, $sshErrFile)) {
                if (Test-Path $lf) {
                    $txt = Get-Content $lf -Raw -ErrorAction SilentlyContinue
                    if ($txt -match 'https://[a-zA-Z0-9.-]+\.(?:pinggy-free\.link|pinggy\.link|pinggy\.net)') {
                        $tunnelUrl = $Matches[0]
                        break
                    }
                }
            }
            if ($tunnelUrl -or $cfProc.HasExited) { break }
        }
        if (-not $tunnelUrl -and $cfProc -and -not $cfProc.HasExited) {
            Stop-Process -Id $cfProc.Id -Force -ErrorAction SilentlyContinue
        }

        if (-not $tunnelUrl) {
            if (Test-Path $sshLogFile) { Remove-Item $sshLogFile -Force }
            if (Test-Path $sshErrFile) { Remove-Item $sshErrFile -Force }
            Write-Host "Пробуем запасной туннель localhost.run на http://127.0.0.1:$Port ..." -ForegroundColor Yellow
            $cfProc = Start-Process -FilePath $sshExe.Source `
                -ArgumentList "-n", "-T", "-o", "ExitOnForwardFailure=yes", "-o", "StrictHostKeyChecking=no", "-o", "ServerAliveInterval=30", "-R", "80:127.0.0.1:$Port", "nokey@localhost.run" `
                -RedirectStandardOutput $sshLogFile `
                -RedirectStandardError $sshErrFile `
                -WindowStyle Hidden -PassThru

            for ($i = 0; $i -lt 30; $i++) {
                Start-Sleep -Milliseconds 500
                foreach ($lf in @($sshLogFile, $sshErrFile)) {
                    if (Test-Path $lf) {
                        $txt = Get-Content $lf -Raw -ErrorAction SilentlyContinue
                        if ($txt -match 'https://[a-zA-Z0-9.-]+\.lhr\.life') {
                            $tunnelUrl = $Matches[0]
                            break
                        }
                    }
                }
                if ($tunnelUrl -or $cfProc.HasExited) { break }
            }
            if (-not $tunnelUrl -and $cfProc -and -not $cfProc.HasExited) {
                Stop-Process -Id $cfProc.Id -Force -ErrorAction SilentlyContinue
            }
        }
    }

    if (-not $tunnelUrl -and $cfExe) {
        if (Test-Path $logFile) { Remove-Item $logFile -Force }
        Write-Host "Пробуем запасной HTTPS-туннель Cloudflare на http://127.0.0.1:$Port ..." -ForegroundColor Yellow
        $cfProc = Start-Process -FilePath $cfExe `
            -ArgumentList "tunnel", "--no-autoupdate", "--url", "http://127.0.0.1:$Port" `
            -RedirectStandardError $logFile `
            -NoNewWindow -PassThru

        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Milliseconds 500
            if (Test-Path $logFile) {
                $txt = Get-Content $logFile -Raw -ErrorAction SilentlyContinue
                if ($txt -match 'https://[a-zA-Z0-9-]+\.trycloudflare\.com') {
                    $tunnelUrl = $Matches[0]
                    break
                }
            }
            if ($cfProc.HasExited) { break }
        }
    }

    if (-not $tunnelUrl) {
        $errLog = if (Test-Path $sshLogFile) { Get-Content $sshLogFile -Raw -ErrorAction SilentlyContinue } else { "" }
        throw "Не удалось поднять HTTPS-туннель. $errLog"
    }

    $env:ENV = "prod"
    $env:DEBUG = "false"
    $env:WEBAPP_URL = $tunnelUrl
    $env:PYTHONUNBUFFERED = "1"

    Write-Host ""
    Write-Host "==========================================================" -ForegroundColor Green
    Write-Host " Живополис Онлайн-Бета запущен!" -ForegroundColor Green
    Write-Host " Mini App HTTPS URL: $tunnelUrl" -ForegroundColor Cyan
    if ([string]::IsNullOrWhiteSpace($betaRaw)) {
        Write-Host " ВНИМАНИЕ: BETA_USER_IDS пуст - открыт для всех, кто знает бота!" -ForegroundColor Yellow
        Write-Host " Отправьте боту /id и впишите ваш Telegram ID в .env -> BETA_USER_IDS" -ForegroundColor Yellow
    } else {
        Write-Host " Закрытый режим (BETA_USER_IDS): $betaRaw" -ForegroundColor Green
    }
    Write-Host " Откройте вашего бота в Telegram и отправьте /start" -ForegroundColor White
    Write-Host " (для остановки закройте окно или нажмите Ctrl+C)" -ForegroundColor DarkGray
    Write-Host "==========================================================" -ForegroundColor Green
    Write-Host ""

    .\.venv\Scripts\python.exe -u -m uvicorn backend.app.main:app --host 127.0.0.1 --port $Port --http httptools --timeout-keep-alive 30 --no-access-log
} finally {
    if ($cfProc -and -not $cfProc.HasExited) {
        Stop-Process -Id $cfProc.Id -Force -ErrorAction SilentlyContinue
    }
}
