import threading
import pyautogui
from utils import enable_dpi_awareness
from server import run_input_server, run_video_server
from file_transfer import run_file_server
from config import FILE_PORT
from gui import launch_gui

if __name__ == "__main__":
    pyautogui.FAILSAFE = False
    pyautogui.PAUSE = 0
    enable_dpi_awareness()

    # Listener Video, Input, & File Transfer
    threading.Thread(target=run_input_server, daemon=True).start()
    threading.Thread(target=run_video_server, daemon=True).start()
    threading.Thread(target=run_file_server, args=(FILE_PORT,), daemon=True).start()

    # Jalankan antarmuka GUI
    launch_gui()