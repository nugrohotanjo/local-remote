import os
import time
import socket
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from config import FILE_PORT
from file_transfer import send_msg, recv_msg, BUFFER_SIZE

class RemoteExplorerApp:
    def __init__(self, master, target_ip):
        self.top = tk.Toplevel(master)
        self.top.title(f"Remote File Explorer - {target_ip}")
        self.top.geometry("760x560")
        self.target_ip = target_ip
        self.current_path = ""
        self.sock = None
        self.is_busy = False

        self.setup_ui()

        threading.Thread(target=self.init_connection, daemon=True).start()

    def setup_ui(self):
        # Bar Atas: Navigasi Drive & Path
        top_bar = tk.Frame(self.top, padx=10, pady=8)
        top_bar.pack(fill=tk.X)

        tk.Label(top_bar, text="Drive:").pack(side=tk.LEFT, padx=(0, 4))
        self.drive_cb = ttk.Combobox(top_bar, width=6, state="readonly")
        self.drive_cb.pack(side=tk.LEFT, padx=(0, 8))
        self.drive_cb.bind("<<ComboboxSelected>>", self.on_drive_changed)

        btn_up = tk.Button(top_bar, text="⬆ Up", command=self.go_up, width=6)
        btn_up.pack(side=tk.LEFT, padx=(0, 8))

        self.path_entry = tk.Entry(top_bar, font=("Segoe UI", 9))
        self.path_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 6))
        self.path_entry.bind("<Return>", lambda e: self.navigate_to(self.path_entry.get().strip()))

        btn_go = tk.Button(top_bar, text="Buka", command=lambda: self.navigate_to(self.path_entry.get().strip()))
        btn_go.pack(side=tk.LEFT)

        # Tabel Explorer (selectmode="extended" mendukung multi-pilih file)
        frame_list = tk.Frame(self.top, padx=10, pady=5)
        frame_list.pack(fill=tk.BOTH, expand=True)

        cols = ("type", "name", "size")
        self.tree = ttk.Treeview(frame_list, columns=cols, show="headings", selectmode="extended")
        self.tree.heading("type", text="Tipe")
        self.tree.heading("name", text="Nama")
        self.tree.heading("size", text="Ukuran")

        self.tree.column("type", width=80, anchor=tk.CENTER)
        self.tree.column("name", width=480)
        self.tree.column("size", width=120, anchor=tk.E)

        scrollbar = ttk.Scrollbar(frame_list, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscroll=scrollbar.set)

        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.tree.bind("<Double-1>", self.on_double_click)

        # Panel Progress Transfer + Speed Indicator
        progress_frame = tk.Frame(self.top, padx=10, pady=6, bg="#e5e7eb")
        progress_frame.pack(fill=tk.X)

        info_row = tk.Frame(progress_frame, bg="#e5e7eb")
        info_row.pack(fill=tk.X)

        self.progress_detail_lbl = tk.Label(
            info_row,
            text="Tidak ada transfer aktif",
            bg="#e5e7eb",
            fg="#374151",
            font=("Segoe UI", 8, "bold"),
            anchor="w"
        )
        self.progress_detail_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.speed_lbl = tk.Label(
            info_row,
            text="0.0 MB/s",
            bg="#e5e7eb",
            fg="#1d4ed8",
            font=("Segoe UI", 8, "bold"),
            anchor="e"
        )
        self.speed_lbl.pack(side=tk.RIGHT)

        self.progress_bar = ttk.Progressbar(progress_frame, orient=tk.HORIZONTAL, mode="determinate", maximum=100)
        self.progress_bar.pack(fill=tk.X, pady=(4, 0))

        # Bar Bawah: Aksi Transfer File & Status
        bottom_bar = tk.Frame(self.top, padx=10, pady=8, bg="#f3f4f6")
        bottom_bar.pack(fill=tk.X)

        self.btn_upload = tk.Button(
            bottom_bar,
            text="📤 Upload File (Bisa Banyak)",
            command=self.upload_file_dialog,
            bg="#2563eb",
            fg="white",
            font=("Segoe UI", 9, "bold"),
            padx=10
        )
        self.btn_upload.pack(side=tk.LEFT, padx=5)

        self.btn_download = tk.Button(
            bottom_bar,
            text="📥 Download File Pilihan",
            command=self.download_selected_files,
            bg="#059669",
            fg="white",
            font=("Segoe UI", 9, "bold"),
            padx=10
        )
        self.btn_download.pack(side=tk.LEFT, padx=5)

        btn_refresh = tk.Button(
            bottom_bar,
            text="🔄 Refresh / Reconnect",
            command=self.reconnect_and_refresh,
            bg="#e5e7eb",
            padx=8
        )
        btn_refresh.pack(side=tk.RIGHT, padx=5)

        self.status_lbl = tk.Label(bottom_bar, text="Menghubungkan...", bg="#f3f4f6", fg="#2563eb", font=("Segoe UI", 9))
        self.status_lbl.pack(side=tk.LEFT, padx=10)

        self.top.protocol("WM_DELETE_WINDOW", self.on_close)

    def set_status(self, text, color="#4b5563"):
        if self.top.winfo_exists():
            self.top.after(0, lambda: self.status_lbl.config(text=text, fg=color))

    def update_progress_ui(self, detail_text, percent_val, speed_text="0.0 MB/s"):
        if self.top.winfo_exists():
            def _apply():
                self.progress_detail_lbl.config(text=detail_text)
                self.progress_bar["value"] = percent_val
                self.speed_lbl.config(text=speed_text)
            self.top.after(0, _apply)

    def set_buttons_state(self, state):
        if self.top.winfo_exists():
            def _apply():
                self.btn_upload.config(state=state)
                self.btn_download.config(state=state)
            self.top.after(0, _apply)

    def close_socket(self):
        if self.sock:
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
                self.sock.close()
            except Exception:
                pass
            self.sock = None

    def on_close(self):
        self.close_socket()
        self.top.destroy()

    def connect_socket(self):
        self.close_socket()
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            s.settimeout(3.0)
            s.connect((self.target_ip, FILE_PORT))
            self.sock = s
            return True
        except Exception:
            self.close_socket()
            return False

    def ensure_connected(self):
        if self.sock is not None:
            return True
        return self.connect_socket()

    def init_connection(self):
        if self.connect_socket():
            self.set_status("Terhubung. Mengambil drive...", "#16a34a")
            self.load_drives(initial=True)
        else:
            self.set_status("Laptop target offline / aplikasi tertutup", "#dc2626")

    def load_drives(self, initial=False):
        if not self.ensure_connected():
            self.set_status("Target offline. Klik 'Refresh / Reconnect' saat laptop aktif.", "#dc2626")
            return

        try:
            send_msg(self.sock, {"cmd": "get_drives"})
            resp = recv_msg(self.sock)
            if resp and resp.get("status") == "ok":
                drives = resp.get("drives", ["C:\\"])
                self.top.after(0, lambda: self._apply_drives(drives, initial))
            else:
                self.close_socket()
                self.set_status("Koneksi terputus.", "#dc2626")
        except Exception:
            self.close_socket()
            self.set_status("Koneksi terputus. Klik Refresh untuk coba lagi.", "#dc2626")

    def _apply_drives(self, drives, initial):
        self.drive_cb["values"] = drives
        if drives:
            current_sel = self.drive_cb.get()
            if not current_sel or current_sel not in drives:
                self.drive_cb.set(drives[0])

            target = self.current_path if (self.current_path and not initial) else self.drive_cb.get()
            self.navigate_to(target)

    def on_drive_changed(self, event):
        sel_drive = self.drive_cb.get()
        if sel_drive:
            self.navigate_to(sel_drive)

    def navigate_to(self, target_path):
        if self.is_busy:
            return
        threading.Thread(target=self._fetch_dir_worker, args=(target_path,), daemon=True).start()

    def _fetch_dir_worker(self, target_path):
        self.is_busy = True
        self.set_status("Memuat folder...", "#2563eb")

        if not self.ensure_connected():
            self.set_status("Gagal terhubung. Pastikan laptop target aktif lalu klik Refresh.", "#dc2626")
            self.is_busy = False
            return

        try:
            send_msg(self.sock, {"cmd": "list_dir", "path": target_path})
            resp = recv_msg(self.sock)

            if resp and resp.get("status") == "ok":
                self.current_path = resp["path"]
                items = resp.get("items", [])
                self.top.after(0, lambda: self._update_table_ui(self.current_path, items))
            else:
                err_msg = resp.get("msg", "Gagal membaca folder") if resp else "Koneksi terputus"
                self.top.after(0, lambda: messagebox.showwarning("Peringatan", err_msg))
                self.set_status("Gagal memuat folder", "#dc2626")
        except Exception:
            self.close_socket()
            self.set_status("Koneksi terputus saat membaca folder. Klik Refresh.", "#dc2626")
        finally:
            self.is_busy = False

    def _update_table_ui(self, path, items):
        self.path_entry.delete(0, tk.END)
        self.path_entry.insert(0, path)

        for item in self.tree.get_children():
            self.tree.delete(item)

        for el in items:
            icon = "📁 Folder" if el["is_dir"] else "📄 File"
            size_txt = "" if el["is_dir"] else self.format_size(el["size"])
            self.tree.insert("", tk.END, values=(icon, el["name"], size_txt))

        self.set_status(f"● Terhubung | Total: {len(items)} item", "#16a34a")

    def format_size(self, size_bytes):
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size_bytes < 1024.0:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.1f} TB"

    def format_speed(self, bytes_per_sec):
        if bytes_per_sec <= 0:
            return "0.0 B/s"
        return f"{self.format_size(bytes_per_sec)}/s"

    def on_double_click(self, event):
        selected = self.tree.selection()
        if not selected:
            return
        item_vals = self.tree.item(selected[0], "values")
        item_type = item_vals[0]
        item_name = item_vals[1]

        if "Folder" in item_type:
            new_path = os.path.join(self.current_path, item_name)
            self.navigate_to(new_path)

    def go_up(self):
        parent_dir = os.path.dirname(self.current_path)
        if parent_dir and parent_dir != self.current_path:
            self.navigate_to(parent_dir)

    def reconnect_and_refresh(self):
        if self.is_busy:
            return
        self.close_socket()
        target = self.current_path if self.current_path else (self.drive_cb.get() or "C:\\")
        self.navigate_to(target)

    # ==========================================
    # MULTI-UPLOAD DENGAN PROGRESS & SPEED
    # ==========================================
    def upload_file_dialog(self):
        if self.is_busy:
            return
        if not self.ensure_connected():
            messagebox.showwarning("Offline", "Koneksi ke target terputus. Nyalakan aplikasi di laptop lalu klik Refresh.")
            return

        local_files = filedialog.askopenfilenames(title="Pilih File untuk Diunggah ke Target (Bisa Pilih Banyak)")
        if not local_files:
            return

        threading.Thread(
            target=self._worker_upload_batch,
            args=(list(local_files),),
            daemon=True
        ).start()

    def _worker_upload_batch(self, local_files):
        self.is_busy = True
        self.set_buttons_state(tk.DISABLED)
        total_files = len(local_files)
        completed_files = 0

        try:
            self.sock.settimeout(None)
            for idx, local_file in enumerate(local_files, start=1):
                fname = os.path.basename(local_file)
                dest_remote = os.path.join(self.current_path, fname)
                file_size = os.path.getsize(local_file)

                self.set_status(f"Mengunggah ({idx}/{total_files})...", "#2563eb")
                self.update_progress_ui(
                    f"Upload File {idx} dari {total_files}: {fname} (0%)",
                    0,
                    "Menghitung..."
                )

                send_msg(self.sock, {
                    "cmd": "upload_file",
                    "dest_path": dest_remote,
                    "file_size": file_size
                })

                sent_bytes = 0
                last_ui_update = time.time()
                last_bytes = 0
                current_speed_str = "0.0 B/s"

                with open(local_file, "rb") as f:
                    while True:
                        chunk = f.read(BUFFER_SIZE)
                        if not chunk:
                            break
                        self.sock.sendall(chunk)
                        sent_bytes += len(chunk)

                        now = time.time()
                        elapsed = now - last_ui_update
                        if elapsed >= 0.25 or sent_bytes == file_size:
                            if elapsed > 0:
                                speed_bps = (sent_bytes - last_bytes) / elapsed
                                current_speed_str = self.format_speed(speed_bps)
                            last_ui_update = now
                            last_bytes = sent_bytes

                            pct = (sent_bytes / file_size * 100) if file_size > 0 else 100
                            detail = (
                                f"Upload File {idx}/{total_files}: {fname} — "
                                f"{self.format_size(sent_bytes)} / {self.format_size(file_size)} ({pct:.1f}%)"
                            )
                            self.update_progress_ui(detail, pct, current_speed_str)

                resp = recv_msg(self.sock)
                if resp and resp.get("status") == "ok":
                    completed_files += 1
                else:
                    err = resp.get("msg", "Gagal upload") if resp else "Koneksi terputus"
                    self.top.after(0, lambda f=fname, e=err: messagebox.showerror("Gagal Upload", f"File '{f}' gagal:\n{e}"))
                    break

            self.sock.settimeout(3.0)
            if completed_files > 0:
                self.update_progress_ui(
                    f"Selesai! {completed_files} dari {total_files} file berhasil diunggah.",
                    100,
                    "Selesai"
                )
                self.top.after(0, lambda: messagebox.showinfo(
                    "Upload Selesai",
                    f"{completed_files} dari {total_files} file berhasil dikirim ke target!"
                ))
                self.is_busy = False
                self.navigate_to(self.current_path)
            else:
                self.update_progress_ui("Upload dibatalkan / gagal.", 0, "0.0 B/s")

        except Exception:
            self.close_socket()
            self.set_status("Koneksi terputus saat upload", "#dc2626")
            self.update_progress_ui("Transfer terputus.", 0, "0.0 B/s")
        finally:
            self.is_busy = False
            self.set_buttons_state(tk.NORMAL)

    # ==========================================
    # MULTI-DOWNLOAD DENGAN PROGRESS & SPEED
    # ==========================================
    def download_selected_files(self):
        if self.is_busy:
            return
        if not self.ensure_connected():
            messagebox.showwarning("Offline", "Koneksi ke target terputus. Nyalakan aplikasi di laptop lalu klik Refresh.")
            return

        selected = self.tree.selection()
        if not selected:
            messagebox.showinfo("Info", "Pilih minimal satu file di tabel terlebih dahulu (gunakan Ctrl/Shift untuk pilih banyak).")
            return

        files_to_download = []
        for item_id in selected:
            item_vals = self.tree.item(item_id, "values")
            if "File" in item_vals[0]:
                files_to_download.append(item_vals[1])

        if not files_to_download:
            messagebox.showwarning("Peringatan", "Hanya file yang dapat diunduh (folder dilewati).")
            return

        if len(files_to_download) == 1:
            save_path = filedialog.asksaveasfilename(
                title="Simpan File ke Komputer Lokal",
                initialfile=files_to_download[0]
            )
            if not save_path:
                return
            download_tasks = [(os.path.join(self.current_path, files_to_download[0]), save_path)]
        else:
            dest_folder = filedialog.askdirectory(title=f"Pilih Folder Tujuan untuk Menyimpan {len(files_to_download)} File")
            if not dest_folder:
                return
            download_tasks = [
                (os.path.join(self.current_path, fname), os.path.join(dest_folder, fname))
                for fname in files_to_download
            ]

        threading.Thread(
            target=self._worker_download_batch,
            args=(download_tasks,),
            daemon=True
        ).start()

    def _worker_download_batch(self, download_tasks):
        self.is_busy = True
        self.set_buttons_state(tk.DISABLED)
        total_files = len(download_tasks)
        completed_files = 0

        try:
            self.sock.settimeout(None)
            for idx, (src_remote, save_local) in enumerate(download_tasks, start=1):
                fname = os.path.basename(src_remote)
                self.set_status(f"Mendownload ({idx}/{total_files})...", "#2563eb")
                self.update_progress_ui(
                    f"Download File {idx} dari {total_files}: {fname} (0%)",
                    0,
                    "Menghitung..."
                )

                send_msg(self.sock, {"cmd": "download_file", "src_path": src_remote})
                resp = recv_msg(self.sock)
                if not resp or resp.get("status") != "ok":
                    err = resp.get("msg", "Gagal download") if resp else "Koneksi terputus"
                    self.top.after(0, lambda f=fname, e=err: messagebox.showerror("Gagal Download", f"File '{f}' gagal:\n{e}"))
                    break

                file_size = resp["file_size"]
                received_bytes = 0
                last_ui_update = time.time()
                last_bytes = 0
                current_speed_str = "0.0 B/s"

                with open(save_local, "wb") as f:
                    while received_bytes < file_size:
                        chunk = self.sock.recv(min(BUFFER_SIZE, file_size - received_bytes))
                        if not chunk:
                            break
                        f.write(chunk)
                        received_bytes += len(chunk)

                        now = time.time()
                        elapsed = now - last_ui_update
                        if elapsed >= 0.25 or received_bytes == file_size:
                            if elapsed > 0:
                                speed_bps = (received_bytes - last_bytes) / elapsed
                                current_speed_str = self.format_speed(speed_bps)
                            last_ui_update = now
                            last_bytes = received_bytes

                            pct = (received_bytes / file_size * 100) if file_size > 0 else 100
                            detail = (
                                f"Download File {idx}/{total_files}: {fname} — "
                                f"{self.format_size(received_bytes)} / {self.format_size(file_size)} ({pct:.1f}%)"
                            )
                            self.update_progress_ui(detail, pct, current_speed_str)

                if received_bytes == file_size:
                    completed_files += 1
                else:
                    break

            self.sock.settimeout(3.0)
            if completed_files > 0:
                self.update_progress_ui(
                    f"Selesai! {completed_files} dari {total_files} file berhasil diunduh.",
                    100,
                    "Selesai"
                )
                self.top.after(0, lambda: messagebox.showinfo(
                    "Download Selesai",
                    f"{completed_files} dari {total_files} file berhasil disimpan!"
                ))
                self.set_status("● Terhubung", "#16a34a")
            else:
                self.update_progress_ui("Download dibatalkan / gagal.", 0, "0.0 B/s")

        except Exception:
            self.close_socket()
            self.set_status("Koneksi terputus saat download", "#dc2626")
            self.update_progress_ui("Transfer terputus.", 0, "0.0 B/s")
        finally:
            self.is_busy = False
            self.set_buttons_state(tk.NORMAL)