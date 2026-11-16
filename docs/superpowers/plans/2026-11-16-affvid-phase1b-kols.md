# Affvid — Giai đoạn 1b: Hai KOL AI (Linh & Minh) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Thêm lớp "nhân vật KOL" vào bản thử: hồ sơ Linh và Minh, kịch bản theo giọng từng
người, giọng đọc riêng, gương mặt riêng, tự chọn KOL theo sản phẩm, và chạy bản thử cho từng KOL.

**Architecture:** Hồ sơ KOL là file TOML trong `kols/` (đọc bằng `tomllib` có sẵn), nạp thành
model `Persona`. Các module đã có nhận thêm `persona`: `write_script` chèn hồ sơ vào prompt,
`synthesize` nhận mã giọng, `run_prototype` lấy ảnh mặt và giọng từ hồ sơ. Module mới
`kol_picker` (chọn KOL) và `faces` (tạo ảnh mặt ứng viên qua fal.ai).

**Tech Stack:** như giai đoạn 1 (Python 3.12, uv, anthropic, httpx, pydantic, pytest, respx, FFmpeg).

**Spec:** `docs/superpowers/specs/2026-11-16-affiliate-video-tool-design.md` (mục 7.3)

## Global Constraints

- Hai KOL, id ASCII: `linh` (nữ, 22 tuổi), `minh` (nam, 25 tuổi). Bảng tính cách, mảng, giọng,
  xưng hô, câu cửa miệng: chép **nguyên văn** từ spec mục 7.3.
- Một kênh chung, mỗi video **một** KOL dẫn. Không làm video đôi.
- **Trung thực bắt buộc:** lời đọc không được nói đã dùng thử / sở hữu sản phẩm. Chỉ "soi đánh giá",
  "so giá", "điểm đáng mua".
- Gương mặt **hư cấu**, prompt tạo ảnh phải ghi rõ không giống người thật/nổi tiếng. Chủ dự án chọn ảnh.
- Giọng FPT.AI: Linh `banmai` (nữ Bắc), Minh `leminh` (nam Bắc). ElevenLabs: mã giọng lấy từ hồ sơ,
  trống thì dùng `Settings.elevenlabs_voice_id`.
- Không làm hỏng giai đoạn 1: toàn bộ test cũ phải vẫn qua (cập nhật chữ ký nơi cần).

## Review Focus

1. **Hồ sơ thiếu ảnh mặt** (`kols/linh_face.png` chưa có): bản thử phải báo lỗi rõ "chưa có ảnh
   gương mặt của Linh", không crash khó hiểu. Test ở Task 1 và Task 6.
2. **Câu "đã dùng thử" lọt vào kịch bản** ("mình xài rồi", "Linh dùng thử rồi", "đã mua về dùng"):
   phải bị bắt và viết lại. Test ở Task 2.
3. **Sản phẩm hợp cả hai KOL** (ví dụ nồi chiên): chia theo số video gần đây, không lệch về một người. Test ở Task 4.
4. **Xưng hô sai người** (kịch bản của Minh mà xưng "Linh"/gọi "mọi người"): prompt ép đúng xưng hô;
   kiểm tra tên KOL kia không xuất hiện trong lời đọc. Test ở Task 2.
5. **Chạy bản thử cho cả hai KOL một lần**: video không bị ghi đè lẫn nhau. Test ở Task 6.

---

## File Structure

```
kols/
  linh.toml, minh.toml          # hồ sơ nhân vật
  linh_face.png, minh_face.png  # ảnh mặt chủ dự án chọn (không commit nếu chưa chọn)
src/affvid/
  persona.py      # Persona, load_persona, load_all  (mới)
  kol_picker.py   # pick_kol                        (mới)
  faces.py        # generate_face_candidates + CLI  (mới)
  script_writer.py, tts/*.py, prototype.py           (sửa)
tests/
  test_persona.py, test_kol_picker.py, test_faces.py (mới); test_script_writer.py, test_tts.py, test_prototype.py (sửa)
```

---

### Task 1: Hồ sơ KOL

**Files:** Create `kols/linh.toml`, `kols/minh.toml`, `src/affvid/persona.py`; Test `tests/test_persona.py`

**Interfaces:**
- Produces:
  - `Persona(BaseModel)`: `id: str, name: str, age: int, gender: Literal["nu","nam"], personality: str, self_ref: str, audience_ref: str, catchphrase: str, voice_desc: str, categories: list[str], face: Path, voices: dict[str, str], look: str`
  - `KOL_DIR = <repo>/kols`; `load_persona(kol_id: str, kol_dir: Path = KOL_DIR) -> Persona` (đường dẫn `face` trong TOML là tương đối với `kol_dir`, trả về tuyệt đối);
    `load_all(kol_dir: Path = KOL_DIR) -> list[Persona]` (sắp theo id);
    `Persona.require_face() -> Path` raise `FileNotFoundError(f"Chưa có ảnh gương mặt của {name}: {face}. Chạy: uv run python -m affvid.faces {id}")`.
  - `look`: mô tả ngoại hình để tạo ảnh (Task 5), ví dụ Linh: "cô gái Việt Nam 22 tuổi, tóc dài đen, phong cách trẻ trung năng động"; Minh: "chàng trai Việt Nam 25 tuổi, tóc ngắn gọn gàng, áo thun đơn giản, phong cách công nghệ".
  - `voices`: Linh `{fpt = "banmai", elevenlabs = ""}`, Minh `{fpt = "leminh", elevenlabs = ""}`.

- [ ] **Step 1: Test thất bại**

```python
def test_load_linh_matches_spec():
    p = load_persona("linh")
    assert (p.name, p.age, p.gender, p.self_ref, p.audience_ref) == ("Linh", 22, "nu", "Linh", "mọi người")
    assert p.catchphrase == "Linh soi kỹ rồi mới dám chỉ nha"
    assert "mỹ phẩm" in p.categories and p.voices["fpt"] == "banmai"
    assert p.face.is_absolute() and p.face.name == "linh_face.png"

def test_load_minh_matches_spec():  # 25, "nam", "Minh", "anh em", "Minh so giá giúp anh em rồi đây", fpt leminh

def test_load_all_returns_both_sorted():  # [p.id for p in load_all()] == ["linh", "minh"]

def test_unknown_kol_raises():  # load_persona("lan") -> ValueError khớp "Không có KOL"

def test_require_face_missing_gives_clear_message(tmp_path):
    # chép linh.toml sang tmp_path, không có ảnh -> FileNotFoundError khớp "Chưa có ảnh gương mặt của Linh"
```

- [ ] **Step 2: Chạy, xác nhận FAIL** — `uv run pytest tests/test_persona.py -q`
- [ ] **Step 3: Viết TOML + `persona.py`**
- [ ] **Step 4: Chạy, xác nhận PASS** — `uv run pytest tests -q`
- [ ] **Step 5: Commit** — `feat: KOL persona profiles (Linh, Minh)`

---

### Task 2: Kịch bản theo giọng KOL + chặn câu "đã dùng thử"

**Files:** Modify `src/affvid/script_writer.py`, `src/affvid/models.py`; Test `tests/test_script_writer.py`

**Interfaces:**
- Consumes: `Persona` (Task 1).
- Produces: `write_script(product, hook_style, persona: Persona, client, ledger, run_id) -> Script`.
  `Script` thêm trường `kol: str` (id KOL).
  `CLAIM_PATTERNS: list[str]` (regex, không phân biệt hoa thường) gồm ít nhất:
  `r"(đã|từng)\s+(dùng|xài|mua)"`, `r"dùng thử"`, `r"xài thử"`, `r"(dùng|xài)\s+rồi"`, `r"mua về (dùng|xài)"`.

Prompt: `SYSTEM` giữ nguyên làm khối đầu (cache được), thêm khối thứ hai mô tả KOL: tên, tuổi,
tính cách, xưng hô ("xưng `self_ref`, gọi người xem là `audience_ref`"), câu cửa miệng (dùng tự
nhiên, không bắt buộc mọi video), và quy tắc trung thực. Bỏ dòng xưng hô cố định "mình"/"mọi người" trong `SYSTEM`.

`_problems` thêm 2 kiểm tra (cùng vòng thử lại 1 lần đã có):
- lời đọc khớp `CLAIM_PATTERNS` → "không được nói đã dùng thử/sở hữu sản phẩm";
- lời đọc chứa tên KOL kia (`other_names: list[str]` truyền vào) → "sai xưng hô".

- [ ] **Step 1: Test thất bại** (sửa test cũ để truyền `persona`, thêm):

```python
@pytest.mark.parametrize("bad", ["Linh dùng thử rồi nè", "mình xài rồi thấy ổn", "đã mua về dùng một tuần"])
def test_usage_claims_trigger_retry(bad, linh, demo_product, tmp_path): ...  # draft lỗi rồi draft tốt -> 2 lần gọi

def test_usage_claims_twice_raises(...):  # ScriptError khớp "dùng thử"

def test_minh_script_mentioning_linh_triggers_retry(minh, ...): ...

def test_persona_block_in_system_prompt(linh, ...):
    sys = str(client.calls[0]["system"])
    assert "Linh" in sys and "mọi người" in sys and "22" in sys

def test_script_records_kol_id(minh, ...):  # s.kol == "minh"
```

- [ ] **Step 2: Chạy, FAIL.** — **Step 3: Viết code.** — **Step 4: `uv run pytest tests -q` PASS.**
- [ ] **Step 5: Commit** — `feat: persona-aware scripts with honesty checks`

---

### Task 3: Giọng đọc riêng cho từng KOL

**Files:** Modify `src/affvid/tts/base.py`, `fpt.py`, `elevenlabs.py`; Test `tests/test_tts.py`

**Interfaces:**
- Produces: `TTSProvider.synthesize(text, out_path, ledger, run_id, item, voice: str | None = None) -> AudioClip`.
  FPT: `voice` → header `voice` (mặc định `banmai`). ElevenLabs: `voice` (nếu khác rỗng) thay voice_id trong URL.

- [ ] **Step 1: Test thất bại:** `test_fpt_uses_given_voice` (header `voice == "leminh"`),
  `test_elevenlabs_uses_given_voice_in_url`, `test_elevenlabs_empty_voice_falls_back_to_default`.
- [ ] **Step 2: FAIL.** — **Step 3: Code.** — **Step 4: PASS toàn bộ.**
- [ ] **Step 5: Commit** — `feat: per-KOL TTS voice`

---

### Task 4: Tự chọn KOL cho sản phẩm

**Files:** Create `src/affvid/kol_picker.py`; Test `tests/test_kol_picker.py`

**Interfaces:**
- Consumes: `Persona`, `Product`, `CostLedger`.
- Produces: `pick_kol(product: Product, personas: list[Persona], client, ledger: CostLedger, run_id: str, recent_counts: dict[str, int]) -> Persona`.

Gọi Claude (`claude-opus-5-5`, effort `low`, structured output `KolChoice(fit: list[str])` = danh sách
id KOL hợp với sản phẩm, dựa trên `categories` của từng người; cùng cách gọi `client.beta.messages.parse`
và ghi chi phí như `script_writer`, `item="kol_pick"`). Quy tắc chọn (không do model quyết):
- `fit` rỗng hoặc chứa id lạ → coi như hợp cả hai.
- Hợp một người → người đó.
- Hợp nhiều người → người có `recent_counts` thấp nhất; bằng nhau → theo thứ tự id.

- [ ] **Step 1: Test thất bại:** chỉ Linh hợp → Linh; chỉ Minh hợp → Minh; hợp cả hai với
  `{"linh": 3, "minh": 1}` → Minh; hợp cả hai, bằng nhau → Linh; `fit=["lan"]` → xử lý như cả hai; ghi 1 entry chi phí.
- [ ] **Step 2: FAIL.** — **Step 3: Code.** — **Step 4: PASS.**
- [ ] **Step 5: Commit** — `feat: pick KOL by product category with balancing`

---

### Task 5: Tạo ảnh gương mặt ứng viên

**Files:** Create `src/affvid/faces.py`; Test `tests/test_faces.py`

**Interfaces:**
- Consumes: `Persona`, `Settings`, `ProviderError`, `poll`/`download` (lipsync/base.py), `CostLedger`.
- Produces: `generate_face_candidates(persona: Persona, n: int, settings: Settings, out_dir: Path, ledger: CostLedger, run_id: str) -> list[Path]`
  (file `out_dir/<id>_cand_<i>.png`); CLI `uv run python -m affvid.faces linh --n 4` ghi vào `output/faces/`
  và in hướng dẫn: "Chọn 1 ảnh, đổi tên thành kols/linh_face.png".

Dùng hàng đợi fal.ai như `lipsync/fal.py` với một model sinh ảnh chân dung chất lượng cao (hằng số
`FACE_MODEL`, xác nhận tên và giá khi chạy thật). Prompt cố định gồm: `persona.look`, "ảnh chân dung
dọc 9:16, nhìn thẳng ống kính, ánh sáng đều, nền đơn giản, chân thực", và câu bắt buộc
"nhân vật hư cấu, không giống bất kỳ người thật hay người nổi tiếng nào". Mỗi ảnh một job (seed khác nhau).

- [ ] **Step 1: Test thất bại (respx):** gửi đúng `n` job; prompt chứa `persona.look` và "hư cấu";
  trả `n` file; ghi `n` entry chi phí `item="face"`; thiếu `FAL_API_KEY` → `ProviderError`.
- [ ] **Step 2: FAIL.** — **Step 3: Code.** — **Step 4: PASS.**
- [ ] **Step 5: Commit** — `feat: generate fictional face candidates per KOL`

---

### Task 6: Bản thử theo KOL

**Files:** Modify `src/affvid/prototype.py`; Test `tests/test_prototype.py`

**Interfaces:**
- Consumes: Task 1–4.
- Produces: `run_prototype(product_dir, tts_names, lipsync_names, hook_style, settings, kols: list[str] | None = None) -> Path`.
  `kols=None` → dùng `pick_kol` (với `recent_counts={}`) chọn 1 KOL; ngược lại chạy lần lượt từng id.
  Bỏ tham số `face` (ảnh lấy từ `persona.require_face()`, kiểm tra **trước** khi gọi bất kỳ dịch vụ trả phí nào).
  Tên video: `<kol>__<tts>__<lipsync>.mp4`. Báo cáo thêm cột "KOL" và một mục kịch bản cho mỗi KOL.
  CLI: thêm `--kol linh minh` (mặc định: tự chọn), bỏ `--face`.

- [ ] **Step 1: Test thất bại:** `--kol linh minh` với 1×1 dịch vụ → 2 video `linh__…`, `minh__…`;
  giọng truyền vào TTS giả đúng `banmai`/`leminh`; thiếu ảnh mặt Minh → `FileNotFoundError` khớp
  "Minh" và **không** có entry chi phí nào; `kols=None` gọi `pick_kol` (monkeypatch) và dùng KOL nó trả.
  Sửa các test cũ: thay `face=` bằng hồ sơ KOL tạm trong `tmp_path` (monkeypatch `KOL_DIR`).
- [ ] **Step 2: FAIL.** — **Step 3: Code.** — **Step 4: PASS toàn bộ** `uv run pytest tests -q`.
- [ ] **Step 5: Commit** — `feat: run prototype per KOL`
- [ ] **Step 6: Chạy thật (khi có key):** `uv run python -m affvid.faces linh --n 4` và `minh`, chủ dự án
  chọn ảnh; rồi `uv run python -m affvid.prototype samples/product-demo --kol linh minh --tts fpt --lipsync fal`.
