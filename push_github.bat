@echo off
setlocal EnableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"

echo ==========================================
echo   DAY NHANH DU AN LEN GITHUB
echo ==========================================
git status -sb
echo.

set "HAS_CHANGES="
for /f "delims=" %%i in ('git status --porcelain') do set "HAS_CHANGES=1"

if defined HAS_CHANGES (
    set /p "MSG=Nhap ghi chu commit (de trong = Update): "
    if "!MSG!"=="" (
        for /f "delims=" %%t in ('powershell -NoProfile -Command "Get-Date -Format 'yyyy-MM-dd HH:mm'" 2^>nul') do set "NOW=%%t"
        if defined NOW (
            set "MSG=Update !NOW!"
        ) else (
            set "MSG=Update project"
        )
    )
    echo.
    echo [1/2] Dang stage va commit: "!MSG!"
    git add -A
    if errorlevel 1 (
        echo LOI: Khong the git add.
        pause
        exit /b 1
    )
    git commit -m "!MSG!"
    if errorlevel 1 (
        echo LOI: git commit that bai.
        pause
        exit /b 1
    )
) else (
    echo Khong co thay doi moi can commit. Se kiem tra push cac commit chua day...
)

echo.
echo [2/2] Dang push len GitHub...
git push origin HEAD
if errorlevel 1 (
    echo.
    echo LOI: Push that bai! Neu remote co commit moi, hay chay:
    echo   git pull --rebase origin main
    echo roi chay lai file nay.
    pause
    exit /b 1
)

echo.
echo THANH CONG! Da day code len GitHub.
pause
