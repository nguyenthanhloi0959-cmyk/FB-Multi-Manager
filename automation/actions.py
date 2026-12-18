import random
import re
import time
from typing import Callable, Optional
from playwright.sync_api import Page, TimeoutError as PlaywrightTimeoutError

from automation.selectors import FBSelectors


def _get_selector(sel) -> str:
    """Lấy chuỗi CSS/XPath an toàn từ FBSelectors (hỗ trợ cả dict lẫn str)."""
    if isinstance(sel, dict):
        return sel.get("css") or sel.get("xpath") or next(iter(sel.values()))
    return sel


def spin_text(text: str) -> str:
    """Chọn ngẫu nhiên nội dung theo cú pháp Spintax {a|b|c}."""
    def replacer(match):
        return random.choice(match.group(1).split("|"))

    return re.sub(r"\{([^}]+)\}", replacer, text)


def human_type(
    page: Page,
    selector: str,
    text: str,
    delay_min: int = 30,
    delay_max: int = 100,
):
    """Click vào ô nhập và gõ từng ký tự có độ trễ ngẫu nhiên giống người thật."""
    print(f"-> Đang tìm ô nhập: {selector}...")
    locator = page.locator(selector).first
    locator.wait_for(state="visible", timeout=15000)
    locator.click()
    time.sleep(random.uniform(0.3, 0.7))

    for char in text:
        page.keyboard.type(char, delay=random.randint(delay_min, delay_max))

    print("-> Đã gõ xong.")


def post_to_target(
    page: Page,
    target_url: str,
    content: str,
    log_fn: Optional[Callable[[str], None]] = None,
):
    """Điều hướng tới trang/nhóm đích và đăng bài viết mới."""
    if log_fn:
        log_fn("--- Bắt đầu quy trình Đăng bài mới ---")

    try:
        page.goto(target_url, wait_until="domcontentloaded", timeout=60000)
        time.sleep(random.uniform(3, 5))

        if log_fn:
            log_fn("Đã tải trang thành công. Đang tìm ô tạo bài viết...")

        trigger_sel = _get_selector(FBSelectors.CREATE_POST_TRIGGER)
        trigger = page.locator(trigger_sel).first
        trigger.wait_for(state="visible", timeout=30000)
        trigger.click()
        time.sleep(random.uniform(2, 4))

        post_sel = _get_selector(FBSelectors.POST_TEXTBOX)
        human_type(page, post_sel, content)
        time.sleep(random.uniform(1, 2))

        submit_sel = _get_selector(FBSelectors.POST_SUBMIT_BUTTON)
        try:
            submit_btn = page.locator(submit_sel).first
            submit_btn.wait_for(state="visible", timeout=10000)
            submit_btn.click()
            time.sleep(random.uniform(2, 4))
            if log_fn:
                log_fn("✅ Đăng bài thành công!")
        except PlaywrightTimeoutError:
            if log_fn:
                log_fn("⚠️ Không tìm thấy nút 'Đăng' hoặc hết thời gian chờ.")

    except Exception as e:
        if log_fn:
            log_fn(f"❌ Lỗi khi đăng bài tại {target_url}: {e}")
        print(f"Lỗi khi đăng bài: {e}")


def comment_on_post(
    page: Page,
    target_url: str,
    content: str,
    log_fn: Optional[Callable[[str], None]] = None,
):
    """Điều hướng tới bài viết mục tiêu và gửi bình luận."""
    if log_fn:
        log_fn("--- Bắt đầu quy trình Bình luận ---")

    try:
        page.goto(target_url, wait_until="domcontentloaded", timeout=60000)
        time.sleep(random.uniform(3, 5))

        if log_fn:
            log_fn("Đã tải bài viết thành công. Đang tìm ô bình luận...")

        comment_sel = _get_selector(FBSelectors.COMMENT_TEXTBOX)
        human_type(page, comment_sel, content)
        time.sleep(random.uniform(1, 2))

        submit_sel = _get_selector(FBSelectors.COMMENT_SUBMIT_BUTTON)
        try:
            submit_btn = page.locator(submit_sel).first
            submit_btn.wait_for(state="visible", timeout=5000)
            submit_btn.click()
            time.sleep(random.uniform(1, 2))
            if log_fn:
                log_fn("✅ Bình luận thành công bằng cách click nút.")
        except PlaywrightTimeoutError:
            print("Fallback: Nhấn Enter để gửi bình luận...")
            page.keyboard.press("Enter")
            time.sleep(random.uniform(1, 2))
            if log_fn:
                log_fn("✅ Bình luận thành công bằng cách nhấn Enter.")

    except Exception as e:
        if log_fn:
            log_fn(f"❌ Lỗi khi bình luận tại {target_url}: {e}")
        print(f"Lỗi khi bình luận: {e}")