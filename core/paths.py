import sys
from pathlib import Path


def get_base_dir() -> Path:
    """Trả về thư mục gốc của ứng dụng (hỗ trợ cả khi chạy từ source lẫn file .exe PyInstaller)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent
