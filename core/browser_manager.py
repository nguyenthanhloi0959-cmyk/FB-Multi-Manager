import os
import threading
from playwright.sync_api import sync_playwright

from core.paths import get_base_dir

BASE_PROFILE_DIR = str(get_base_dir() / "data" / "profiles")


def open_account_browser(account_id: int, proxy: str = None):
    """Mở trình duyệt Chromium với profile riêng và giữ mở đến khi người dùng tự tắt."""
    profile_path = os.path.abspath(os.path.join(BASE_PROFILE_DIR, f"acc_{account_id}"))
    os.makedirs(profile_path, exist_ok=True)
    print(f"--- Đang mở trình duyệt cho Account ID {account_id}: {profile_path} ---")

    launch_kwargs = {
        "user_data_dir": profile_path,
        "headless": False,
        "args": [
            "--disable-blink-features=AutomationControlled",
        ],
    }

    if proxy and proxy.strip():
        launch_kwargs["proxy"] = {"server": proxy.strip()}

    closed_event = threading.Event()

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch_persistent_context(**launch_kwargs)
            browser.on("close", lambda: closed_event.set())

            page = browser.pages[0] if browser.pages else browser.new_page()
            print("🌐 Đang điều hướng đến Facebook...")
            page.goto("https://www.facebook.com", wait_until="domcontentloaded", timeout=60000)
            print(f"✅ Trình duyệt Account ID {account_id} đã sẵn sàng. Hãy đóng cửa sổ trình duyệt khi xong.")

            # Giữ khối sync_playwright sống cho tới khi người dùng tự đóng cửa sổ
            while not closed_event.is_set():
                closed_event.wait(timeout=1)

            print(f"🔒 Đã đóng trình duyệt cho Account ID {account_id}.")
    except Exception as e:
        print(f"❌ Lỗi khi mở trình duyệt cho Account ID {account_id}: {e}")


def test_run_cli():
    """Chạy thử mở trình duyệt từ Terminal."""
    print("==============================================")
    print("     TESTING BROWSER MANAGER (CLI)")
    print("==============================================")
    open_account_browser(account_id=1, proxy=None)


if __name__ == "__main__":
    test_run_cli()