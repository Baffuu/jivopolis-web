param(
    [string]$DbPath = ".\jivopolis.db",
    [string]$OutDir = ".\backups"
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $DbPath)) {
    throw "База данных не найдена: $DbPath"
}

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$dest = Join-Path $OutDir "jivopolis_$stamp.db"

$py = ".\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }

& $py -c "import sqlite3, sys; src=sqlite3.connect(sys.argv[1]); dst=sqlite3.connect(sys.argv[2]); src.backup(dst); dst.close(); src.close(); print('Backup saved:', sys.argv[2])" $DbPath $dest
