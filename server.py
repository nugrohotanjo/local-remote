import socket
import struct
import pickle
import cv2
import mss
import numpy as np
import ctypes
import time
from config import INPUT_PORT, VIDEO_PORT, JPEG_QUALITY
from utils import get_host_cursor_pos, set_host_cursor_pos

# Win32 Mouse & Keyboard Constants
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP   = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP  = 0x0010
MOUSEEVENTF_WHEEL    = 0x0800
WHEEL_DELTA = 120

KEYEVENTF_KEYUP = 0x0002

# Virtual Key Codes
VK_LWIN     = 0x5B
VK_RWIN     = 0x5C
VK_CONTROL  = 0x11
VK_SHIFT    = 0x10
VK_MENU     = 0x12  # Alt
VK_RETURN   = 0x0D
VK_BACK     = 0x08
VK_TAB      = 0x09
VK_SPACE    = 0x20
VK_DELETE   = 0x2E
VK_UP       = 0x26
VK_DOWN     = 0x28
VK_LEFT     = 0x25
VK_RIGHT    = 0x27

def press_vk(vk):
    """Menekan dan melepas Virtual Key secara native via Win32 API."""
    ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.01)
    ctypes.windll.user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)

def release_all_modifiers():
    """Memaksa Windows melepas semua tombol modifier (Win, Ctrl, Alt, Shift)."""
    for vk in [VK_LWIN, VK_RWIN, VK_CONTROL, VK_SHIFT, VK_MENU]:
        ctypes.windll.user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)

def execute_copy():
    """Eksekusi Copy native (Ctrl + C)."""
    release_all_modifiers()
    ctypes.windll.user32.keybd_event(VK_CONTROL, 0, 0, 0)
    time.sleep(0.02)
    ctypes.windll.user32.keybd_event(ord('C'), 0, 0, 0)
    time.sleep(0.02)
    ctypes.windll.user32.keybd_event(ord('C'), 0, KEYEVENTF_KEYUP, 0)
    ctypes.windll.user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
    release_all_modifiers()

def execute_paste():
    """Eksekusi Paste native (Ctrl + V)."""
    release_all_modifiers()
    ctypes.windll.user32.keybd_event(VK_CONTROL, 0, 0, 0)
    time.sleep(0.02)
    ctypes.windll.user32.keybd_event(ord('V'), 0, 0, 0)
    time.sleep(0.02)
    ctypes.windll.user32.keybd_event(ord('V'), 0, KEYEVENTF_KEYUP, 0)
    ctypes.windll.user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
    release_all_modifiers()

def execute_win_r():
    """Eksekusi Run Dialog (Win + R)."""
    release_all_modifiers()
    ctypes.windll.user32.keybd_event(VK_LWIN, 0, 0, 0)
    time.sleep(0.02)
    ctypes.windll.user32.keybd_event(ord('R'), 0, 0, 0)
    time.sleep(0.02)
    ctypes.windll.user32.keybd_event(ord('R'), 0, KEYEVENTF_KEYUP, 0)
    ctypes.windll.user32.keybd_event(VK_LWIN, 0, KEYEVENTF_KEYUP, 0)
    release_all_modifiers()

def send_unicode_char(char):
    """Mengetik karakter Unicode langsung tanpa bergantung pada tombol fisik."""
    release_all_modifiers()
    
    # SendInput Unicode Event (KEYEVENTF_UNICODE = 0x0004)
    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", ctypes.c_ushort),
                    ("wScan", ctypes.c_ushort),
                    ("dwFlags", ctypes.c_ulong),
                    ("time", ctypes.c_ulong),
                    ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]

    class INPUT_I(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", ctypes.c_ulong), ("ii", INPUT_I)]

    for c in char:
        val = ord(c)
        inp_down = INPUT(type=1)
        inp_down.ii.ki = KEYBDINPUT(wVk=0, wScan=val, dwFlags=0x0004, time=0, dwExtraInfo=None)
        
        inp_up = INPUT(type=1)
        inp_up.ii.ki = KEYBDINPUT(wVk=0, wScan=val, dwFlags=0x0004 | KEYEVENTF_KEYUP, time=0, dwExtraInfo=None)
        
        ctypes.windll.user32.SendInput(1, ctypes.byref(inp_down), ctypes.sizeof(INPUT))
        ctypes.windll.user32.SendInput(1, ctypes.byref(inp_up), ctypes.sizeof(INPUT))

def run_input_server():
    # Lepas modifier saat server pertama kali start
    release_all_modifiers()

    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    try:
        server_sock.bind(("0.0.0.0", INPUT_PORT))
        server_sock.listen(5)
    except Exception:
        return

    with mss.mss() as sct:
        monitor = sct.monitors[1]
        screen_w = monitor["width"]
        screen_h = monitor["height"]
        screen_left = monitor["left"]
        screen_top = monitor["top"]

    payload_size = struct.calcsize(">L")

    while True:
        conn, _ = server_sock.accept()
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        data = b""
        try:
            while True:
                while len(data) < payload_size:
                    packet = conn.recv(4096)
                    if not packet:
                        break
                    data += packet
                if len(data) < payload_size:
                    break

                packed_msg_size = data[:payload_size]
                data = data[payload_size:]
                msg_size = struct.unpack(">L", packed_msg_size)[0]

                while len(data) < msg_size:
                    packet = conn.recv(4096)
                    if not packet:
                        break
                    data += packet
                if len(data) < msg_size:
                    break

                msg_data = data[:msg_size]
                data = data[msg_size:]

                cmd = pickle.loads(msg_data)
                action = cmd.get("type")

                # 1. Mouse Move
                if action == "move":
                    target_x = screen_left + int(round(cmd["norm_x"] * screen_w))
                    target_y = screen_top + int(round(cmd["norm_y"] * screen_h))
                    set_host_cursor_pos(target_x, target_y)

                # 2. Mouse Down (Drag / Seleksi)
                elif action == "mouse_down":
                    target_x = screen_left + int(round(cmd["norm_x"] * screen_w))
                    target_y = screen_top + int(round(cmd["norm_y"] * screen_h))
                    set_host_cursor_pos(target_x, target_y)
                    btn = cmd.get("btn", "left")
                    flag = MOUSEEVENTF_LEFTDOWN if btn == "left" else MOUSEEVENTF_RIGHTDOWN
                    ctypes.windll.user32.mouse_event(flag, 0, 0, 0, 0)

                # 3. Mouse Up
                elif action == "mouse_up":
                    target_x = screen_left + int(round(cmd["norm_x"] * screen_w))
                    target_y = screen_top + int(round(cmd["norm_y"] * screen_h))
                    set_host_cursor_pos(target_x, target_y)
                    btn = cmd.get("btn", "left")
                    flag = MOUSEEVENTF_LEFTUP if btn == "left" else MOUSEEVENTF_RIGHTUP
                    ctypes.windll.user32.mouse_event(flag, 0, 0, 0, 0)

                # 4. Scroll Mouse
                elif action == "scroll":
                    direction = cmd.get("direction", 1)
                    scroll_amount = ctypes.c_ulong(WHEEL_DELTA if direction > 0 else -WHEEL_DELTA).value
                    ctypes.windll.user32.mouse_event(MOUSEEVENTF_WHEEL, 0, 0, scroll_amount, 0)

                # 5. Tombol Shortcut Khusus
                elif action == "action":
                    act = cmd.get("name")
                    if act == "copy":
                        execute_copy()
                    elif act == "paste":
                        execute_paste()
                    elif act == "win_r":
                        execute_win_r()
                    elif act == "enter":
                        press_vk(VK_RETURN)
                    elif act == "backspace":
                        press_vk(VK_BACK)
                    elif act == "tab":
                        press_vk(VK_TAB)
                    elif act == "space":
                        press_vk(VK_SPACE)
                    elif act == "delete":
                        press_vk(VK_DELETE)
                    elif act == "up":
                        press_vk(VK_UP)
                    elif act == "down":
                        press_vk(VK_DOWN)
                    elif act == "left":
                        press_vk(VK_LEFT)
                    elif act == "right":
                        press_vk(VK_RIGHT)

                # 6. Mengetik Karakter Teks Normal (Unicode)
                elif action == "text":
                    char = cmd.get("char")
                    if char:
                        send_unicode_char(char)

        except Exception:
            pass
        finally:
            release_all_modifiers()
            conn.close()

def run_video_server():
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    try:
        server_sock.bind(("0.0.0.0", VIDEO_PORT))
        server_sock.listen(5)
    except Exception:
        return

    with mss.mss() as sct:
        monitor = sct.monitors[1]
        encode_param = [int(cv2.IMWRITE_JPEG_QUALITY), JPEG_QUALITY]

        while True:
            conn, _ = server_sock.accept()
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            try:
                while True:
                    raw_frame = np.array(sct.grab(monitor))
                    frame = cv2.cvtColor(raw_frame, cv2.COLOR_BGRA2BGR)

                    cur_x, cur_y = get_host_cursor_pos()
                    rel_x = cur_x - monitor["left"]
                    rel_y = cur_y - monitor["top"]
                    if 0 <= rel_x < monitor["width"] and 0 <= rel_y < monitor["height"]:
                        cv2.circle(frame, (rel_x, rel_y), 5, (0, 0, 255), -1)
                        cv2.circle(frame, (rel_x, rel_y), 7, (255, 255, 255), 1)

                    _, encoded_frame = cv2.imencode(".jpg", frame, encode_param)
                    data = pickle.dumps(encoded_frame)
                    size = len(data)
                    conn.sendall(struct.pack(">L", size) + data)
            except Exception:
                pass
            finally:
                conn.close()