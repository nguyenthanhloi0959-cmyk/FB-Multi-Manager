import os
import random
import threading
import time
from typing import Callable, Optional

from playwright.sync_api import Page, TimeoutError as PlaywrightTimeoutError, sync_playwright

from automation.actions import comment_on_post, post_to_target, spin_text
from core.ai_rewriter import is_library_installed, is_model_installed, rewrite_text
from core.database import get_all_accounts
from core.paths import get_base_dir
from core.vpn_manager import VPNManager

BASE_PROFILE_DIR = str(get_base_dir() / "data" / "profiles")


def _emit(log_fn: Optional[Callable], message: str, color: str = "white"):
    """Gọi log_fn an toàn với màu sắc."""
    if not log_fn:
        print(message)
        return
    try:
        log_fn(message, color)
    except TypeError:
        log_fn(message)


def _auto_color_log(log_fn: Optional[Callable], message: str):
    """Tự chọn màu log dựa trên nội dung thông điệp từ actions.py."""
    if "✅" in message:
        _emit(log_fn, message, "green")
    elif "❌" in message or "⚠️" in message or "LỖI" in message.upper():
        _emit(log_fn, message, "red")
    elif "---" in message:
        _emit(log_fn, message, "blue")
    else:
        _emit(log_fn, message, "white")


def _extract_account_info(acc):
    """Lấy (account_id, name, proxy) an toàn từ tuple hoặc dict."""
    if isinstance(acc, dict):
        acc_id = acc.get("id")
        name = acc.get("name", f"ID {acc_id}")
        proxy = acc.get("proxy")
    else:
        acc_id = acc[0]
        name = acc[1] if len(acc) > 1 and acc[1] else f"ID {acc_id}"
        proxy = acc[3] if len(acc) > 3 else None

    if proxy and str(proxy).strip().lower() == "none":
        proxy = None
    elif proxy:
        proxy = str(proxy).strip() or None

    return acc_id, name, proxy


def _check_login_issue(page: Page) -> Optional[str]:
    """Kiểm tra nhanh trạng thái đăng nhập/checkpoint trên Facebook."""
    current_url = (page.url or "").lower()
    if "checkpoint" in current_url:
        return "Tài khoản đang bị checkpoint (xác minh danh tính)."
    if "/login" in current_url or "login.php" in current_url:
        return "Tài khoản chưa đăng nhập Facebook."

    try:
        login_form = page.locator("input[name='email'], input[name='pass']").first
        if login_form.count() > 0 and login_form.is_visible(timeout=2000):
            return "Phát hiện form đăng nhập Facebook — tài khoản chưa đăng nhập."
    except Exception:
        pass

    return None


def _sleep_interruptible(seconds: float, stop_event: threading.Event) -> bool:
    """Ngủ theo từng bước 1 giây để phản hồi stop_event ngay lập tức.
    Trả về True nếu bị dừng giữa chừng.
    """
    remaining = seconds
    while remaining > 0:
        if stop_event.is_set():
            return True
        step = min(1.0, remaining)
        time.sleep(step)
        remaining -= step
    return stop_event.is_set()


def run_seeding_batch(
    action_type: str,
    target_url: str,
    content_template: str,
    delay_min: float,
    delay_max: float,
    stop_event: threading.Event,
    log_fn: Optional[Callable] = None,
    use_vpn: bool = False,
    skip_if_same_ip: bool = False,
    use_ai_rewrite: bool = False,
):
    """Chạy tuần tự tác vụ Đăng bài / Comment seeding cho toàn bộ tài khoản."""
    accounts = get_all_accounts()
    if not accounts:
        _emit(log_fn, "❌ Không tìm thấy tài khoản nào trong cơ sở dữ liệu.", "red")
        return

    total = len(accounts)
    _emit(log_fn, f"✅ Phát hiện {total} tài khoản để xử lý.", "green")

    vpn = VPNManager(provider="warp") if use_vpn else None
    if use_ai_rewrite:
        if not is_library_installed():
            _emit(log_fn, "⚠️ AI chưa sẵn sàng (chưa cài llama-cpp-python). Sẽ dùng nội dung Spintax gốc.", "red")
        elif not is_model_installed():
            _emit(log_fn, "⚠️ AI chưa sẵn sàng (chưa có file model .gguf). Sẽ dùng nội dung Spintax gốc.", "red")

    for i, acc in enumerate(accounts):
        if stop_event.is_set():
            _emit(log_fn, "🛑 Đã nhận lệnh dừng trước khi xử lý tài khoản tiếp theo.", "red")
            break

        account_id, name, proxy = _extract_account_info(acc)
        _emit(
            log_fn,
            f"\n⚙️ Đang xử lý tài khoản {i + 1}/{total}: {name} (ID: {account_id})...",
            "blue",
        )

        # Bước 1: Đổi IP bằng VPN (nếu bật)
        if vpn is not None:
            vpn_ok, vpn_msg, old_ip, new_ip = vpn.rotate_ip(
                log_fn=log_fn,
                stop_event=stop_event,
            )
            if stop_event.is_set():
                _emit(log_fn, "🛑 Đã nhận lệnh dừng trong lúc đổi VPN.", "red")
                break
            if not vpn_ok:
                if skip_if_same_ip:
                    _emit(
                        log_fn,
                        f"   ⏭️ Bỏ qua {name} (ID: {account_id}) do không đổi được IP ({vpn_msg}).",
                        "red",
                    )
                    continue
                _emit(
                    log_fn,
                    f"   ⚠️ Không đổi được IP ({vpn_msg}), vẫn tiếp tục chạy theo cấu hình.",
                    "red",
                )

        context = None
        try:
            profile_path = os.path.abspath(os.path.join(BASE_PROFILE_DIR, f"acc_{account_id}"))
            os.makedirs(profile_path, exist_ok=True)

            final_text = spin_text(content_template)

            # Bước 2: Tự viết lại bằng AI cục bộ (nếu bật và đã sẵn sàng)
            if use_ai_rewrite and is_library_installed() and is_model_installed():
                _emit(log_fn, "   ✨ Đang viết lại nội dung bằng AI cục bộ...", "blue")
                rewritten, ai_ok, ai_msg = rewrite_text(final_text, action_type=action_type)
                if ai_ok:
                    final_text = rewritten
                    _emit(log_fn, f"   ✨ Nội dung sau AI: {final_text}", "green")
                else:
                    _emit(log_fn, f"   ⚠️ {ai_msg} — giữ nguyên: {final_text}", "red")

            launch_kwargs = {
                "user_data_dir": profile_path,
                "headless": False,
                "args": [
                    "--disable-blink-features=AutomationControlled",
                ],
            }
            if proxy:
                launch_kwargs["proxy"] = {"server": proxy}

            with sync_playwright() as p:
                try:
                    context = p.chromium.launch_persistent_context(**launch_kwargs)
                    page = context.pages[0] if context.pages else context.new_page()

                    _emit(log_fn, "   🌐 Đang kiểm tra trạng thái đăng nhập Facebook...", "white")
                    page.goto("https://www.facebook.com", wait_until="domcontentloaded", timeout=30000)
                    time.sleep(random.uniform(1.5, 2.5))

                    login_issue = _check_login_issue(page)
                    if login_issue:
                        _emit(log_fn, f"   ⚠️ Bỏ qua {name} (ID: {account_id}): {login_issue}", "red")
                        continue

                    if stop_event.is_set():
                        _emit(log_fn, "   🛑 Đã nhận lệnh dừng.", "red")
                        break

                    action_logger = lambda msg: _auto_color_log(log_fn, f"   {msg}")

                    if action_type == "Đăng bài":
                        post_to_target(page, target_url, final_text, log_fn=action_logger)
                    elif action_type in ("Comment seeding", "Bình luận"):
                        comment_on_post(page, target_url, final_text, log_fn=action_logger)
                    else:
                        _emit(log_fn, f"   ❌ Hành động không xác định: {action_type}", "red")
                finally:
                    if context is not None:
                        try:
                            context.close()
                        except Exception:
                            pass
                        context = None

        except PlaywrightTimeoutError:
            _emit(log_fn, f"   ❌ Timeout khi xử lý tài khoản {name} (ID: {account_id}).", "red")
        except Exception as e:
            _emit(log_fn, f"   ❌ Lỗi tài khoản {name} (ID: {account_id}): {e}", "red")

        if i < total - 1 and not stop_event.is_set():
            sleep_time = random.uniform(delay_min, delay_max)
            _emit(log_fn, f"   ⏳ Nghỉ {sleep_time:.1f}s trước khi chuyển nick...", "blue")
            if _sleep_interruptible(sleep_time, stop_event):
                _emit(log_fn, "🛑 Đã dừng trong lúc chờ delay.", "red")
                break

    if stop_event.is_set():
        _emit(log_fn, "\n🛑 Quy trình đã dừng theo yêu cầu.", "red")
    else:
        _emit(log_fn, "\n🎉 Hoàn tất quy trình!", "green")
