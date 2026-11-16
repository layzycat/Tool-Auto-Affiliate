# Affvid — Giai đoạn 1c: KOL cầm sản phẩm, 3 câu mở đầu, phụ đề động + nhạc Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Đưa chất lượng video lên ngang tool thương mại: ảnh KOL cầm sản phẩm ở đoạn mở đầu,
3 biến thể câu mở đầu dùng chung thân bài/kết, phụ đề nhảy theo từng từ có tô màu, nhạc nền tự
nhỏ khi có giọng và âm thanh nhấn nhá.

**Architecture:** Thêm `write_script_set` (1 lần gọi Claude → 3 `Script` chung thân bài/kết + từ khóa
tô màu), `timing.py` (mốc thời gian từng từ: từ ElevenLabs hoặc ước lượng), `holding.py` (ghép ảnh
KOL cầm sản phẩm qua fal.ai, có cache và đường lui), nâng cấp `compose.py` (phụ đề động, trộn nhạc
và âm thanh), rồi `prototype.py` dựng phần dùng chung **một lần** và chỉ làm lại phần mở đầu cho mỗi biến thể.

**Tech Stack:** như giai đoạn 1/1b.

**Spec:** `docs/superpowers/specs/2026-11-16-affiliate-video-tool-design.md` (mục 7.9)

## Global Constraints

- 3 kiểu câu mở đầu: `gia_soc`, `van_de_giai_phap`, `so_sanh` (đúng `HOOK_STYLES` hiện có). Chung 1 thân bài, 1 câu kết, 1 tiêu đề.
- Ảnh cầm sản phẩm **chỉ** dùng cho đoạn avatar mở đầu; đoạn kết dùng ảnh mặt thường.
- Ghép ảnh lỗi → dùng ảnh mặt thường, video **vẫn ra**, báo cáo ghi rõ.
- Phụ đề: 1–3 từ mỗi lần, từ đang đọc tô màu, từ khóa/giá tô màu nổi bật; chữ không tràn khung 1080 px.
- Nhạc và âm thanh chỉ lấy từ thư mục chủ dự án bỏ vào: `assets/music/*.mp3|*.m4a|*.wav`,
  `assets/sfx/whoosh*.*`, `assets/sfx/ting*.*`. Không tự tải nhạc. Thiếu → video vẫn ra, không nhạc.
- Nhạc tự nhỏ khi có giọng (sidechain), mức nền khoảng −18 dB so với giọng.
- Nguyên tắc trung thực (mục 7.3) và mọi test cũ giữ nguyên hiệu lực.

## Review Focus

1. **Ghép ảnh cầm sản phẩm lỗi** (fal timeout/HTTP lỗi): video vẫn ra bằng ảnh mặt thường; báo cáo ghi "không có ảnh cầm". Test ở Task 5, Task 6.
2. **Không có mốc thời gian từng từ** (FPT.AI): phụ đề ước lượng không trôi quá cuối đoạn; từ cuối kết thúc đúng cuối đoạn. Test ở Task 2.
3. **Từ khóa tô màu không có trong lời đọc hoặc khác dạng dấu (NFD)**: bỏ qua, không crash, vẫn tô được khi khớp sau chuẩn hóa NFC. Test ở Task 1, Task 3.
4. **Nhạc ngắn hơn video** thì lặp lại, **dài hơn** thì cắt; không có thư mục nhạc thì nền im. Test ở Task 4.
5. **3 biến thể × 2 KOL**: không ghi đè file; phần dùng chung (thân bài, kết, avatar kết, ảnh cầm) chỉ tạo **một lần** (chi phí không nhân 3). Test ở Task 6.

---

## File Structure

```
src/affvid/
  script_writer.py   # + write_script_set, ScriptSetDraft
  models.py          # + Word; Script.highlights; AudioClip.words
  timing.py          # estimate_word_times, words_from_char_alignment (mới)
  tts/elevenlabs.py  # dùng endpoint with-timestamps → AudioClip.words
  holding.py         # make_holding_image (mới)
  compose.py         # + build_dynamic_subtitles, trộn nhạc/âm thanh
  prototype.py       # chạy theo biến thể, phần chung tạo 1 lần
assets/music/, assets/sfx/   # chủ dự án bỏ file vào (thư mục có README.txt)
```

---

### Task 1: Bộ 3 câu mở đầu + từ khóa tô màu

**Files:** Modify `src/affvid/script_writer.py`, `src/affvid/models.py`; Test `tests/test_script_writer.py`

**Interfaces:**
- Produces:
  - `Script.highlights: list[str] = []`
  - `class HookDraft(BaseModel): style: str; hook: str`
  - `class ScriptSetDraft(BaseModel): hooks: list[HookDraft]; body: str; cta: str; title_text: str; highlights: list[str]`
  - `write_script_set(product, persona, client, ledger, run_id, styles: list[str] = list(HOOK_STYLES)) -> list[Script]`
    — trả 1 `Script` mỗi kiểu, theo đúng thứ tự `styles`, cùng `body/cta/title_text/highlights/kol`.

Một lần gọi Claude (cùng cách gọi, cùng khối SYSTEM + khối KOL như `write_script`), prompt yêu cầu
mỗi câu mở đầu đúng một kiểu trong `styles` và 1–3 từ khóa (giá viết bằng chữ, tính năng chính) **trích
nguyên văn** từ lời đọc. Kiểm tra bằng `_problems` cho **mọi** câu mở đầu ghép với thân bài/kết; thiếu
kiểu hoặc trùng kiểu cũng là lỗi → thử lại 1 lần như hiện có. `highlights` không xuất hiện trong lời đọc
(sau NFC) bị **bỏ đi**, không gây thử lại. `item="script:<kol>"` khi ghi chi phí.

- [ ] **Step 1: Test thất bại**
  - `test_script_set_returns_one_script_per_style_sharing_body` — 3 Script, `hook_style` đúng thứ tự, `body/cta/title_text` giống nhau, `kol` đúng.
  - `test_script_set_missing_style_triggers_retry` — lần 1 thiếu `so_sanh`, lần 2 đủ → 2 lần gọi.
  - `test_script_set_claim_in_one_hook_triggers_retry` — "Linh đang dùng cái này" ở 1 hook.
  - `test_highlights_not_in_text_are_dropped` — `["một trăm chín mươi chín nghìn", "không có thật"]` → chỉ giữ cụm đầu.
  - `test_highlights_match_after_nfc` — highlight ở dạng NFD vẫn được giữ.
- [ ] **Step 2: FAIL** — **Step 3: Code** — **Step 4: PASS toàn bộ** `uv run pytest tests -q`
- [ ] **Step 5: Commit** — `feat: three hook variants per product with highlight words`

---

### Task 2: Mốc thời gian từng từ

**Files:** Create `src/affvid/timing.py`; Modify `src/affvid/models.py`, `src/affvid/tts/elevenlabs.py`; Test `tests/test_timing.py`, `tests/test_tts.py`

**Interfaces:**
- Produces:
  - `class Word(BaseModel): text: str; start: float; end: float` (giây, tính từ đầu đoạn audio)
  - `AudioClip.words: list[Word] | None = None`
  - `estimate_word_times(text: str, duration: float) -> list[Word]` — chia theo trọng số mỗi từ = số ký tự
    + 3 nếu từ kết thúc bằng dấu câu (ngắt nghỉ). Từ đầu bắt đầu ở 0, từ cuối kết thúc **đúng** `duration`, liên tục, không chồng.
  - `words_from_char_alignment(chars: list[str], starts: list[float], ends: list[float]) -> list[Word]` — gom ký tự thành từ theo khoảng trắng.
  - ElevenLabs gọi `POST /v1/text-to-speech/{voice}/with-timestamps` (JSON: `audio_base64`, `alignment.characters`,
    `alignment.character_start_times_seconds`, `alignment.character_end_times_seconds`), giải mã audio, gán `words`.
    FPT giữ nguyên (`words=None`).

- [ ] **Step 1: Test thất bại**
  - `test_estimate_covers_duration_exactly` — 10 từ, 4.0 s → `words[0].start == 0`, `words[-1].end == 4.0`, liên tục.
  - `test_estimate_gives_punctuation_pause` — từ có dấu phẩy dài hơn từ cùng độ dài không dấu.
  - `test_estimate_vietnamese_nfc` — "Máy xay" ở NFD và NFC cho cùng kết quả.
  - `test_words_from_char_alignment_groups_on_spaces`.
  - `test_elevenlabs_with_timestamps_sets_words` (respx) — audio được ghi ra file, `clip.words[0].text` đúng.
- [ ] **Step 2: FAIL** — **Step 3: Code** — **Step 4: PASS toàn bộ**
- [ ] **Step 5: Commit** — `feat: per-word timing (ElevenLabs alignment or estimate)`

---

### Task 3: Phụ đề động

**Files:** Modify `src/affvid/compose.py`; Test `tests/test_compose.py`

**Interfaces:**
- Consumes: `Word`, `estimate_word_times`, `Script.highlights`.
- Produces:
  `build_dynamic_subtitles(script: Script, parts: list[tuple[str, float, list[Word] | None]], out: Path, font: Path) -> Path`
  — `parts` = `[(hook_text, d_hook, words|None), (body_text, d_body, ...), (cta_text, d_cta, ...)]`.
  Thiếu `words` → `estimate_word_times`. Gom tối đa 3 từ/nhóm (cắt nhóm ở dấu câu; nhóm không quá
  `LINE` = 22 ký tự). Mỗi từ trong nhóm sinh **một sự kiện ASS riêng** trong khoảng thời gian của nó, hiển
  thị cả nhóm với từ đang đọc màu vàng (`&H0000F0FF`), từ thuộc highlight màu xanh lá (`&H0000FF7F`) và to hơn 15%,
  từ còn lại trắng. Giữ dòng Title như cũ. `compose_video` dùng hàm này thay cho `build_subtitles`
  (truyền `words` từ `intro_audio/body_audio/outro_audio`). Giữ `build_subtitles` và `wrap_title` (test cũ).

- [ ] **Step 1: Test thất bại**
  - `test_dynamic_subs_one_event_per_word_contiguous` — số sự kiện `Sub` = số từ; sự kiện cuối kết thúc ở tổng thời lượng.
  - `test_current_word_highlighted` — sự kiện thứ 2 chứa màu vàng ngay trước từ thứ 2.
  - `test_highlight_phrase_colored` — cụm trong `highlights` mang màu xanh lá ở mọi sự kiện chứa nó.
  - `test_groups_max_three_words_and_fit_width` — mọi nhóm ≤ 3 từ và ≤ 22 ký tự (trừ từ đơn quá dài).
  - `test_output_still_1080x1920_and_25s` (giữ test compose cũ chạy qua đường mới).
- [ ] **Step 2: FAIL** — **Step 3: Code** — **Step 4: PASS toàn bộ**
- [ ] **Step 5: Kiểm tra bằng mắt:** trích 3 khung hình, xem chữ tô màu đúng, có dấu, không tràn.
- [ ] **Step 6: Commit** — `feat: dynamic word-by-word captions with highlights`

---

### Task 4: Nhạc nền và âm thanh nhấn nhá

**Files:** Modify `src/affvid/compose.py`; Create `assets/music/README.txt`, `assets/sfx/README.txt`; Test `tests/test_compose.py`

**Interfaces:**
- Produces: `compose_video(..., music: Path | None = None, sfx: dict[str, Path] | None = None)`;
  `pick_music(music_dir: Path, rng: random.Random) -> Path | None`;
  `find_sfx(sfx_dir: Path) -> dict[str, Path]` (khóa `"whoosh"`, `"ting"`, nếu có file).
  Trộn: giọng (concat 3 đoạn) → nhạc `-stream_loop -1`, cắt đúng độ dài video, `volume` nền, `sidechaincompress`
  theo giọng → `amix` giọng + nhạc + whoosh (tại `d_in` và `d_in + d_body`) + ting (tại mốc bắt đầu
  highlight đầu tiên, nếu có). Không có nhạc/âm thanh → giữ đường audio cũ.

- [ ] **Step 1: Test thất bại**
  - `test_music_fills_silent_gap` — giọng giả có 2 s im lặng ở giữa; có nhạc → mức âm (astats/volumedetect) trong khoảng đó > −50 dB; không nhạc → < −70 dB.
  - `test_short_music_loops_long_music_cut` — nhạc 3 s cho video 25 s → audio đủ 25 s; nhạc 60 s → video vẫn 25 s ±0.3.
  - `test_pick_music_none_when_dir_missing_or_empty`, `test_find_sfx_by_prefix`.
  - `test_sfx_added_without_changing_duration`.
- [ ] **Step 2: FAIL** — **Step 3: Code** — **Step 4: PASS toàn bộ**
- [ ] **Step 5: Commit** — `feat: background music with ducking and sound effects`

---

### Task 5: Ảnh KOL cầm sản phẩm

**Files:** Create `src/affvid/holding.py`; Modify `src/affvid/models.py` (thêm `Product.slug`); Test `tests/test_holding.py`

**Interfaces:**
- Consumes: `Persona`, `Product`, `Settings`, `poll`/`download`, `CostLedger`, `ProviderError`.
- Produces:
  - `Product.slug -> str` (property): 10 ký tự đầu của sha1(`name + affiliate_url`).
  - `HOLDING_MODEL` (hằng số, model sửa ảnh nhận nhiều ảnh trên fal.ai; xác nhận tên và giá khi chạy thật), `USD_PER_IMAGE` (CHƯA XÁC MINH).
  - `make_holding_image(persona, product, settings, cache_dir: Path, ledger, run_id, poll_interval=3.0, timeout_s=300.0) -> Path | None`
    — file `cache_dir/<kol>_<slug>.png`; đã có thì trả luôn (không gọi API, không tính phí). Đầu vào: ảnh mặt
    (`persona.require_face()`) + ảnh sản phẩm đầu tiên (đều gửi dạng data URI). Prompt cố định: người ở ảnh 1 cầm
    sản phẩm ở ảnh 2 ngang ngực, nhìn thẳng, ảnh dọc 9:16, **giữ nguyên gương mặt**, **giữ đúng hình dáng/màu sản phẩm**,
    không thêm chữ hay logo. Mọi `ProviderError`/lỗi HTTP → trả `None` (ghi chi phí nếu job đã `COMPLETED`).

- [ ] **Step 1: Test thất bại (respx)**
  - `test_holding_image_created_and_cost_logged` — 1 job, file đúng tên, 1 entry `item="holding:<kol>"`; body có 2 data URI và prompt chứa "giữ nguyên gương mặt".
  - `test_cached_image_reused_without_api_call` — file có sẵn → không có request nào.
  - `test_failure_returns_none` — HTTP 500 → `None`, không raise.
  - `test_product_slug_stable_and_ascii`.
- [ ] **Step 2: FAIL** — **Step 3: Code** — **Step 4: PASS toàn bộ**
- [ ] **Step 5: Commit** — `feat: KOL holding product image with cache and fallback`

---

### Task 6: Bản thử theo biến thể

**Files:** Modify `src/affvid/prototype.py`; Test `tests/test_prototype.py`

**Interfaces:**
- Consumes: Task 1–5.
- Produces: `run_prototype(product_dir, tts_names, lipsync_names, settings, kols=None, styles: list[str] | None = None, holding: bool = True, music_dir: Path = ROOT/"assets"/"music", sfx_dir: Path = ROOT/"assets"/"sfx") -> Path`
  (bỏ tham số `hook_style`; `styles=None` → cả 3). CLI: `--styles`, `--no-holding`, bỏ `--hook`.

Luồng mỗi KOL: `write_script_set` → `make_holding_image` (nếu `holding`, cache tại `output/cache/holding/`) →
mỗi dịch vụ giọng: tổng hợp **thân bài + kết một lần**, mỗi kiểu một câu mở đầu → mỗi dịch vụ avatar: avatar
**kết một lần** (ảnh mặt), mỗi kiểu một avatar mở đầu (ảnh cầm, hoặc ảnh mặt nếu `None`) → ghép
`<kol>__<tts>__<lipsync>__<style>.mp4` với nhạc (chọn ngẫu nhiên, seed theo run_id) và âm thanh.
Mục chi phí: `script:<k>`, `holding:<k>`, `tts:<k>:<t>:shared`, `tts:<k>:<t>:hook:<style>`,
`lip:<k>:<t>:<l>:outro`, `lip:<k>:<t>:<l>:intro:<style>`.
Báo cáo mỗi dòng (một biến thể): KOL, tổ hợp, kiểu mở đầu, ảnh cầm (có/không), **chi phí thêm của biến thể**
(giọng câu mở đầu + avatar mở đầu), **chi phí 1 video đầy đủ** (phần chung + biến thể đó), đạt ≤16.600 đ?,
video/tháng. Thêm dòng "Phần dùng chung" mỗi (KOL, giọng, avatar).

- [ ] **Step 1: Test thất bại** (cập nhật các test cũ sang chữ ký mới, thêm):
  - `test_three_variants_share_body_and_outro` — 1 KOL × 1 × 1 → 3 video; TTS giả được gọi 5 lần (thân, kết, 3 mở đầu); avatar giả 4 lần (1 kết + 3 mở đầu).
  - `test_variant_cost_vs_full_cost` — số tiền trong báo cáo khớp ledger theo công thức trên.
  - `test_holding_failure_falls_back_to_face` — `make_holding_image` trả `None` → avatar mở đầu nhận ảnh mặt; báo cáo ghi "không".
  - `test_holding_image_used_only_for_intro` — avatar kết luôn nhận ảnh mặt.
  - `test_two_kols_three_styles_no_overwrite` — 6 video tên khác nhau.
- [ ] **Step 2: FAIL** — **Step 3: Code** — **Step 4: PASS toàn bộ**
- [ ] **Step 5: Commit** — `feat: prototype renders hook variants with shared parts`
- [ ] **Step 6: Chạy thật (khi có key, ảnh mặt và nhạc):**
  `uv run python -m affvid.prototype samples/product-demo --kol linh --tts fpt --lipsync fal`
