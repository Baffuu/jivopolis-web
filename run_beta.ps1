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

# Search PATH and standard winget / Program Files install paths for cloudflared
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

if (-not $cfExe) {
    Write-Host "Не найден cloudflared. Установите одной командой:" -ForegroundColor Yellow
    Write-Host "  winget install Cloudflare.cloudflared" -ForegroundColor Cyan
    exit 1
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
if (Test-Path $logFile) { Remove-Item $logFile -Force }

Write-Host "Используем: $cfExe" -ForegroundColor DarkGray
Write-Host "Поднимаем бесплатный HTTPS-туннель Cloudflare на http://127.0.0.1:$Port ..." -ForegroundColor Cyan
$cfProc = Start-Process -FilePath $cfExe `
    -ArgumentList "tunnel", "--no-autoupdate", "--url", "http://127.0.0.1:$Port" `
    -RedirectStandardError $logFile `
    -NoNewWindow -PassThru

$tunnelUrl = $null
try {
    for ($i = 0; $i -lt 40; $i++) {
        Start-Sleep -Milliseconds 500
        if (Test-Path $logFile) {
            $txt = Get-Content $logFile -Raw -ErrorAction SilentlyContinue
            if ($txt -match 'https://[a-zA-Z0-9-]+\.trycloudflare\.com') {
                $tunnelUrl = $Matches[0]
                break
            }
        }
        if ($cfProc.HasExited) {
            $errLog = if (Test-Path $logFile) { Get-Content $logFile -Raw -ErrorAction SilentlyContinue } else { "" }
            throw "cloudflared завершился с кодом $($cfProc.ExitCode). $errLog"
        }
    }

    if (-not $tunnelUrl) {
        $errLog = if (Test-Path $logFile) { Get-Content $logFile -Raw -ErrorAction SilentlyContinue } else { "" }
        throw "Не удалось получить URL от cloudflared за 20 секунд. $errLog"
    }

    $env:ENV = "prod"
    $env:DEBUG = "false"
    $env:WEBAPP_URL = $tunnelUrl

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

    .\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port $Port
} finally {
    if ($cfProc -and -not $cfProc.HasExited) {
        Stop-Process -Id $cfProc.Id -Force -ErrorAction SilentlyContinue
    }
}
