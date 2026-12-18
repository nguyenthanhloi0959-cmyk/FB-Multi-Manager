import threading
from tkinter import messagebox, ttk
import customtkinter as ctk

from core.browser_manager import open_account_browser
from core.database import add_account, delete_account, get_all_accounts


class AccountsTab(ctk.CTkFrame):
    def __init__(self, master):
        super().__init__(master)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)  # Dành không gian co giãn cho bảng

        # --- Khu vực Thêm Tài khoản (row=0) ---
        add_frame = ctk.CTkFrame(self)
        add_frame.grid(row=0, column=0, padx=16, pady=(16, 8), sticky="ew")
        add_frame.columnconfigure(1, weight=1)

        ctk.CTkLabel(add_frame, text="Tên:").grid(row=0, column=0, padx=8, pady=4, sticky="w")
        self.acc_name_entry = ctk.CTkEntry(add_frame)
        self.acc_name_entry.grid(row=0, column=1, padx=8, pady=4, sticky="ew")

        ctk.CTkLabel(add_frame, text="UID:").grid(row=1, column=0, padx=8, pady=4, sticky="w")
        self.acc_uid_entry = ctk.CTkEntry(add_frame)
        self.acc_uid_entry.grid(row=1, column=1, padx=8, pady=4, sticky="ew")

        ctk.CTkLabel(add_frame, text="Proxy:").grid(row=2, column=0, padx=8, pady=4, sticky="w")
        self.acc_proxy_entry = ctk.CTkEntry(add_frame, placeholder_text="Tùy chọn")
        self.acc_proxy_entry.grid(row=2, column=1, padx=8, pady=4, sticky="ew")

        # --- Khu vực Nút hành động (row=1, đã tách riêng khỏi add_frame) ---
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.grid(row=1, column=0, padx=16, pady=6, sticky="ew")
        btn_frame.columnconfigure((0, 1, 2), weight=1)

        ctk.CTkButton(btn_frame, text="+ Thêm tài khoản", command=self._add_account).grid(
            row=0, column=0, padx=4, sticky="ew"
        )
        ctk.CTkButton(
            btn_frame,
            text="Mở trình duyệt",
            command=self._on_open_browser_clicked,
        ).grid(row=0, column=1, padx=4, sticky="ew")
        ctk.CTkButton(
            btn_frame,
            text="Xóa đã chọn",
            fg_color="darkred",
            hover_color="red",
            command=self._delete_selected_accounts,
        ).grid(row=0, column=2, padx=4, sticky="ew")

        # --- Khu vực Danh sách Tài khoản (row=2) ---
        list_frame = ctk.CTkFrame(self)
        list_frame.grid(row=2, column=0, padx=16, pady=(8, 16), sticky="nsew")

        ctk.CTkLabel(list_frame, text="Danh sách tài khoản").pack(padx=5, pady=5)

        cols = ("ID", "Tên gợi nhớ", "UID", "Proxy", "Trạng thái", "Ghi chú")
        self.account_tree = ttk.Treeview(list_frame, columns=cols, show="headings", selectmode="extended")
        for col in cols:
            self.account_tree.heading(col, text=col)
            self.account_tree.column(col, width=100 if col != "ID" else 50)
        self.account_tree.pack(padx=8, pady=8, fill="both", expand=True)

        self._load_accounts()

    def _run_on_ui(self, fn):
        """Đảm bảo mọi thao tác cập nhật widget/dialog luôn chạy trên main thread."""
        if threading.current_thread() is threading.main_thread():
            fn()
        else:
            self.after(0, fn)

    def _safe_show_warning(self, title: str, message: str):
        self._run_on_ui(lambda: messagebox.showwarning(title, message))

    def _safe_show_error(self, title: str, message: str):
        self._run_on_ui(lambda: messagebox.showerror(title, message))

    def _add_account(self):
        try:
            name = self.acc_name_entry.get().strip()
            uid = self.acc_uid_entry.get().strip()
            proxy = self.acc_proxy_entry.get().strip() or None

            if not name or not uid:
                print("⚠️ Vui lòng nhập đầy đủ Tên và UID.")
                self._safe_show_warning("Thiếu thông tin", "Vui lòng nhập đầy đủ Tên tài khoản và UID.")
                return

            success, message = add_account(name, uid, proxy=proxy)
            if not success:
                print(f"❌ {message}")
                self._safe_show_error("Không thể thêm tài khoản", message)
                return

            print(f"✅ {message}")

            def _clear_and_reload():
                self.acc_name_entry.delete(0, "end")
                self.acc_uid_entry.delete(0, "end")
                self.acc_proxy_entry.delete(0, "end")
                self._load_accounts()

            self._run_on_ui(_clear_and_reload)
        except Exception as e:
            msg = f"Lỗi khi thêm tài khoản: {e}"
            print(f"❌ {msg}")
            self._safe_show_error("Lỗi", msg)

    def _delete_selected_accounts(self):
        try:
            selected_items = self.account_tree.selection()
            if not selected_items:
                print("⚠️ Vui lòng chọn tài khoản cần xóa.")
                self._safe_show_warning("Chưa chọn tài khoản", "Vui lòng chọn ít nhất một tài khoản cần xóa.")
                return

            deleted_count = 0
            for item_id in selected_items:
                item = self.account_tree.item(item_id)
                values = item.get("values")
                if not values:
                    continue

                try:
                    account_id = int(values[0])
                except (ValueError, IndexError):
                    print(f"⚠️ Không thể đọc ID tài khoản từ dòng đã chọn: {values}")
                    continue

                if delete_account(account_id):
                    deleted_count += 1
                    print(f"✅ Đã xóa tài khoản ID: {account_id}")
                else:
                    msg = f"Không tìm thấy hoặc không thể xóa tài khoản ID: {account_id}"
                    print(f"❌ {msg}")
                    self._safe_show_error("Xóa thất bại", msg)

            if deleted_count > 0:
                self._run_on_ui(self._load_accounts)
                print(f"🔄 Đã xóa {deleted_count} tài khoản và làm mới danh sách.")
        except Exception as e:
            msg = f"Lỗi khi xóa tài khoản: {e}"
            print(f"❌ {msg}")
            self._safe_show_error("Lỗi", msg)

    def _on_open_browser_clicked(self):
        """Đọc dòng đang chọn trên main thread trước khi mở trình duyệt ở thread phụ."""
        try:
            selected_item = self.account_tree.selection()
            if not selected_item:
                print("Vui lòng chọn một tài khoản trước khi mở trình duyệt.")
                self._safe_show_warning("Chưa chọn tài khoản", "Vui lòng chọn một tài khoản trước khi mở trình duyệt.")
                return

            values = self.account_tree.item(selected_item[0], "values")
            try:
                acc_id = int(values[0])
                proxy = values[3] if len(values) > 3 and values[3] and values[3] != "None" else None
            except (ValueError, IndexError):
                print("Lỗi định dạng ID tài khoản.")
                self._safe_show_error("Lỗi dữ liệu", "Lỗi định dạng ID tài khoản.")
                return

            threading.Thread(
                target=self._open_browser_worker,
                args=(acc_id, proxy),
                daemon=True,
            ).start()
        except Exception as e:
            msg = f"Lỗi khi mở trình duyệt: {e}"
            print(f"❌ {msg}")
            self._safe_show_error("Lỗi", msg)

    def _open_browser_worker(self, acc_id: int, proxy):
        try:
            open_account_browser(acc_id, proxy)
        except Exception as e:
            msg = f"Lỗi khi mở trình duyệt cho ID {acc_id}: {e}"
            print(f"❌ {msg}")
            self._safe_show_error("Lỗi trình duyệt", msg)

    def _load_accounts(self):
        if threading.current_thread() is not threading.main_thread():
            self.after(0, self._load_accounts)
            return

        for item in self.account_tree.get_children():
            self.account_tree.delete(item)

        try:
            accounts = get_all_accounts()
            for acc in accounts:
                # Dự phòng an toàn theo số cột trả về từ DB
                acc_id = acc[0]
                name = acc[1] if len(acc) > 1 and acc[1] is not None else ""
                uid = acc[2] if len(acc) > 2 and acc[2] is not None else ""
                proxy = acc[3] if len(acc) > 3 and acc[3] else "None"
                status = acc[5] if len(acc) > 5 else "Ready"
                notes = acc[6] if len(acc) > 6 and acc[6] else ""
                self.account_tree.insert("", "end", values=(acc_id, name, uid, proxy, status, notes))
        except Exception as e:
            print(f"Lỗi khi tải tài khoản từ DB: {e}")
