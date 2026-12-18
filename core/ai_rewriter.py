import atexit
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
from typing import Callable, Optional, Tuple

from core.paths import get_base_dir

MODEL_NAME = "Qwen2.5-0.5B-Instruct (Q4_K_M)"
MODEL_FILENAME = "qwen2.5-0.5b-instruct-q4_k_m.gguf"
MODEL_DIR = str(get_base_dir() / "models")
MODEL_PATH = os.path.join(MODEL_DIR, MODEL_FILENAME)
MODEL_PART_PATH = f"{MODEL_PATH}.part"
MODEL_ESTIMATED_SIZE = "~400–500 MB"
MODEL_URL = (
    "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/"
    "qwen2.5-0.5b-instruct-q4_k_m.gguf"
)

RUNTIME_DIR = str(get_base_dir() / "tools" / "llama")
SERVER_HOST = "127.0.0.1"
SERVER_PORT = 8787
SERVER_URL = f"http://{SERVER_HOST}:{SERVER_PORT}"
HEALTH_URL = f"{SERVER_URL}/health"
CHAT_COMPLETIONS_URL = f"{SERVER_URL}/v1/chat/completions"

RUNTIME_DOWNLOAD_HINT = (
    "Chưa tìm thấy runtime AI cục bộ.\n\n"
    "Đường dẫn đang kiểm tra:\n"
    f"• {os.path.abspath(os.path.join(RUNTIME_DIR, 'llama-server.exe'))}\n"
    f"• {os.path.abspath(os.path.join(RUNTIME_DIR, 'llama.exe'))}\n\n"
    "Hướng dẫn cài đặt:\n"
    "1. Tải bản dựng sẵn từ:\n"
    "   https://github.com/ggml-org/llama.cpp/releases\n"
    "   (Chọn llama-bXXXX-bin-win-vulkan-x64.zip cho GPU Vulkan hoặc bin-win-cpu-x64.zip cho CPU)\n"
    "2. Giải nén toàn bộ file .exe và .dll TRỰC TIẾP vào thư mục (không lồng thư mục con):\n"
    f"   {os.path.abspath(RUNTIME_DIR)}"
)

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0

_server_proc: Optional[subprocess.Popen] = None
_server_lock = threading.Lock()

# System prompt cố định, cực gọn để tận dụng prompt caching của llama-server
_FIXED_SYSTEM_PROMPT = (
    "Bạn là trợ lý viết lại nội dung tiếng Việt tự nhiên cho Facebook. "
    "Giữ đúng ý chính, giữ nguyên emoji/hashtag/link URL. "
    "Chỉ trả về duy nhất câu đã viết lại bằng tiếng Việt, không giải thích.\n"
    "Ví dụ:\n"
    "Gốc: Sản phẩm dùng rất thích, giao nhanh!\n"
    "Viết lại: Mình dùng thấy ưng lắm luôn, ship cũng nhanh nữa!"
)

_CHINESE_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")
_PREFIX_STRIP_RE = re.compile(
    r"^\s*(?:"
    r"dưới đây là[^:\n]*:|"
    r"đây là[^:\n]*:|"
    r"bản viết lại[^:\n]*:|"
    r"nội dung viết lại[^:\n]*:|"
    r"câu viết lại[^:\n]*:|"
    r"kết quả[^:\n]*:|"
    r"viết lại[^:\n]*:|"
    r"rewritten[^:\n]*:|"
    r"here(?:'s| is)[^:\n]*:"
    r")\s*",
    re.IGNORECASE,
)


def _find_runtime() -> Tuple[Optional[str], str]:
    """Tìm llama-server.exe (ưu tiên) hoặc llama.exe trong tools/llama/."""
    if not os.path.isdir(RUNTIME_DIR):
        return None, ""

    direct_server = os.path.join(RUNTIME_DIR, "llama-server.exe")
    if os.path.isfile(direct_server):
        return os.path.abspath(direct_server), "server"

    direct_cli = os.path.join(RUNTIME_DIR, "llama.exe")
    if os.path.isfile(direct_cli):
        return os.path.abspath(direct_cli), "llama_cli"

    # Tìm đệ quy phòng khi người dùng giải nén còn thư mục con
    fallback_cli = None
    for root, _, files in os.walk(RUNTIME_DIR):
        lower_map = {f.lower(): f for f in files}
        if "llama-server.exe" in lower_map:
            return os.path.abspath(os.path.join(root, lower_map["llama-server.exe"])), "server"
        if fallback_cli is None and "llama.exe" in lower_map:
            fallback_cli = os.path.abspath(os.path.join(root, lower_map["llama.exe"]))

    if fallback_cli:
        return fallback_cli, "llama_cli"

    return None, ""


def is_runtime_installed() -> bool:
    """Kiểm tra file thực thi llama-server.exe / llama.exe đã có trong tools/llama/ chưa."""
    path, _ = _find_runtime()
    return path is not None


def is_library_installed() -> bool:
    """Alias tương thích ngược cho runner.py / các module cũ."""
    return is_runtime_installed()


def is_model_installed() -> bool:
    """Kiểm tra file model GGUF đã tồn tại và có dung lượng hợp lệ chưa."""
    if not os.path.isfile(MODEL_PATH):
        return False
    try:
        return os.path.getsize(MODEL_PATH) > 10 * 1024 * 1024  # > 10 MB
    except OSError:
        return False


def _format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 ** 2:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 ** 2):.1f} MB"


def get_model_info() -> dict:
    """Trả về thông tin chi tiết về runtime llama.cpp và model AI cục bộ."""
    runtime_path, runtime_mode = _find_runtime()
    installed = is_model_installed()
    actual_bytes = 0
    actual_size_str = None
    if installed:
        try:
            actual_bytes = os.path.getsize(MODEL_PATH)
            actual_size_str = _format_size(actual_bytes)
        except OSError:
            pass

    return {
        "name": MODEL_NAME,
        "filename": MODEL_FILENAME,
        "path": os.path.abspath(MODEL_PATH),
        "dir": os.path.abspath(MODEL_DIR),
        "url": MODEL_URL,
        "estimated_size": MODEL_ESTIMATED_SIZE,
        "actual_size_bytes": actual_bytes,
        "actual_size": actual_size_str,
        "runtime_installed": runtime_path is not None,
        "library_installed": runtime_path is not None,
        "runtime_path": runtime_path,
        "runtime_mode": runtime_mode,
        "runtime_dir": os.path.abspath(RUNTIME_DIR),
        "model_installed": installed,
        "server_url": SERVER_URL,
        "install_hint": RUNTIME_DOWNLOAD_HINT,
    }


def _cleanup_part_file():
    if os.path.exists(MODEL_PART_PATH):
        try:
            os.remove(MODEL_PART_PATH)
        except OSError:
            pass


def download_model(
    progress_cb: Optional[Callable[[int, int, float], None]] = None,
    stop_event: Optional[threading.Event] = None,
    timeout: int = 30,
) -> Tuple[bool, str]:
    """Tải model Qwen2.5-0.5B-Instruct Q4_K_M theo chunk 64KB vào file .part an toàn."""
    os.makedirs(MODEL_DIR, exist_ok=True)
    _cleanup_part_file()

    req = urllib.request.Request(
        MODEL_URL,
        headers={"User-Agent": "FB-Multi-Manager/1.0"},
    )
    chunk_size = 64 * 1024
    downloaded = 0
    total_bytes = 0

    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            status = getattr(response, "status", 200)
            if status != 200:
                return False, f"Máy chủ trả về mã HTTP {status}."

            content_length = response.headers.get("Content-Length")
            if content_length and content_length.isdigit():
                total_bytes = int(content_length)

            with open(MODEL_PART_PATH, "wb") as f:
                while True:
                    if stop_event is not None and stop_event.is_set():
                        _cleanup_part_file()
                        return False, "Đã hủy tải model."

                    chunk = response.read(chunk_size)
                    if not chunk:
                        break

                    f.write(chunk)
                    downloaded += len(chunk)

                    if progress_cb:
                        percent = (downloaded / total_bytes * 100.0) if total_bytes > 0 else 0.0
                        progress_cb(downloaded, total_bytes, min(percent, 100.0))

        if downloaded <= 0:
            _cleanup_part_file()
            return False, "File tải về rỗng."

        if total_bytes > 0 and downloaded < total_bytes:
            _cleanup_part_file()
            return False, f"Tải chưa đầy đủ ({_format_size(downloaded)} / {_format_size(total_bytes)})."

        if os.path.exists(MODEL_PATH):
            os.remove(MODEL_PATH)
        os.replace(MODEL_PART_PATH, MODEL_PATH)

        return True, f"Đã tải xong model ({_format_size(downloaded)}) vào {MODEL_PATH}."

    except urllib.error.HTTPError as e:
        _cleanup_part_file()
        return False, f"Lỗi HTTP khi tải model: {e.code} {e.reason}"
    except urllib.error.URLError as e:
        _cleanup_part_file()
        return False, f"Lỗi mạng khi tải model: {e.reason}"
    except Exception as e:
        _cleanup_part_file()
        return False, f"Lỗi khi tải model: {e}"


def install_model_from_file(src_path: str) -> Tuple[bool, str]:
    """Sao chép file .gguf có sẵn trên máy vào thư mục models/."""
    if not src_path or not os.path.isfile(src_path):
        return False, "Không tìm thấy file model đã chọn."
    if not src_path.lower().endswith(".gguf"):
        return False, "File không đúng định dạng .gguf."

    os.makedirs(MODEL_DIR, exist_ok=True)
    target_abs = os.path.abspath(MODEL_PATH)
    src_abs = os.path.abspath(src_path)

    try:
        if src_abs == target_abs:
            return True, f"Model đã sẵn sàng tại {MODEL_PATH}."

        stop_server()
        shutil.copy2(src_abs, MODEL_PART_PATH)
        if os.path.exists(MODEL_PATH):
            os.remove(MODEL_PATH)
        os.replace(MODEL_PART_PATH, MODEL_PATH)
        size_str = _format_size(os.path.getsize(MODEL_PATH))
        return True, f"Đã nhập model ({size_str}) vào {MODEL_PATH}."
    except Exception as e:
        _cleanup_part_file()
        return False, f"Lỗi khi sao chép file model: {e}"


def _is_server_healthy(timeout: float = 1.5) -> bool:
    try:
        req = urllib.request.Request(HEALTH_URL, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return getattr(resp, "status", 0) == 200
    except Exception:
        return False


def stop_server():
    """Đóng sạch tiến trình con llama-server.exe (và cả cây tiến trình con trên Windows)."""
    global _server_proc
    with _server_lock:
        proc = _server_proc
        _server_proc = None

    if proc is None:
        return

    try:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                if os.name == "nt":
                    subprocess.run(
                        ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                        capture_output=True,
                        creationflags=CREATE_NO_WINDOW,
                        timeout=5,
                    )
                else:
                    proc.kill()
                try:
                    proc.wait(timeout=2)
                except Exception:
                    pass
    except Exception:
        pass


atexit.register(stop_server)


def _start_server_attempt(cmd: list, cwd: Optional[str], wait_timeout: float = 20.0) -> Tuple[bool, str]:
    global _server_proc
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            creationflags=CREATE_NO_WINDOW,
            cwd=cwd,
        )
    except Exception as e:
        return False, f"Không thể khởi chạy llama-server: {e}"

    _server_proc = proc
    deadline = time.monotonic() + wait_timeout

    while time.monotonic() < deadline:
        exit_code = proc.poll()
        if exit_code is not None:
            stderr_text = ""
            try:
                if proc.stderr:
                    stderr_text = proc.stderr.read().decode("utf-8", errors="replace").strip()
            except Exception:
                pass
            _server_proc = None
            snippet = stderr_text[-300:] if stderr_text else f"exit code {exit_code}"
            return False, f"llama-server thoát sớm ({snippet})"

        if _is_server_healthy(timeout=1.0):
            return True, "OK"

        time.sleep(0.4)

    # Quá thời gian chờ -> dừng tiến trình treo
    try:
        proc.terminate()
        proc.wait(timeout=3)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
    _server_proc = None
    return False, f"llama-server không phản hồi sau {int(wait_timeout)}s."


def _ensure_server_running() -> Tuple[bool, str]:
    """Đảm bảo llama-server đang chạy cục bộ; thử -ngl all trước, fallback -ngl 0 -t 6."""
    if _is_server_healthy(timeout=1.0):
        return True, "OK"

    runtime_path, runtime_mode = _find_runtime()
    if not runtime_path:
        return False, RUNTIME_DOWNLOAD_HINT

    if not is_model_installed():
        return False, f"Chưa tìm thấy file model tại {MODEL_PATH}."

    with _server_lock:
        if _is_server_healthy(timeout=1.0):
            return True, "OK"

        base_cmd = [runtime_path] if runtime_mode == "server" else [runtime_path, "serve"]
        model_abs = os.path.abspath(MODEL_PATH)
        cwd = os.path.dirname(runtime_path) or None

        # Lần 1: ưu tiên GPU/Vulkan (-ngl all)
        gpu_cmd = base_cmd + [
            "-m", model_abs,
            "-c", "512",
            "-ngl", "all",
            "--host", SERVER_HOST,
            "--port", str(SERVER_PORT),
        ]
        ok, err_gpu = _start_server_attempt(gpu_cmd, cwd=cwd, wait_timeout=18.0)
        if ok:
            return True, "OK"

        # Lần 2: fallback an toàn sang CPU (-ngl 0 -t 6)
        cpu_cmd = base_cmd + [
            "-m", model_abs,
            "-c", "512",
            "-ngl", "0",
            "-t", "6",
            "--host", SERVER_HOST,
            "--port", str(SERVER_PORT),
        ]
        ok_cpu, err_cpu = _start_server_attempt(cpu_cmd, cwd=cwd, wait_timeout=22.0)
        if ok_cpu:
            return True, "OK"

        return False, f"Không khởi động được llama-server. GPU: {err_gpu} | CPU: {err_cpu}"


def _clean_output(raw_text: str, fallback_text: str) -> Tuple[str, bool, str]:
    """Lọc đầu ra từ LLM để đảm bảo an toàn khi đăng lên Facebook."""
    if not raw_text:
        return fallback_text, False, "AI trả về kết quả rỗng."

    cleaned = raw_text.strip()

    for _ in range(2):
        new_cleaned = _PREFIX_STRIP_RE.sub("", cleaned).strip()
        if new_cleaned == cleaned:
            break
        cleaned = new_cleaned

    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in ('"', "'", "“", "”"):
        cleaned = cleaned[1:-1].strip()
    if cleaned.startswith("“") and cleaned.endswith("”"):
        cleaned = cleaned[1:-1].strip()

    cleaned = re.split(
        r"\n+\s*(?:lưu ý|ghi chú|note)\s*:",
        cleaned,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0].strip()

    if not cleaned:
        return fallback_text, False, "Kết quả sau khi lọc bị rỗng."

    if _CHINESE_CHAR_RE.search(cleaned):
        return fallback_text, False, "Kết quả bị lẫn ký tự tiếng Trung."

    orig_len = max(1, len(fallback_text.strip()))
    min_allowed = max(3, int(orig_len * 0.25))
    max_allowed = max(60, orig_len * 3)

    if len(cleaned) < min_allowed:
        return fallback_text, False, "Kết quả quá ngắn bất thường."

    if len(cleaned) > max_allowed:
        return fallback_text, False, "Kết quả dài hơn 3 lần bản gốc."

    return cleaned, True, "OK"


def rewrite_text(text: str, action_type: str = "Comment seeding") -> Tuple[str, bool, str]:
    """Viết lại nội dung Facebook qua HTTP cục bộ llama-server.exe.

    Trả về tuple (ket_qua, thanh_cong, thong_bao).
    Nếu thất bại luôn fallback về `text` gốc để an toàn.
    """
    original = (text or "").strip()
    if not original:
        return original, False, "Nội dung trống."

    if not is_runtime_installed():
        return original, False, RUNTIME_DOWNLOAD_HINT

    if not is_model_installed():
        return original, False, f"Chưa có file model tại {MODEL_PATH}."

    ready, err_msg = _ensure_server_running()
    if not ready:
        return original, False, f"Lỗi AI server: {err_msg}"

    max_tokens = max(64, min(128, int(len(original) * 1.2) + 32))
    payload = {
        "messages": [
            {"role": "system", "content": _FIXED_SYSTEM_PROMPT},
            {"role": "user", "content": original},
        ],
        "temperature": 0.65,
        "repeat_penalty": 1.15,
        "max_tokens": max_tokens,
        "stream": False,
    }

    try:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            CHAT_COMPLETIONS_URL,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = json.loads(resp.read().decode("utf-8", errors="replace"))

        raw_content = (
            body.get("choices", [{}])[0]
            .get("message", {})
            .get("content", "")
        )
        cleaned, ok, reason = _clean_output(raw_content, original)
        if not ok:
            return original, False, f"Giữ nguyên bản gốc ({reason})"
        return cleaned, True, "Đã viết lại nội dung bằng AI."
    except urllib.error.URLError as e:
        return original, False, f"Lỗi kết nối llama-server: {e.reason}"
    except Exception as e:
        return original, False, f"Lỗi AI cục bộ: {e}"
