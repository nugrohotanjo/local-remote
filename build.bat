@echo off
setlocal

echo ==========================================
echo       REMOTE DESKTOP BUILD MENU
echo ==========================================
echo [1] Full Build (--onedir) - Hanya saat awal / ganti library
echo [2] Quick Patch Release   - Update kode ringan (~30 KB, rahasia/pyc)
echo ==========================================
set /p OPT="Pilih opsi (1/2): "

if "%OPT%"=="1" goto FULL_BUILD
if "%OPT%"=="2" goto QUICK_PATCH
goto END

:FULL_BUILD
echo.
echo [*] Membersihkan build cache lama...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

echo [*] Melakukan kompilasi penuh --onedir...
taskkill /f /im LAN_RemoteDesktop.exe 2>nul
py -m PyInstaller --noconfirm --clean --onedir --windowed --name "LAN_RemoteDesktop" --hidden-import="cv2" --hidden-import="mss" --hidden-import="pyautogui" --hidden-import="numpy" --hidden-import="pynput" main.py
echo.
echo [+] Selesai! Folder dist\LAN_RemoteDesktop siap dicopy ke laptop.
goto END

:QUICK_PATCH
echo.
set /p NEW_TAG="Masukkan Versi Baru (misal v1.0.7): "
echo [*] Membuat file patch bytecode rahasia...
py create_patch.py

if not exist "patch.zip" (
    echo [-] Gagal membuat patch.zip!
    pause
    exit /b 1
)

echo [*] Mengunggah patch.zip ke GitHub Release %NEW_TAG%...
py upload_release.py %NEW_TAG%

:END
pause