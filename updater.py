import os
import sys
import json
import threading
import subprocess
import urllib.request
from tkinter import messagebox
from config import CURRENT_VERSION, GITHUB_REPO

def check_for_updates():
    api_url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
    try:
        req = urllib.request.Request(api_url, headers={"User-Agent": "AutoUpdaterApp"})
        with urllib.request.urlopen(req, timeout=5) as response:
            if response.status != 200:
                messagebox.showerror("Error", "Gagal menghubungi server GitHub.")
                return
            data = json.loads(response.read().decode())

        latest_version = data.get("tag_name")
        if not latest_version:
            messagebox.showinfo("Update", "Belum ada rilis versi di GitHub.")
            return

        if latest_version == CURRENT_VERSION:
            messagebox.showinfo("Update", f"Aplikasi sudah versi terbaru ({CURRENT_VERSION}).")
            return

        patch_asset = None
        full_asset = None

        for asset in data.get("assets", []):
            name = asset.get("name", "")
            if name == "patch.zip":
                patch_asset = asset
            elif name.endswith(".zip") or name.endswith(".exe"):
                full_asset = asset

        if patch_asset:
            download_url = patch_asset.get("browser_download_url")
            size_kb = patch_asset.get("size", 0) / 1024
            pesan = f"Pembaruan Ringan (Patch) Ditemukan: {latest_version}\nUkuran: ~{size_kb:.1f} KB\n\nPasang update sekarang?"
            is_patch = True
        elif full_asset:
            download_url = full_asset.get("browser_download_url")
            size_mb = full_asset.get("size", 0) / (1024 * 1024)
            pesan = f"Pembaruan Penuh Ditemukan: {latest_version}\nUkuran: ~{size_mb:.1f} MB\n\nUnduh dan pasang sekarang?"
            is_patch = False
        else:
            messagebox.showwarning("Update", f"Versi {latest_version} ditemukan, tetapi file update tidak ada.")
            return

        if messagebox.askyesno("Update Tersedia", pesan):
            threading.Thread(
                target=apply_update,
                args=(download_url, latest_version, is_patch),
                daemon=True
            ).start()

    except Exception as e:
        messagebox.showerror("Error", f"Gagal mengecek update:\n{e}")

def apply_update(download_url, new_version, is_patch):
    try:
        if getattr(sys, 'frozen', False):
            app_dir = os.path.dirname(sys.executable)
            exe_path = sys.executable
        else:
            app_dir = os.path.dirname(os.path.abspath(__file__))
            exe_path = sys.executable

        updater_bat = os.path.join(app_dir, "run_updater.bat")
        internal_dir = os.path.join(app_dir, "_internal")
        # Prioritaskan ekstrak ke dalam folder _internal agar folder utama bersih
        target_dir = internal_dir if os.path.exists(internal_dir) else app_dir

        if is_patch:
            patch_file = os.path.join(app_dir, "patch_temp.zip")
            urllib.request.urlretrieve(download_url, patch_file)

            bat_script = f"""@echo off
timeout /t 2 /nobreak > nul
taskkill /f /im LAN_RemoteDesktop.exe 2>nul
powershell -Command "Expand-Archive -Path '{patch_file}' -DestinationPath '{target_dir}' -Force"
del /f /q "{patch_file}"
start "" "{exe_path}"
del "%~f0"
"""
        else:
            temp_installer = os.path.join(app_dir, "full_update_temp.zip")
            urllib.request.urlretrieve(download_url, temp_installer)

            bat_script = f"""@echo off
timeout /t 2 /nobreak > nul
taskkill /f /im LAN_RemoteDesktop.exe 2>nul
powershell -Command "Expand-Archive -Path '{temp_installer}' -DestinationPath '{app_dir}' -Force"
del /f /q "{temp_installer}"
start "" "{exe_path}"
del "%~f0"
"""

        with open(updater_bat, "w") as f:
            f.write(bat_script)

        subprocess.Popen(updater_bat, shell=True, creationflags=subprocess.CREATE_NO_WINDOW)
        sys.exit(0)

    except Exception as e:
        messagebox.showerror("Update Gagal", f"Gagal menerapkan update:\n{e}")