from playwright.sync_api import expect

# =============================================================================
# Facebook Web Selectors (Resilient)
# Designed to support both Vietnamese and English UI labels/roles.
# These selectors should be updated if Facebook changes its structure.
# =============================================================================

class FBSelectors:
    """Container for resilient selectors used across the application."""

    # --- Post Creation Selectors ---
    CREATE_POST_TRIGGER = {
        "css": (
            "[role='button']:has-text('Bạn đang nghĩ gì'), "
            "[role='button']:has-text('Bạn viết gì đi'), "
            "[role='button']:has-text('Write something'), "
            "[role='button']:has-text(\"What's on your mind\"), "
            "[role='button'][aria-label*='Tạo bài viết' i], "
            "[role='button'][aria-label*='Create a post' i]"
        ),
        "xpath": (
            "//div[@role='button' and ("
            "contains(., 'Bạn đang nghĩ gì') or "
            "contains(., 'Bạn viết gì đi') or "
            "contains(., \"What's on your mind\") or "
            "contains(., 'Write something') or "
            "contains(@aria-label, 'Tạo bài viết') or "
            "contains(@aria-label, 'Create a post')"
            ")]"
        ),
    }

    POST_TEXTBOX = {
        # Ưu tiên ô nhập nằm trong hộp thoại tạo bài viết (role='dialog')
        "css": (
            "div[role='dialog'] div[role='textbox'][contenteditable='true'], "
            "div[role='textbox'][contenteditable='true']"
        ),
        "xpath": "//div[@role='dialog']//div[@role='textbox' and @contenteditable='true']",
    }

    POST_SUBMIT_BUTTON = {
        # Nút Đăng / Post trên Facebook web thường là div[role='button']
        "css": (
            "div[role='dialog'] [role='button'][aria-label='Đăng'], "
            "div[role='dialog'] [role='button'][aria-label='Post'], "
            "[role='button'][aria-label='Đăng'], "
            "[role='button'][aria-label='Post'], "
            "button:has-text('Đăng'), button:has-text('Post')"
        ),
        "xpath": "//div[@role='dialog']//*[@role='button' and (@aria-label='Đăng' or @aria-label='Post')]",
    }

    # --- Commenting Selectors ---
    COMMENT_TEXTBOX = {
        # Targets the editable comment input box (Vietnamese & English).
        "css": (
            "div[role='textbox'][contenteditable='true'][aria-label*='bình luận' i], "
            "div[role='textbox'][contenteditable='true'][aria-label*='comment' i], "
            "div[contenteditable='true'][role='textbox']"
        ),
        "xpath": (
            "//div[@role='textbox' and @contenteditable='true' and ("
            "contains(@aria-label, 'bình luận') or "
            "contains(@aria-label, 'Bình luận') or "
            "contains(@aria-label, 'comment') or "
            "contains(@aria-label, 'Comment')"
            ")]"
        ),
    }
    COMMENT_BOX = COMMENT_TEXTBOX  # Giữ tương thích ngược nếu code khác gọi COMMENT_BOX

    COMMENT_SUBMIT_BUTTON = {
        # Usually handled by Enter key, but provides a fallback selector.
        "css": (
            "[role='button'][aria-label*='Bình luận' i], "
            "[role='button'][aria-label*='Comment' i], "
            "[role='button'][aria-label*='Gửi' i], "
            "[role='button'][aria-label*='Send' i], "
            "button:has-text('Gửi'), button:has-text('Send')"
        ),
        "xpath": (
            "//*[@role='button' and ("
            "contains(@aria-label, 'Gửi bình luận') or "
            "contains(@aria-label, 'Comment') or "
            "contains(@aria-label, 'Send')"
            ")]"
        ),
    }

# Example usage (for testing/reference):
# playwright.sync_api.expect(page.locator(FBSelectors.POST_TEXTBOX['css'])).to_be_visible()