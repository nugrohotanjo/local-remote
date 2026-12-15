import os
import py_compile
import zipfile
import shutil

from proto import module

MODULES_TO_PATCH = [
    "config.py",
    "utils.py",
    "history.py",
    "server.py",
    "client.py",
    "updater.py",
    "gui.py",
    "file_transfer.py",
    "explorer_gui.py",
]

PATCH_ZIP = "patch.zip"
TEMP_BUILD_DIR = "temp_pyc_patch"

def build_byte_patch():
    if os.path.exists(TEMP_BUILD_DIR):
        shutil.rmtree(TEMP_BUILD_DIR)
    os.makedirs(TEMP_BUILD_DIR)

    if os.path.exists(PATCH_ZIP):
        os.remove(PATCH_ZIP)

    print("[*] Mengompilasi kode Python ke bytecode rahasia (.pyc)...")
    for module in MODULES_TO_PATCH:
        if os.path.exists(module):
            # Compile ke bytecode (.pyc)
            base_name = os.path.splitext(module)[0]
            pyc_target = os.path.join(TEMP_BUILD_DIR, f"{base_name}.pyc")
            py_compile.compile(module, cfile=pyc_target, optimize=2)
            print(f"    --> {module} -> {base_name}.pyc")

    print("[*] Mengemas patch ke patch.zip...")
    with zipfile.ZipFile(PATCH_ZIP, "w", zipfile.ZIP_DEFLATED) as zipf:
        for file in os.listdir(TEMP_BUILD_DIR):
            file_path = os.path.join(TEMP_BUILD_DIR, file)
            zipf.write(file_path, arcname=file)

    shutil.rmtree(TEMP_BUILD_DIR)
    patch_size = os.path.getsize(PATCH_ZIP) / 1024
    print(f"[+] Selesai! Ukuran patch: {patch_size:.2f} KB (Sangat hemat kuota)")

if __name__ == "__main__":
    build_byte_patch()