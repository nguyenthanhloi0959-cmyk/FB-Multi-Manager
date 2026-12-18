# FB Multi-Manager

Ứng dụng desktop (Python, CustomTkinter, SQLite, Playwright) hỗ trợ quản lý hồ sơ trình duyệt, soạn thảo nội dung (Spintax), tùy chọn viết lại nội dung bằng AI cục bộ (`llama-server.exe`) và quản lý kết nối Cloudflare WARP.

## Tải bản Windows

Mở [Releases](https://github.com/nguyenthanhloi0959-cmyk/FB-Multi-Manager/releases) và tải `FB-Multi-Manager-v1.0.0-win64.zip`. Giải nén toàn bộ thư mục rồi chạy `FB-Multi-Manager.exe` bên trong; không chạy riêng file `.exe` khỏi thư mục đã giải nén.

## Yêu cầu môi trường
- Python **3.12** (khuyến nghị).
- Windows 10/11 (khuyến nghị cho `llama-server.exe` và Cloudflare WARP `warp-cli.exe`).

## Cài đặt cơ bản
```bash
uv pip install -r requirements.txt
playwright install chromium
```

Chạy ứng dụng:
```bash
python main.py
```

## Cài đặt AI cục bộ (tùy chọn - dùng `llama.cpp` server)
Ứng dụng **không cần** cài `llama-cpp-python` (tránh lỗi tập lệnh CPU `0xc000001d` trên máy không hỗ trợ AVX-512) và **không cần** cài thêm thư viện Python nào cho phần AI. Thay vào đó, app gọi trực tiếp tiến trình con `llama-server.exe` qua HTTP cục bộ (`127.0.0.1:8787`) bằng `urllib.request`.

1. **Tải runtime `llama.cpp`**:
   - Vào trang phát hành chính thức: https://github.com/ggml-org/llama.cpp/releases
   - Chọn gói phù hợp với máy Windows x64:
     - `llama-bXXXX-bin-win-vulkan-x64.zip` (nếu dùng GPU hỗ trợ Vulkan — khuyến nghị)
     - `llama-bXXXX-bin-win-cpu-x64.zip` (nếu chạy bằng CPU)
   - Giải nén toàn bộ file `.exe` và `.dll` **trực tiếp** vào thư mục `tools/llama/` (không lồng thư mục con), sao cho có:
     - `tools/llama/llama-server.exe` (ưu tiên) hoặc `tools/llama/llama.exe`.

2. **Tải file model GGUF**:
   - Model sử dụng: `Qwen2.5-0.5B-Instruct-GGUF` (bản `Q4_K_M`, khoảng **400–500 MB**).
   - Đặt file tại: `models/qwen2.5-0.5b-instruct-q4_k_m.gguf`.
   - Khi bấm **`✨ Sửa lại bằng AI`** trong app lần đầu mà chưa có model, app sẽ hỏi xác nhận và tự tải file về đúng `models/`.
     
!!Lưu ý nho nhỏ vì là bản đầu tiên nên AI chỉnh sửa vẫn chưa hoàn thiện chỉ thêm vào test bản Beta nên dừng kỳ vọng về nút "sửa bằng AI"

## Cài đặt Cloudflare WARP (tùy chọn)
1. Tải và cài đặt **Cloudflare WARP** từ trang chủ: https://1.1.1.1/
2. Mở ứng dụng Cloudflare WARP ít nhất một lần để hoàn tất đăng ký.
3. App sẽ tự tìm `warp-cli.exe` trong `PATH` hoặc tại `C:\Program Files\Cloudflare\Cloudflare WARP\warp-cli.exe`.
4. Có thể bấm nút **`🔄 Test đổi IP`** ở tab **Đăng bài / Seeding** để kiểm tra kết nối và theo dõi log IP cũ → IP mới.

## Lưu ý bảo mật khi đẩy lên GitHub
`.gitignore` đã được cấu hình để bỏ qua tự động:
- `tools/llama/`
- `models/`, `*.gguf`, `*.part`
- `data/`, `data/profiles/`, `data/data.db`
- `.venv/`, `__pycache__/`, `*.pyc`, `.env`
