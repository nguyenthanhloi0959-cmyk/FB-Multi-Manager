import customtkinter as ctk
from core.ai_rewriter import stop_server
from ui.tab_accounts import AccountsTab
from ui.tab_content import ContentTab


class FBMultiManagerApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("FB Multi-Manager")
        self.geometry("900x650")
        ctk.set_appearance_mode("system")
        ctk.set_default_color_theme("blue")

        self.tabview = ctk.CTkTabview(self)
        self.tabview.pack(padx=16, pady=16, fill="both", expand=True)

        self.tabview.add("Tài khoản")
        self.tabview.add("Đăng bài / Seeding")

        self.accounts_tab = AccountsTab(self.tabview.tab("Tài khoản"))
        self.accounts_tab.pack(fill="both", expand=True)

        self.content_tab = ContentTab(self.tabview.tab("Đăng bài / Seeding"))
        self.content_tab.pack(fill="both", expand=True)

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _on_close(self):
        try:
            stop_server()
        finally:
            self.destroy()


if __name__ == "__main__":
    app = FBMultiManagerApp()
    try:
        app.mainloop()
    finally:
        stop_server()