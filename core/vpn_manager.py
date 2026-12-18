import os
import shutil
import subprocess
import threading
import time
import urllib.request
from typing import Callable, Optional, Tuple

DEFAULT_WARP_PATHS = [
    r"C:\Program Files\Cloudflare\Cloudflare WARP\warp-cli.exe",
    r"C:\Program Files (x86)\Cloudflare\Cloudflare WARP\warp-cli.exe",
]

IP_ENDPOINTS = [
    "https://api.ipify.org",
    "https://ifconfig.me/ip",
]

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


def _emit(log_fn: Optional[Callable], message: str, color: str = "white"):
    if not log_fn:
        print(message)
        return
    try:
        log_fn(message, color)
    except TypeError:
        log_fn(message)


def _sleep_interruptible(seconds: float, stop_event: Optional[threading.Event] = None) -> bool:
    """Ngủ có thể ngắt bởi stop_event. Trả về True nếu bị hủy."""
    if stop_event is None:
        time.sleep(seconds)
        return False
    remaining = seconds
    while remaining > 0:
        if stop_event.is_set():
            return True
        step = min(0.5, remaining)
        time.sleep(step)
        remaining -= step
    return stop_event.is_set()


class VPNManager:
    """Quản lý VPN tách module (hiện hỗ trợ Cloudflare WARP qua warp-cli)."""

    def __init__(self, provider: str = "warp"):
        self.provider = (provider or "warp").lower().strip()
        self.warp_cli_path = self._find_warp_cli() if self.provider == "warp" else None

    @staticmethod
    def _find_warp_cli() -> Optional[str]:
        found = shutil.which("warp-cli")
        if found:
            return found
        for path in DEFAULT_WARP_PATHS:
            if os.path.isfile(path):
                return path
        return None

    def is_installed(self) -> bool:
        if self.provider == "warp":
            self.warp_cli_path = self._find_warp_cli()
            return bool(self.warp_cli_path)
        return False

    def get_install_hint(self) -> str:
        return (
            "Chưa tìm thấy Cloudflare WARP (warp-cli.exe). "
            "Vui lòng cài đặt Cloudflare WARP từ https://1.1.1.1/ "
            "rồi mở ứng dụng WARP một lần để hoàn tất đăng ký."
        )

    def _run_warp(self, args: list, timeout: int = 15) -> Tuple[bool, str]:
        if not self.is_installed():
            return False, self.get_install_hint()

        try:
            proc = subprocess.run(
                [self.warp_cli_path, *args],
                capture_output=True,
                text=True,
                timeout=timeout,
                creationflags=CREATE_NO_WINDOW,
                encoding="utf-8",
                errors="replace",
            )
            output = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
            return proc.returncode == 0, output
        except subprocess.TimeoutExpired:
            return False, f"Lệnh warp-cli {' '.join(args)} bị quá thời gian ({timeout}s)."
        except Exception as e:
            return False, f"Lỗi khi chạy warp-cli: {e}"

    @staticmethod
    def get_public_ip(timeout: int = 8) -> Optional[str]:
        """Lấy địa chỉ IP công khai hiện tại qua 2 endpoint dự phòng."""
        for url in IP_ENDPOINTS:
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "curl/8.0"})
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    ip = resp.read().decode("utf-8", errors="ignore").strip()
                    if ip and len(ip) <= 64 and " " not in ip:
                        return ip
            except Exception:
                continue
        return None

    def get_status(self) -> dict:
        """Trả về trạng thái hiện tại của VPN."""
        if self.provider != "warp":
            return {
                "installed": False,
                "state": "unsupported",
                "connected": False,
                "message": f"Provider '{self.provider}' chưa được hỗ trợ.",
                "raw": "",
            }

        if not self.is_installed():
            return {
                "installed": False,
                "state": "not_installed",
                "connected": False,
                "message": self.get_install_hint(),
                "raw": "",
            }

        ok, output = self._run_warp(["status"], timeout=15)
        low = output.lower()

        if "registration missing" in low or "not registered" in low or "unable to connect" in low and "register" in low:
            state = "unregistered"
            msg = "WARP chưa được đăng ký. Hãy mở ứng dụng Cloudflare WARP hoặc chạy 'warp-cli registration new'."
        elif "disconnected" in low:
            state = "disconnected"
            msg = "WARP đang ngắt kết nối."
        elif "connecting" in low:
            state = "connecting"
            msg = "WARP đang kết nối..."
        elif "connected" in low:
            state = "connected"
            msg = "WARP đang kết nối."
        elif not ok:
            state = "error"
            msg = output or "Không đọc được trạng thái WARP."
        else:
            state = "unknown"
            msg = output or "Không xác định."

        return {
            "installed": True,
            "state": state,
            "connected": state == "connected",
            "message": msg,
            "raw": output,
        }

    def _wait_for_state(
        self,
        target_states: tuple,
        timeout: float,
        stop_event: Optional[threading.Event] = None,
    ) -> Tuple[bool, dict]:
        deadline = time.monotonic() + timeout
        last_status = self.get_status()
        while time.monotonic() < deadline:
            if stop_event is not None and stop_event.is_set():
                return False, last_status
            last_status = self.get_status()
            if last_status["state"] in target_states:
                return True, last_status
            if _sleep_interruptible(0.75, stop_event):
                return False, last_status
        return False, last_status

    def rotate_ip(
        self,
        log_fn: Optional[Callable] = None,
        stop_event: Optional[threading.Event] = None,
        max_retries: int = 3,
    ) -> Tuple[bool, str, Optional[str], Optional[str]]:
        """Ngắt và kết nối lại WARP để đổi IP.

        Trả về (thanh_cong, thong_bao, old_ip, new_ip).
        """
        if not self.is_installed():
            msg = self.get_install_hint()
            _emit(log_fn, f"   ⚠️ {msg}", "red")
            return False, msg, None, None

        old_ip = self.get_public_ip()
        _emit(log_fn, f"   🌐 IP hiện tại trước khi đổi: {old_ip or 'Không xác định'}", "blue")

        new_ip = None
        for attempt in range(1, max_retries + 1):
            if stop_event is not None and stop_event.is_set():
                return False, "Đã dừng trong quá trình đổi IP.", old_ip, new_ip

            _emit(log_fn, f"   🔄 Đổi IP bằng Cloudflare WARP (lần {attempt}/{max_retries})...", "blue")

            ok_disc, disc_out = self._run_warp(["disconnect"], timeout=15)
            if not ok_disc:
                _emit(log_fn, f"   ⚠️ Lỗi disconnect WARP: {disc_out}", "red")

            disc_ok, disc_status = self._wait_for_state(("disconnected",), timeout=15, stop_event=stop_event)
            if stop_event is not None and stop_event.is_set():
                return False, "Đã dừng trong quá trình đổi IP.", old_ip, new_ip
            if not disc_ok:
                _emit(log_fn, f"   ⚠️ Trạng thái sau disconnect: {disc_status['message']}", "red")

            if _sleep_interruptible(2.5, stop_event):
                return False, "Đã dừng trong quá trình đổi IP.", old_ip, new_ip

            ok_conn, conn_out = self._run_warp(["connect"], timeout=15)
            if not ok_conn:
                _emit(log_fn, f"   ⚠️ Lỗi connect WARP: {conn_out}", "red")

            conn_ok, conn_status = self._wait_for_state(("connected",), timeout=25, stop_event=stop_event)
            if stop_event is not None and stop_event.is_set():
                return False, "Đã dừng trong quá trình đổi IP.", old_ip, new_ip
            if not conn_ok:
                _emit(log_fn, f"   ⚠️ WARP chưa kết nối lại được: {conn_status['message']}", "red")
                continue

            if _sleep_interruptible(2.0, stop_event):
                return False, "Đã dừng trong quá trình đổi IP.", old_ip, new_ip

            new_ip = self.get_public_ip()
            _emit(log_fn, f"   IP cũ: {old_ip or 'N/A'} -> IP mới: {new_ip or 'N/A'}", "blue")

            if new_ip and old_ip and new_ip != old_ip:
                _emit(log_fn, f"   ✅ Đã đổi IP thành công: {old_ip} -> {new_ip}", "green")
                return True, "Đã đổi IP thành công", old_ip, new_ip

            if new_ip and not old_ip:
                _emit(log_fn, f"   ⚠️ Đã kết nối WARP (IP mới: {new_ip}) nhưng không đọc được IP cũ để đối chiếu.", "red")
                return False, "Không đọc được IP cũ để xác nhận đã đổi IP", old_ip, new_ip

            _emit(log_fn, "   ⚠️ IP chưa thay đổi, đang thử lại...", "red")

        msg = "WARP kết nối lại nhưng IP không đổi"
        _emit(log_fn, f"   ❌ {msg} (IP cũ: {old_ip or 'N/A'} -> IP mới: {new_ip or 'N/A'})", "red")
        return False, msg, old_ip, new_ip
