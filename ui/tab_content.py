import re
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
import customtkinter as ctk

from automation.actions import spin_text
from automation.runner import run_seeding_batch
from core.ai_rewriter import (
    download_model,
    get_model_info,
    install_model_from_file,
    is_model_installed,
    is_runtime_installed,
    rewrite_text,
)
from core.vpn_manager import VPNManager

_SPINTAX_RE = re.compile(r"\{[^}]+\|[^}]+\}")


class ContentTab(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(5, weight=1)  # Cho khung Log tự co giãn

        self.stop_event = threading.Event()
        self._ai_cancel_event = threading.Event()
        self._ai_busy = False
        self._vpn_busy = False
        self._undo_content = None

        self.vpn_manager = VPNManager(provider="warp")

        # --- 1. Nội dung (Content) ---
        content_frame = ctk.CTkFrame(self)
        content_frame.grid(row=0, column=0, padx=20, pady=(14, 8), sticky="ew")
        content_frame.columnconfigure(0, weight=1)

        ctk.CTkLabel(
            content_frame, text="Nội dung (Hỗ trợ Spintax: {a|b|c}):"
        ).grid(row=0, column=0, padx=8, pady=(8, 4), sticky="w")
        self.content_textbox = ctk.CTkTextbox(content_frame, wrap="word", height=95)
        self.content_textbox.grid(row=1, column=0, padx=8, pady=(0, 6), sticky="nsew")

        # Thanh công cụ AI gọn nhẹ
        ai_toolbar = ctk.CTkFrame(content_frame, fg_color="transparent")
        ai_toolbar.grid(row=2, column=0, padx=8, pady=(0, 6), sticky="ew")

        self.ai_rewrite_button = ctk.CTkButton(
            ai_toolbar,
            text="✨ Sửa lại bằng AI",
            width=140,
            command=self._on_ai_rewrite_clicked,
        )
        self.ai_rewrite_button.pack(side="left", padx=(0, 6))

        self.undo_button = ctk.CTkButton(
            ai_toolbar,
            text="↩ Hoàn tác",
            width=95,
            fg_color="gray40",
            hover_color="gray30",
            state="disabled",
            command=self._on_undo_clicked,
        )
        self.undo_button.pack(side="left", padx=(0, 10))

        self.use_ai_var = tk.BooleanVar(value=False)
        self.use_ai_checkbox = ctk.CTkCheckBox(
            ai_toolbar,
            text="Tự viết lại bằng AI khi chạy",
            variable=self.use_ai_var,
        )
        self.use_ai_checkbox.pack(side="left", padx=(0, 10))

        self.ai_status_label = ctk.CTkLabel(ai_toolbar, text="AI: Chưa kiểm tra", text_color="gray70")
        self.ai_status_label.pack(side="right", padx=(6, 0))

        # Thanh tiến độ tải model (chỉ hiện khi đang tải)
        self.ai_progress_frame = ctk.CTkFrame(content_frame, fg_color="transparent")
        self.ai_progress_bar = ctk.CTkProgressBar(self.ai_progress_frame)
        self.ai_progress_bar.set(0)
        self.ai_progress_bar.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.ai_progress_label = ctk.CTkLabel(self.ai_progress_frame, text="0%", width=50)
        self.ai_progress_label.pack(side="left", padx=(0, 6))
        self.ai_cancel_btn = ctk.CTkButton(
            self.ai_progress_frame,
            text="Hủy",
            width=55,
            fg_color="darkred",
            hover_color="red",
            command=self._cancel_model_download,
        )
        self.ai_cancel_btn.pack(side="left")

        # --- 2. URL Mục tiêu ---
        url_frame = ctk.CTkFrame(self)
        url_frame.grid(row=1, column=0, padx=20, pady=(4, 4), sticky="ew")
        url_frame.columnconfigure(1, weight=1)

        ctk.CTkLabel(url_frame, text="URL Mục tiêu:").grid(
            row=0, column=0, padx=8, pady=6, sticky="w"
        )
        self.target_url_entry = ctk.CTkEntry(url_frame, placeholder_text="https://www.facebook.com/...")
        self.target_url_entry.grid(row=0, column=1, padx=8, pady=6, sticky="ew")

        # --- 3. Loại hành động, Delay & VPN ---
        settings_frame = ctk.CTkFrame(self)
        settings_frame.grid(row=2, column=0, padx=20, pady=(6, 8), sticky="ew")
        settings_frame.columnconfigure((0, 1, 2, 3), weight=1)

        ctk.CTkLabel(settings_frame, text="Loại hành động:").grid(
            row=0, column=0, padx=8, pady=6, sticky="w"
        )
        self.action_type = ctk.CTkOptionMenu(
            settings_frame, values=["Đăng bài", "Comment seeding"], width=150
        )
        self.action_type.grid(row=0, column=1, padx=8, pady=6, sticky="w")
        self.action_type.set("Comment seeding")

        ctk.CTkLabel(settings_frame, text="Delay Min (s):").grid(
            row=1, column=0, padx=8, pady=6, sticky="w"
        )
        self.delay_min_entry = ctk.CTkEntry(settings_frame, width=80)
        self.delay_min_entry.insert(0, "5")
        self.delay_min_entry.grid(row=1, column=1, padx=8, pady=6, sticky="w")

        ctk.CTkLabel(settings_frame, text="Delay Max (s):").grid(
            row=1, column=2, padx=8, pady=6, sticky="w"
        )
        self.delay_max_entry = ctk.CTkEntry(settings_frame, width=80)
        self.delay_max_entry.insert(0, "10")
        self.delay_max_entry.grid(row=1, column=3, padx=8, pady=6, sticky="w")

        # Hàng VPN gọn bên dưới hàng Delay
        vpn_row = ctk.CTkFrame(settings_frame, fg_color="transparent")
        vpn_row.grid(row=2, column=0, columnspan=4, padx=8, pady=(2, 8), sticky="ew")

        self.use_vpn_var = tk.BooleanVar(value=False)
        self.use_vpn_checkbox = ctk.CTkCheckBox(
            vpn_row,
            text="Tự đổi VPN (WARP) mỗi nick",
            variable=self.use_vpn_var,
        )
        self.use_vpn_checkbox.pack(side="left", padx=(0, 12))

        self.skip_same_ip_var = tk.BooleanVar(value=False)
        self.skip_same_ip_checkbox = ctk.CTkCheckBox(
            vpn_row,
            text="Bỏ qua nick nếu không đổi được IP",
            variable=self.skip_same_ip_var,
        )
        self.skip_same_ip_checkbox.pack(side="left", padx=(0, 12))

        self.test_vpn_button = ctk.CTkButton(
            vpn_row,
            text="🔄 Test đổi IP",
            width=115,
            command=self._on_test_vpn_clicked,
        )
        self.test_vpn_button.pack(side="left", padx=(0, 10))

        self.vpn_status_label = ctk.CTkLabel(vpn_row, text="VPN: Chưa kiểm tra", text_color="gray70")
        self.vpn_status_label.pack(side="right", padx=(6, 0))

        # --- 4. Nút điều khiển ---
        button_frame = ctk.CTkFrame(self, fg_color="transparent")
        button_frame.grid(row=3, column=0, padx=20, pady=(2, 4), sticky="ew")
        button_frame.columnconfigure((0, 1), weight=1)

        self.start_button = ctk.CTkButton(
            button_frame, text="🚀 Bắt đầu chạy", command=self._start_seeding
        )
        self.start_button.grid(row=0, column=0, padx=5, pady=4, sticky="ew")

        self.stop_button = ctk.CTkButton(
            button_frame,
            text="🛑 Dừng",
            command=self._stop_seeding,
            fg_color="darkred",
            hover_color="red",
            state="disabled",
        )
        self.stop_button.grid(row=0, column=1, padx=5, pady=4, sticky="ew")

        # --- 5. Khung Log hoạt động ---
        ctk.CTkLabel(self, text="Log hoạt động:").grid(
            row=4, column=0, padx=20, pady=(6, 2), sticky="w"
        )
        self.log_textbox = ctk.CTkTextbox(self, wrap="word", height=150)
        self.log_textbox.grid(row=5, column=0, padx=20, pady=(0, 14), sticky="nsew")

        # Cập nhật trạng thái AI và VPN ban đầu
        self._refresh_ai_status()
        self._refresh_vpn_status()

    # =========================================================================
    # Trạng thái AI / VPN
    # =========================================================================
    def _refresh_ai_status(self):
        if is_runtime_installed() and is_model_installed():
            self.ai_status_label.configure(text="AI: Sẵn sàng", text_color="#51CF66")
        else:
            self.ai_status_label.configure(text="AI: Chưa cài", text_color="#FF9F43")

    def _reset_ai_button(self):
        self._ai_busy = False
        self.ai_rewrite_button.configure(state="normal", text="✨ Sửa lại bằng AI")
        self._refresh_ai_status()

    def _refresh_vpn_status(self):
        if self.vpn_manager.is_installed():
            self.vpn_status_label.configure(text="Đã cài WARP", text_color="#51CF66")
        else:
            self.vpn_status_label.configure(text="Chưa cài WARP", text_color="#FF6B6B")

    # =========================================================================
    # Xử lý AI viết lại nội dung & tải model
    # =========================================================================
    def _on_undo_clicked(self):
        if self._undo_content is None:
            return
        self.content_textbox.delete("1.0", "end")
        self.content_textbox.insert("1.0", self._undo_content)
        self._log("↩ Đã hoàn tác về nội dung trước khi AI chỉnh sửa.", "blue")
        self._undo_content = None
        self.undo_button.configure(state="disabled")

    def _on_ai_rewrite_clicked(self):
        if self._ai_busy:
            return

        try:
            content = self.content_textbox.get("1.0", "end-1c").strip()
            if not content:
                self._log("⚠️ Vui lòng nhập nội dung trước khi bấm sửa bằng AI.", "red")
                messagebox.showwarning("Thiếu nội dung", "Vui lòng nhập nội dung cần AI viết lại.")
                return

            info = get_model_info()
            if not info["runtime_installed"]:
                hint = info["install_hint"]
                self._log(
                    "⚠️ Chưa tìm thấy runtime AI tại tools/llama/llama-server.exe "
                    "hoặc tools/llama/llama.exe.",
                    "red",
                )
                messagebox.showwarning("Chưa cài đặt AI runtime", hint)
                return

            if not info["model_installed"]:
                confirm = messagebox.askyesno(
                    "Tải model AI cục bộ",
                    f"Chưa tìm thấy model AI trên máy.\n\n"
                    f"• Model: {info['name']}\n"
                    f"• Dung lượng tải: khoảng {info['estimated_size']}\n"
                    f"• Nơi lưu: {info['path']}\n\n"
                    "Bạn có đồng ý tải model về ngay bây giờ không?",
                )
                if not confirm:
                    self._log("ℹ️ Đã hủy tải model AI.", "blue")
                    return
                self._start_model_download_then_rewrite(content)
                return

            self._start_ai_rewrite_thread(content)
        except Exception as e:
            self._log(f"❌ Lỗi khi xử lý nút AI: {e}", "red")
            self.after(0, self._reset_ai_button)

    def _start_model_download_then_rewrite(self, original_content: str):
        self._ai_busy = True
        self._ai_cancel_event.clear()
        self.ai_rewrite_button.configure(state="disabled", text="Đang tải AI...")
        self.ai_progress_bar.set(0)
        self.ai_progress_label.configure(text="0%")
        self.ai_progress_frame.grid(row=3, column=0, padx=8, pady=(0, 8), sticky="ew")

        self._log("⬇️ Bắt đầu tải model Qwen2.5-0.5B-Instruct (Q4_K_M) (~400–500 MB)...", "blue")

        def worker():
            last_logged_bucket = [-1]

            def on_progress(downloaded: int, total: int, percent: float):
                ratio = (percent / 100.0) if total > 0 else 0.0
                label_text = f"{percent:.0f}%" if total > 0 else f"{downloaded / (1024**2):.1f} MB"
                self.after(
                    0,
                    lambda r=ratio, t=label_text: (
                        self.ai_progress_bar.set(r),
                        self.ai_progress_label.configure(text=t),
                    ),
                )
                bucket = int(percent // 10) * 10
                if total > 0 and bucket > last_logged_bucket[0]:
                    last_logged_bucket[0] = bucket
                    self._safe_log(f"   ⬇️ Đang tải model: {bucket}%", "blue")

            ok, msg = download_model(progress_cb=on_progress, stop_event=self._ai_cancel_event)
            self.after(0, lambda: self._on_model_download_finished(ok, msg, original_content))

        threading.Thread(target=worker, daemon=True).start()

    def _cancel_model_download(self):
        if not self._ai_cancel_event.is_set():
            self._ai_cancel_event.set()
            self._log("🛑 Đang hủy tải model AI...", "red")

    def _on_model_download_finished(self, ok: bool, msg: str, original_content: str):
        self.ai_progress_frame.grid_forget()
        self._refresh_ai_status()

        if ok:
            self._log(f"✅ {msg}", "green")
            self._ai_busy = False
            self._start_ai_rewrite_thread(original_content)
            return

        self._log(f"❌ {msg}", "red")
        self._ai_busy = False
        self.ai_rewrite_button.configure(state="normal", text="✨ Sửa lại bằng AI")

        if not self._ai_cancel_event.is_set():
            pick = messagebox.askyesno(
                "Tải model thất bại",
                f"{msg}\n\nBạn có muốn chọn sẵn file model .gguf trên máy không?",
            )
            if pick:
                file_path = filedialog.askopenfilename(
                    title="Chọn file model GGUF",
                    filetypes=[("GGUF Model", "*.gguf"), ("Tất cả file", "*.*")],
                )
                if file_path:
                    ok_local, msg_local = install_model_from_file(file_path)
                    self._refresh_ai_status()
                    if ok_local:
                        self._log(f"✅ {msg_local}", "green")
                        self._start_ai_rewrite_thread(original_content)
                    else:
                        self._log(f"❌ {msg_local}", "red")
                        messagebox.showerror("Lỗi nhập model", msg_local)

    def _start_ai_rewrite_thread(self, original_content: str):
        if self._ai_busy:
            return

        self._ai_busy = True
        self.ai_rewrite_button.configure(state="disabled", text="Đang viết lại...")

        try:
            has_spintax = bool(_SPINTAX_RE.search(original_content))
            source_text = spin_text(original_content) if has_spintax else original_content
            if has_spintax:
                self._log(
                    f"ℹ️ Nội dung có Spintax — lấy biến thể để AI viết lại: {source_text}",
                    "blue",
                )

            action = self.action_type.get()
            self._log("✨ Đang chạy AI cục bộ để viết lại nội dung...", "blue")
        except Exception as e:
            self._log(f"❌ Lỗi chuẩn bị nội dung AI: {e}", "red")
            self.after(0, self._reset_ai_button)
            return

        def worker():
            rewritten = original_content
            ok = False
            msg = "Không thể viết lại nội dung."
            try:
                rewritten, ok, msg = rewrite_text(source_text, action_type=action)
            except Exception as e:
                ok = False
                msg = f"Lỗi AI cục bộ: {e}"
            finally:
                self.after(
                    0,
                    lambda r=rewritten, s=ok, m=msg: self._on_ai_rewrite_finished(
                        original_content, r, s, m
                    ),
                )

        threading.Thread(target=worker, daemon=True).start()

    def _on_ai_rewrite_finished(self, original_content: str, rewritten: str, ok: bool, msg: str):
        try:
            if ok:
                self._undo_content = original_content
                self.undo_button.configure(state="normal")
                self.content_textbox.delete("1.0", "end")
                self.content_textbox.insert("1.0", rewritten)
                self._log(f"✅ {msg}", "green")
            else:
                self._log(f"⚠️ {msg}", "red")
        except Exception as e:
            self._log(f"❌ Lỗi cập nhật kết quả AI lên giao diện: {e}", "red")
        finally:
            self._reset_ai_button()

    # =========================================================================
    # Test VPN (Cloudflare WARP)
    # =========================================================================
    def _on_test_vpn_clicked(self):
        if self._vpn_busy:
            return
        self._refresh_vpn_status()
        if not self.vpn_manager.is_installed():
            hint = self.vpn_manager.get_install_hint()
            self._log(f"⚠️ {hint}", "red")
            messagebox.showwarning("Chưa cài Cloudflare WARP", hint)
            return

        self._vpn_busy = True
        self.test_vpn_button.configure(state="disabled", text="Đang đổi IP...")
        self._log("--- Bắt đầu test đổi IP bằng Cloudflare WARP ---", "blue")

        def worker():
            try:
                self.vpn_manager.rotate_ip(log_fn=self._safe_log, stop_event=None)
            finally:
                self.after(0, self._reset_vpn_test_button)

        threading.Thread(target=worker, daemon=True).start()

    def _reset_vpn_test_button(self):
        self._vpn_busy = False
        self.test_vpn_button.configure(state="normal", text="🔄 Test đổi IP")
        self._refresh_vpn_status()

    # =========================================================================
    # Điều khiển chạy Seeding
    # =========================================================================
    def _start_seeding(self):
        content = self.content_textbox.get("1.0", "end-1c").strip()
        url = self.target_url_entry.get().strip()
        action = self.action_type.get()
        use_vpn = bool(self.use_vpn_var.get())
        skip_same_ip = bool(self.skip_same_ip_var.get())
        use_ai_rewrite = bool(self.use_ai_var.get())

        try:
            min_delay = float(self.delay_min_entry.get())
            max_delay = float(self.delay_max_entry.get())
            if min_delay > max_delay:
                min_delay, max_delay = max_delay, min_delay
        except ValueError:
            self._log("LỖI: Delay Min/Max phải là số hợp lệ.", "red")
            return

        if not content or not url:
            self._log("LỖI: Vui lòng nhập đầy đủ Nội dung và URL mục tiêu.", "red")
            return

        self.stop_event.clear()
        self.start_button.configure(state="disabled", text="Đang chạy...")
        self.stop_button.configure(state="normal")

        self._log(f"--- Bắt đầu quy trình {action} ---", "blue")
        self._log(
            f"URL: {url} | Delay: {min_delay}s - {max_delay}s | "
            f"VPN: {'Bật' if use_vpn else 'Tắt'} | AI: {'Bật' if use_ai_rewrite else 'Tắt'}",
            "blue",
        )

        worker = threading.Thread(
            target=self._run_worker,
            args=(content, url, action, min_delay, max_delay, use_vpn, skip_same_ip, use_ai_rewrite),
            daemon=True,
        )
        worker.start()

    def _stop_seeding(self):
        if not self.stop_event.is_set():
            self.stop_event.set()
            self._log("🛑 Đã gửi yêu cầu dừng. Đang chờ tác vụ hiện tại kết thúc...", "red")
            self.stop_button.configure(state="disabled")

    def _run_worker(
        self,
        content: str,
        url: str,
        action: str,
        min_delay: float,
        max_delay: float,
        use_vpn: bool,
        skip_same_ip: bool,
        use_ai_rewrite: bool,
    ):
        try:
            run_seeding_batch(
                action_type=action,
                target_url=url,
                content_template=content,
                delay_min=min_delay,
                delay_max=max_delay,
                stop_event=self.stop_event,
                log_fn=self._safe_log,
                use_vpn=use_vpn,
                skip_if_same_ip=skip_same_ip,
                use_ai_rewrite=use_ai_rewrite,
            )
        except Exception as e:
            self._safe_log(f"❌ Lỗi ngoài ý muốn trong luồng chạy: {e}", "red")
        finally:
            self.after(0, self._reset_ui)

    def _reset_ui(self):
        self.start_button.configure(state="normal", text="🚀 Bắt đầu chạy")
        self.stop_button.configure(state="disabled")

    def _safe_log(self, message: str, color: str = "white"):
        self.after(0, lambda m=message, c=color: self._log(m, c))

    def _log(self, message: str, color: str = "white"):
        self.log_textbox.configure(state="normal")
        self.log_textbox._textbox.tag_configure("red", foreground="#FF6B6B")
        self.log_textbox._textbox.tag_configure("blue", foreground="#6CB4EE")
        self.log_textbox._textbox.tag_configure("green", foreground="#51CF66")
        self.log_textbox._textbox.tag_configure("white", foreground="white")

        self.log_textbox.insert("end", f"{message}\n", color)
        self.log_textbox.see("end")
        self.log_textbox.configure(state="disabled")
