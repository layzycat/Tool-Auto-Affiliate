# Affvid — Giai đoạn 1: Bản thử video avatar Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Từ 1 sản phẩm nhập tay, tạo ra các video hoàn chỉnh 9:16 cho mọi tổ hợp
(2 dịch vụ giọng × 2 dịch vụ avatar), kèm báo cáo chi phí mỗi video so với trần
1.000.000 đ/tháng, để chủ dự án chọn dịch vụ.

**Architecture:** Gói Python `affvid` với các adapter tách rời theo giao diện chung
(giọng đọc, avatar nhép miệng), một bộ ghép video dùng FFmpeg, và một sổ chi phí.
Lệnh `python -m affvid.prototype` chạy ma trận tổ hợp và ghi báo cáo. Các phần lõi
(models, costs, script_writer, tts, lipsync, compose) được giai đoạn sau dùng lại.

**Tech Stack:** Python 3.12, `uv` để quản lý môi trường, `anthropic` SDK, `httpx`,
`pydantic` v2, `python-dotenv`, `pytest` + `respx` (giả lập HTTP), FFmpeg (Homebrew).

**Spec:** `docs/superpowers/specs/2026-11-16-affiliate-video-tool-design.md`

## Global Constraints

- Toàn bộ kịch bản, giọng đọc, phụ đề bằng **tiếng Việt**.
- Video **9:16, 1080×1920**, dài **20–40 giây**.
- Avatar chỉ xuất hiện **5–8 giây đầu** (câu mở đầu) và **3–5 giây cuối** (kêu gọi).
  Phần giữa là ảnh sản phẩm có chuyển động (zoom/lia) + giọng đọc.
- **Không cào web Shopee.** Bản thử dùng chế độ nhập tay: file `product.json` + thư
  mục ảnh do chủ dự án cung cấp.
- Trần chi phí: **1.000.000 đ/tháng**. Ngưỡng đạt về chi phí: ≤ **16.600 đ/video**
  (đủ 2 video/ngày × 30 ngày). Báo cáo thêm mức lý tưởng **8.000–11.000 đ/video**.
- Máy Apple M4, không GPU NVIDIA: avatar **chỉ dùng API trả phí**.
- API key chỉ nằm trong file `.env` (không commit). `.env.example` liệt kê tên biến.
- Model Claude: `claude-sonnet-5-5` cho kịch bản (câu mở đầu quan trọng nhất).
  Người làm Task 2 nạp skill `claude-api` trước khi viết code gọi API.
- Tên biến API và endpoint của từng dịch vụ: người làm **đọc tài liệu API hiện hành**
  của dịch vụ đó trước khi viết adapter. Kế hoạch chỉ chốt giao diện, không chốt endpoint.

## Review Focus

1. **Dấu tiếng Việt trong phụ đề và chữ tiêu đề** (ví dụ "Máy xay sinh tố siêu rẻ ở đây"):
   phải hiển thị đúng dấu, không ra ô vuông. Test ở Task 5.
2. **Giá và số trong lời đọc** (ví dụ "199.000đ", "12%"): giọng đọc phải đọc thành chữ
   ("một trăm chín mươi chín nghìn đồng"). Kịch bản phải viết số bằng chữ. Test ở Task 2.
3. **Ảnh sản phẩm khác tỉ lệ hoặc định dạng** (ngang, vuông, `.webp`, ảnh nhỏ 500px):
   phải lấp khung 9:16, không méo, không viền đen. Test ở Task 5.
4. **Một dịch vụ lỗi giữa chừng** (hết hạn mức, timeout): các tổ hợp khác vẫn chạy
   tiếp, lỗi được ghi vào báo cáo. Test ở Task 6.
5. **Tên sản phẩm dài** (hơn 80 ký tự): chữ tiêu đề phải tự xuống dòng hoặc rút gọn,
   không tràn khỏi khung. Test ở Task 5.

---

## File Structure

Dự án nằm ở gốc thư mục làm việc. `uv init --package` tạo bố cục `src/`, nên mọi đường
dẫn `affvid/...` dưới đây nghĩa là `src/affvid/...`.

```
affvid/
  pyproject.toml
  .env.example
  .gitignore                 # .env, output/, .venv/
  affvid/
    __init__.py
    config.py                # Settings: đọc .env
    models.py                # Product, Script, AudioClip, VideoClip, CostEntry
    costs.py                 # CostLedger: ghi/tổng hợp chi phí
    media.py                 # probe_duration, probe_size (ffprobe)
    script_writer.py         # write_script(): gọi Claude
    tts/
      __init__.py            # get_tts(name) -> TTSProvider
      base.py                # Protocol TTSProvider
      fpt.py                 # FPT.AI TTS
      elevenlabs.py          # ElevenLabs TTS
    lipsync/
      __init__.py            # get_lipsync(name) -> LipsyncProvider
      base.py                # Protocol LipsyncProvider
      fal.py                 # model nhép miệng trên fal.ai
      heygen.py              # HeyGen API (ảnh + audio -> video)
    compose.py               # compose_video(): FFmpeg
    prototype.py             # CLI chạy ma trận + báo cáo
  assets/
    fonts/BeVietnamPro-Bold.ttf   # font hỗ trợ tiếng Việt (OFL)
  samples/product-demo/      # product.json + images/ mẫu để test
  tests/
```

---

### Task 1: Khung dự án, cấu hình, models, sổ chi phí

**Files:**
- Create: `pyproject.toml`, `.env.example`, `.gitignore`, `affvid/__init__.py`,
  `affvid/config.py`, `affvid/models.py`, `affvid/costs.py`, `affvid/media.py`
- Test: `tests/test_models.py`, `tests/test_costs.py`

**Interfaces:**
- Produces:
  - `Settings` (pydantic-settings hoặc dataclass) với các trường:
    `anthropic_api_key, fpt_api_key, elevenlabs_api_key, fal_api_key, heygen_api_key: str | None`,
    `usd_to_vnd: float = 26000`, `monthly_budget_vnd: int = 1_000_000`,
    `output_dir: Path = Path("output")`. Hàm `load_settings() -> Settings`.
  - `Product(name: str, price_vnd: int, commission_pct: float, highlights: list[str], affiliate_url: str, images: list[Path])`
    và `Product.from_dir(path: Path) -> Product` (đọc `product.json`, ảnh trong `images/`
    theo thứ tự tên file; đường dẫn ảnh là tuyệt đối).
  - `Script(hook: str, body: str, cta: str, hook_style: str, title_text: str)`.
  - `AudioClip(path: Path, duration_s: float)`; `VideoClip(path: Path, duration_s: float)`.
  - `CostEntry(run_id: str, item: str, provider: str, units: float, unit: str, usd: float)`.
  - `CostLedger(path: Path)` với `add(entry: CostEntry) -> None`,
    `total_vnd(run_id: str, item: str | None = None, *, usd_to_vnd: float) -> int`
    (làm tròn số nguyên gần nhất), ghi dạng JSON Lines.
  - `affvid/media.py`: `probe_duration(path: Path) -> float`, `probe_size(path: Path) -> tuple[int, int]`
    (gọi `ffprobe`). Task 3–6 dùng lại.

- [ ] **Step 1: Init repo và môi trường**

```bash
git init && uv init --package --name affvid --python 3.12 .
uv add anthropic httpx pydantic pydantic-settings python-dotenv
uv add --dev pytest respx
brew install ffmpeg
```

- [ ] **Step 2: Viết test thất bại**

```python
# tests/test_models.py
def test_product_from_dir_reads_json_and_sorted_images(tmp_path):
    (tmp_path / "images").mkdir()
    for n in ["2.jpg", "1.webp"]:
        (tmp_path / "images" / n).write_bytes(b"x")
    (tmp_path / "product.json").write_text(json.dumps({
        "name": "Máy xay sinh tố mini", "price_vnd": 199000, "commission_pct": 12.0,
        "highlights": ["Pin sạc USB"], "affiliate_url": "https://s.shopee.vn/abc"}))
    p = Product.from_dir(tmp_path)
    assert p.price_vnd == 199000
    assert [i.name for i in p.images] == ["1.webp", "2.jpg"]
    assert all(i.is_absolute() for i in p.images)

def test_product_from_dir_without_images_raises(tmp_path): ...  # ValueError "không có ảnh"

# tests/test_costs.py
def test_ledger_totals_in_vnd(tmp_path):
    led = CostLedger(tmp_path / "costs.jsonl")
    led.add(CostEntry("r1", "fpt+fal", "fal", 8, "s", 0.40))
    led.add(CostEntry("r1", "fpt+fal", "fpt", 300, "chars", 0.01))
    led.add(CostEntry("r1", "eleven+fal", "fal", 8, "s", 0.40))
    assert led.total_vnd("r1", "fpt+fal", usd_to_vnd=26000) == 10660
    assert led.total_vnd("r1", usd_to_vnd=26000) == 21060
```


- [ ] **Step 3: Chạy test, xác nhận FAIL** — `uv run pytest tests -v` → lỗi import.
- [ ] **Step 4: Viết code** trong các file trên cho test qua.
- [ ] **Step 5: Chạy test, xác nhận PASS** — `uv run pytest tests -v`.
- [ ] **Step 6: Tạo `samples/product-demo/`** (product.json như test, 4 ảnh mẫu tự tạo
  bằng FFmpeg với các tỉ lệ 1000×1000, 1600×900, 500×700, 1 file `.webp`) và tải font
  Be Vietnam Pro Bold (Google Fonts, OFL) vào `assets/fonts/`.
- [ ] **Step 7: Commit** — `git add -A && git commit -m "feat: project skeleton, models, cost ledger"`

---

### Task 2: Viết kịch bản bằng Claude

**Files:**
- Create: `affvid/script_writer.py`
- Test: `tests/test_script_writer.py`

**Interfaces:**
- Consumes: `Product`, `Script`, `CostEntry`, `CostLedger` (Task 1).
- Produces: `write_script(product: Product, hook_style: str, client: anthropic.Anthropic, ledger: CostLedger, run_id: str) -> Script`.
  `HOOK_STYLES = ["gia_soc", "van_de_giai_phap", "so_sanh"]`.

Yêu cầu prompt (chốt từ thiết kế):
- Giọng người trẻ "săn deal", tự nhiên, xưng "mình", gọi người xem "mọi người".
- `hook`: đọc trong 5–8 giây (≈ 15–25 từ). `cta`: 3–5 giây (≈ 8–15 từ), nhắc
  "link ở bình luận" (Facebook). `body`: phần còn lại, tổng video 20–40 giây
  (tổng ≈ 60–110 từ).
- **Mọi con số viết bằng chữ** trong hook/body/cta. `title_text` ≤ 40 ký tự, được dùng số.
- Không hứa hẹn sai sự thật, chỉ dùng thông tin trong `product`.
- Trả JSON đúng 5 trường của `Script` (dùng structured output / tool use theo skill `claude-api`).
- Ghi chi phí vào ledger theo token in/out thực tế (`item="script"`).

- [ ] **Step 1: Viết test thất bại** (dùng client giả trả JSON cố định)

```python
def test_write_script_parses_json_and_logs_cost(fake_client, demo_product, tmp_path): ...
    # assert isinstance(s, Script); s.hook_style == "gia_soc"; ledger có 1 entry item="script"

def test_rejects_digits_in_spoken_parts(fake_client_with_digits, demo_product, tmp_path):
    # client giả trả hook "chỉ 199.000đ" -> write_script gọi lại tối đa 1 lần;
    # nếu vẫn có chữ số -> raise ScriptError("có chữ số trong lời đọc")

def test_unknown_hook_style_raises(...): ...  # ValueError
```

- [ ] **Step 2: Chạy, xác nhận FAIL** — `uv run pytest tests/test_script_writer.py -v`
- [ ] **Step 3: Viết `write_script`** (kiểm tra chữ số bằng regex `\d` trên hook/body/cta).
- [ ] **Step 4: Chạy, xác nhận PASS.**
- [ ] **Step 5: Chạy thật 1 lần** với `samples/product-demo` và key thật, in kịch bản ra
  màn hình; đọc lại xem có tự nhiên không. Kết quả: 1 `Script` hợp lệ, không có chữ số.
- [ ] **Step 6: Commit** — `git commit -am "feat: Claude script writer"`

---

### Task 3: Giọng đọc tiếng Việt (2 dịch vụ)

**Files:**
- Create: `affvid/tts/{__init__,base,fpt,elevenlabs}.py`
- Test: `tests/test_tts.py`

**Interfaces:**
- Consumes: `AudioClip`, `CostEntry`, `CostLedger`, `Settings`.
- Produces:
  - `class TTSProvider(Protocol): name: str; def synthesize(self, text: str, out_path: Path, ledger: CostLedger, run_id: str, item: str) -> AudioClip`
  - `get_tts(name: Literal["fpt", "elevenlabs"], settings: Settings) -> TTSProvider`
  - Đầu ra luôn là `.mp3` 44.1 kHz mono; `duration_s` đo bằng `probe_duration` (Task 1).
  - `class ProviderError(Exception)` đặt ở `affvid/tts/base.py`; Task 4 và 6 dùng lại.

Chọn giọng: FPT.AI một giọng nữ hoặc nam miền Bắc trẻ. ElevenLabs model đa ngôn ngữ mới nhất
có hỗ trợ tiếng Việt. Ghi id giọng vào hằng số đầu file. Chi phí tính theo số ký tự
và bảng giá hiện hành (hằng số `USD_PER_1K_CHARS` đầu file, ghi nguồn giá trong comment).

- [ ] **Step 1: Viết test thất bại** với `respx` giả lập HTTP cho mỗi adapter:
  gửi đúng text, lưu file audio, ghi 1 `CostEntry` với `units == len(text)`, `unit == "chars"`;
  HTTP 4xx/5xx → raise `ProviderError` có tên dịch vụ trong thông báo;
  `get_tts("fpt", settings_without_key)` → raise `ProviderError("thiếu FPT_API_KEY")`.
- [ ] **Step 2: Chạy, xác nhận FAIL.**
- [ ] **Step 3: Viết 2 adapter** theo tài liệu API hiện hành (FPT.AI trả URL file bất đồng
  bộ thì poll tối đa 60 giây). `ProviderError` đặt trong `affvid/tts/base.py`.
- [ ] **Step 4: Chạy, xác nhận PASS.**
- [ ] **Step 5: Chạy thật** cả 2 dịch vụ với câu "Một trăm chín mươi chín nghìn đồng mà xịn
  vậy đó mọi người", nghe lại, xác nhận đọc đúng dấu.
- [ ] **Step 6: Commit** — `git commit -am "feat: Vietnamese TTS adapters"`

---

### Task 4: Avatar nhép miệng (2 dịch vụ) + gương mặt kênh

**Files:**
- Create: `affvid/lipsync/{__init__,base,fal,heygen}.py`, `assets/avatar_face.png`
- Test: `tests/test_lipsync.py`

**Interfaces:**
- Consumes: `VideoClip`, `CostEntry`, `CostLedger`, `Settings`, `ProviderError`, `probe_duration`.
- Produces:
  - `class LipsyncProvider(Protocol): name: str; def animate(self, face: Path, audio: Path, out_path: Path, ledger: CostLedger, run_id: str, item: str) -> VideoClip`
  - `get_lipsync(name: Literal["fal", "heygen"], settings: Settings) -> LipsyncProvider`
  - Đầu ra `.mp4` dọc, có tiếng từ chính file `audio` truyền vào (không dùng giọng của dịch vụ).

- [ ] **Step 1: Tạo gương mặt kênh** `assets/avatar_face.png`: ảnh chân dung dọc của một
  người trẻ Việt Nam hư cấu, nhìn thẳng, ánh sáng đều, nền đơn giản, tạo bằng model sinh
  ảnh trên fal.ai. Chủ dự án xem và chọn 1 trong 3–4 ảnh trước khi đi tiếp.
- [ ] **Step 2: Viết test thất bại** (`respx`): mỗi adapter upload ảnh + audio, poll job đến
  khi xong (timeout 300 giây → `ProviderError("quá thời gian")`), tải video về, ghi
  `CostEntry` theo giây video (`unit == "s"`); job trả trạng thái lỗi → `ProviderError`.
- [ ] **Step 3: Chạy, xác nhận FAIL.**
- [ ] **Step 4: Viết 2 adapter.** Với fal.ai chọn model nhép miệng nhận ảnh + audio có chất
  lượng tốt nhất hiện tại. Với HeyGen dùng tính năng tạo avatar từ ảnh + audio upload.
- [ ] **Step 5: Chạy, xác nhận PASS.**
- [ ] **Step 6: Chạy thật** mỗi dịch vụ với 1 câu hook ~6 giây từ Task 3. Kết quả: 2 file mp4.
- [ ] **Step 7: Commit** — `git commit -am "feat: lipsync adapters and channel face"`

---

### Task 5: Ghép video bằng FFmpeg

**Files:**
- Create: `affvid/compose.py`
- Test: `tests/test_compose.py`

**Interfaces:**
- Consumes: `Script`, `Product`, `AudioClip`, `VideoClip`, `probe_duration`.
- Produces: `compose_video(script: Script, intro: VideoClip, body_audio: AudioClip, outro: VideoClip, images: list[Path], out_path: Path, font: Path) -> VideoClip`

Bố cục (từ thiết kế):
- Toàn khung 1080×1920, 30 fps, H.264 + AAC.
- **Intro:** video avatar, crop/scale lấp khung; chữ `title_text` to ở 1/4 trên.
- **Body:** ảnh sản phẩm chia đều thời lượng `body_audio`, mỗi ảnh có hiệu ứng zoom chậm
  (`zoompan`). Ảnh không phải 9:16 thì đặt trên nền là chính ảnh đó phóng to + làm mờ
  (không viền đen, không méo).
- **Outro:** video avatar.
- **Phụ đề:** chia mỗi phần (hook/body/cta) thành câu, thời gian mỗi câu tỉ lệ theo số ký
  tự trong thời lượng phần đó; xuất `.ass` với font truyền vào, chữ trắng viền đen, ở 1/3
  dưới, tối đa 2 dòng, ~22 ký tự/dòng.
- `title_text` dài hơn 22 ký tự thì xuống dòng; tối đa 2 dòng, quá thì cắt và thêm "…".
- Nhạc nền: chưa làm ở giai đoạn này.

- [ ] **Step 1: Viết test thất bại** (dùng FFmpeg thật tạo media giả trong `tmp_path`):

```python
def test_output_is_1080x1920_and_duration_matches(media):  # intro 6s, body 15s, outro 4s
    v = compose_video(...)
    assert probe_size(v.path) == (1080, 1920)
    assert abs(v.duration_s - 25.0) < 0.3

def test_mixed_aspect_images_fill_frame(media):  # ảnh 1600x900, 500x700, .webp
    # trích khung hình giữa body; 4 góc không phải màu đen thuần (độ sáng > 10)

def test_subtitles_keep_vietnamese_diacritics(tmp_path):
    ass = build_subtitles(script_with("Máy xay sinh tố siêu rẻ ở đây"), ...)
    assert "Máy xay sinh tố siêu rẻ ở đây" in ass.read_text("utf-8")

def test_long_title_wrapped_to_two_lines():
    assert wrap_title("x" * 90) .count("\n") == 1 and wrap_title("x"*90).endswith("…")
```

`build_subtitles(script, durations: tuple[float, float, float], out: Path, font: Path) -> Path`
và `wrap_title(text: str) -> str` là hàm public trong `compose.py`.

- [ ] **Step 2: Chạy, xác nhận FAIL.**
- [ ] **Step 3: Viết `compose.py`** (dựng 1 lệnh `ffmpeg` với `filter_complex`, gọi qua `subprocess.run(check=True)`).
- [ ] **Step 4: Chạy, xác nhận PASS.**
- [ ] **Step 5: Kiểm tra bằng mắt:** trích 3 khung hình (giây 3, giữa, cuối) ra PNG và xem:
  dấu tiếng Việt đúng, chữ không tràn, ảnh không méo.
- [ ] **Step 6: Commit** — `git commit -am "feat: FFmpeg video composer"`

---

### Task 6: Lệnh chạy bản thử + báo cáo

**Files:**
- Create: `affvid/prototype.py`, `affvid/__main__.py` (không bắt buộc)
- Test: `tests/test_prototype.py`

**Interfaces:**
- Consumes: mọi thứ ở Task 1–5.
- Produces: `run_prototype(product_dir: Path, tts_names: list[str], lipsync_names: list[str], hook_style: str, settings: Settings) -> Path` (trả đường dẫn `report.md`).
  CLI: `uv run python -m affvid.prototype samples/product-demo --tts fpt elevenlabs --lipsync fal heygen --hook gia_soc`.

Luồng: tạo `run_id` (thời gian), viết **1 kịch bản dùng chung** cho mọi tổ hợp → với mỗi
giọng: tổng hợp hook/body/cta → với mỗi avatar: animate hook và cta → compose. Ghi vào
`output/<run_id>/<tts>__<lipsync>.mp4`. Chi phí kịch bản chia đều cho mọi tổ hợp.

`report.md` gồm bảng: tổ hợp | đường dẫn video | thời lượng | chi phí (đ) | đạt ≤16.600 đ? |
trong 8.000–11.000 đ? | lỗi (nếu có); cộng dòng "số video/tháng làm được trong 1.000.000 đ"
cho từng tổ hợp. Kèm kịch bản đã dùng.

- [ ] **Step 1: Viết test thất bại** với provider giả (đăng ký qua `get_tts`/`get_lipsync` được monkeypatch):
  - 2×2 provider giả → 4 video, report có 4 dòng, chi phí khớp ledger.
  - lipsync "heygen" giả raise `ProviderError` → vẫn có 2 video từ "fal", report ghi lỗi cho
    2 dòng heygen, hàm không raise.
  - mọi tổ hợp lỗi → report vẫn được ghi, CLI thoát mã 1.
- [ ] **Step 2: Chạy, xác nhận FAIL.**
- [ ] **Step 3: Viết `prototype.py`.**
- [ ] **Step 4: Chạy, xác nhận PASS** — cùng toàn bộ test: `uv run pytest -v`.
- [ ] **Step 5: Chạy thật** với 1 sản phẩm Shopee thật do chủ dự án cung cấp (tên, giá,
  % hoa hồng, link affiliate, 4–6 ảnh tải tay).
  Kết quả: `output/<run_id>/report.md` + 4 video.
- [ ] **Step 6: Commit** — `git commit -am "feat: prototype runner and cost report"`
- [ ] **Step 7: Gửi chủ dự án** report + 4 video, hỏi tổ hợp nào đạt về chất lượng. Kết quả
  này quyết định kế hoạch giai đoạn 2.
