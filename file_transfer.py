import os
import sys
import socket
import struct
import json
import string
import ctypes

BUFFER_SIZE = 64 * 1024  # 64 KB per chunk

def send_msg(sock, data_dict):
    payload = json.dumps(data_dict).encode("utf-8")
    sock.sendall(struct.pack(">L", len(payload)) + payload)

def recv_msg(sock):
    payload_size = struct.calcsize(">L")
    raw_size = sock.recv(payload_size)
    if not raw_size or len(raw_size) < payload_size:
        return None
    msg_size = struct.unpack(">L", raw_size)[0]
    data = b""
    while len(data) < msg_size:
        packet = sock.recv(min(4096, msg_size - len(data)))
        if not packet:
            break
        data += packet
    return json.loads(data.decode("utf-8")) if data else None

# ==========================================
# SERVER / HOST HANDLER
# ==========================================
def get_available_drives():
    drives = []
    bitmask = ctypes.windll.kernel32.GetLogicalDrives()
    for letter in string.ascii_uppercase:
        if bitmask & 1:
            drives.append(f"{letter}:\\")
        bitmask >>= 1
    return drives

def handle_file_client(conn):
    try:
        while True:
            req = recv_msg(conn)
            if not req:
                break
            cmd = req.get("cmd")

            # 1. Ambil daftar Drive (C:\, D:\, dll)
            if cmd == "get_drives":
                drives = get_available_drives()
                send_msg(conn, {"status": "ok", "drives": drives})

            # 2. List isi direktori
            elif cmd == "list_dir":
                path = req.get("path", "C:\\")
                if not os.path.exists(path):
                    send_msg(conn, {"status": "error", "msg": "Folder tidak ditemukan"})
                    continue

                items = []
                try:
                    with os.scandir(path) as it:
                        for entry in it:
                            try:
                                is_dir = entry.is_dir()
                                size = 0 if is_dir else entry.stat().st_size
                                items.append({
                                    "name": entry.name,
                                    "is_dir": is_dir,
                                    "size": size
                                })
                            except Exception:
                                continue
                    # Sort: Folder di atas, lalu file alfabetis
                    items.sort(key=lambda x: (not x["is_dir"], x["name"].lower()))
                    send_msg(conn, {"status": "ok", "path": os.path.abspath(path), "items": items})
                except Exception as e:
                    send_msg(conn, {"status": "error", "msg": str(e)})

            # 3. Menerima File yang di-upload / drop dari Client
            elif cmd == "upload_file":
                dest_path = req.get("dest_path")
                file_size = req.get("file_size")

                try:
                    with open(dest_path, "wb") as f:
                        received = 0
                        while received < file_size:
                            chunk = conn.recv(min(BUFFER_SIZE, file_size - received))
                            if not chunk:
                                break
                            f.write(chunk)
                            received += len(chunk)
                    send_msg(conn, {"status": "ok", "msg": "File berhasil diunggah"})
                except Exception as e:
                    send_msg(conn, {"status": "error", "msg": str(e)})

            # 4. Download file dari Host ke Client
            elif cmd == "download_file":
                src_path = req.get("src_path")
                if not os.path.exists(src_path) or os.path.isdir(src_path):
                    send_msg(conn, {"status": "error", "msg": "File tidak valid"})
                    continue

                total_size = os.path.getsize(src_path)
                send_msg(conn, {"status": "ok", "file_size": total_size})

                with open(src_path, "rb") as f:
                    while True:
                        chunk = f.read(BUFFER_SIZE)
                        if not chunk:
                            break
                        conn.sendall(chunk)

    except Exception:
        pass
    finally:
        conn.close()

def run_file_server(port):
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        server_sock.bind(("0.0.0.0", port))
        server_sock.listen(5)
    except Exception:
        return

    while True:
        conn, _ = server_sock.accept()
        import threading
        threading.Thread(target=handle_file_client, args=(conn,), daemon=True).start()