# Tool tự động làm video affiliate bằng avatar AI — Thiết kế

Ngày: 2026-11-16 · Trạng thái: đã duyệt đến mục 7.3; mục 7.9 (ngang tầm tool thương mại) chờ duyệt

## 1. Mục đích và lý do

Chủ dự án muốn **tự kiếm hoa hồng affiliate** từ người mua ở **Việt Nam**. Họ
**chưa có tài khoản mạng xã hội nào có lượng xem tốt**, nên bắt đầu từ con số 0.

Tool tự tìm sản phẩm đang hot, gắn link affiliate, viết kịch bản, dựng video có
**người ảo (avatar AI) review**, rồi đưa lên Facebook, YouTube và TikTok.

Vì kênh còn mới, cái khó nhất là **tìm ra kiểu nội dung có người xem**, không phải
đăng được nhiều. Tool vì thế ưu tiên: làm nhanh nhiều biến thể → theo dõi hiệu quả
→ làm tiếp kiểu hiệu quả.

**Chỉ một người dùng** (chính chủ dự án). Không phải sản phẩm để bán.

## 2. Mục tiêu

- Mỗi ngày tự tạo **3–5 video ứng viên** (9:16, 20–40 giây, tiếng Việt), chủ dự án
  duyệt và đăng **1–3 video/ngày**.
- Chủ dự án duyệt mỗi video trong **1–2 phút**, ngay trên điện thoại (Telegram hoặc web).
- **Chất lượng cao nhất với chi phí thấp nhất** (yêu cầu nguyên văn của chủ dự án),
  trong **trần 1.000.000 đ/tháng cho toàn bộ dịch vụ AI** (chủ dự án chốt). Tính ra
  khoảng **8.000–11.000 đ/video** nếu làm 3–5 video/ngày. Nếu bản thử cho thấy không đủ,
  **giảm số video ứng viên mỗi ngày** chứ không hạ chất lượng.
- Tool **ghi lại chi phí từng video** và **dừng tạo video mới khi chạm trần tháng**,
  báo cho chủ dự án.
- Theo dõi lượt xem và lượt bấm link của từng video, dùng số liệu đó để chọn sản phẩm
  và kiểu câu mở đầu cho các video sau.

## 3. Không làm (giai đoạn này)

- Không chạy trên cloud, không chạy 24/7. Để sau khi kênh có kết quả.
- Không cho nhiều người dùng, không có đăng nhập hay thanh toán.
- Không tự quay hoặc mua sản phẩm (hướng "tự quay" để sau).
- Không đăng tự động hoàn toàn mà không có người duyệt.

## 4. Thất bại dù tool vẫn chạy (anti-goals)

- Tài khoản bị khóa hoặc bị bóp tương tác vì đăng hàng loạt nội dung na ná nhau.
- Video trông rẻ tiền, avatar nói tiếng Việt sai khẩu hình, giọng máy → người xem lướt qua.
- Chi phí AI mỗi tháng vượt xa hoa hồng kiếm được.
- Vi phạm chính sách: thiếu nhãn "nội dung AI", thiếu ghi chú có link affiliate,
  hoặc cào dữ liệu Shopee trái điều khoản.

## 5. Ràng buộc

- **Thị trường:** Việt Nam. Toàn bộ nội dung, giọng đọc, phụ đề bằng tiếng Việt.
- **Nguồn sản phẩm:** Shopee Affiliate trước (đăng ký được dù chưa có follower).
  Dùng **Shopee Affiliate Open API** chính thức, không cào web. **Hiện trạng:** chủ dự án
  đã có tài khoản Shopee Affiliate nhưng **chưa có quyền Open API**. Trong lúc chờ duyệt,
  tool có **chế độ nhập tay**: chủ dự án dán link sản phẩm và link affiliate (tạo trên
  trang Shopee Affiliate) vào trang duyệt. Các bước từ "lấy tư liệu" trở đi chạy như
  bình thường. Khi có API, bật bước tự tìm sản phẩm hot. Chế độ nhập tay vẫn giữ lại. TikTok Shop và Lazada
  để sau (TikTok Shop thường đòi số follower tối thiểu).
- **Chọn sản phẩm:** tool **tự chọn sản phẩm đang hot**, không giới hạn ngành hàng.
- **Định dạng video:** hướng B, avatar AI review (chủ dự án chọn).
- **Đăng bài:**
  - Facebook: chỉ đăng tự động được lên **Page** (Graph API), không lên trang cá nhân.
  - YouTube: Data API cho upload, nhưng quota thấp. App chưa được Google xác minh thì
    video lên ở chế độ riêng tư.
  - TikTok: Content Posting API phải qua audit. Chưa qua audit thì bài chỉ hiện riêng tư.
  - Bắt buộc bật nhãn nội dung AI trên TikTok/YouTube và ghi rõ có link affiliate.
- **Máy chạy:** máy Mac của chủ dự án (Apple M4, 24 GB RAM, đã kiểm tra), chỉ chạy
  khi máy bật. Máy không có GPU NVIDIA nên **avatar nhép miệng dùng dịch vụ API trả
  phí**, không tự chạy mã nguồn mở. FFmpeg chưa cài, người xây cài qua Homebrew.

## 6. Các hướng đã cân nhắc

| Hướng | Đánh đổi | Kết quả |
|---|---|---|
| **1. Chương trình chạy trên máy + trang duyệt nội bộ** | Không tốn tiền server, kiểm soát hoàn toàn, dễ sửa. Máy phải bật. | **Đã chọn** |
| 2. Nối dịch vụ bằng công cụ kéo thả (n8n/Make) | Dựng khung nhanh nhưng phần ghép video và dữ liệu Shopee vẫn phải viết code, thêm phí thuê bao. | Loại |
| 3. Web app đầy đủ trên cloud, chạy 24/7 | Không phụ thuộc máy, nhưng tốn phí server và công gấp mấy lần. | Để sau khi kênh có kết quả. Phần lõi của hướng 1 phải dùng lại được. |

Các lựa chọn định dạng video (cũng đã cân nhắc):
A. ghép ảnh sản phẩm + giọng AI (rẻ nhất, khó nổi bật);
**B. avatar AI review (đã chọn)**;
C. tự quay + tool hậu kỳ (tin cậy nhất, cần có hàng). C để sau, cho sản phẩm bán tốt.

## 7. Những gì đã quyết

### 7.1 Luồng hằng ngày

1. **Tìm sản phẩm:** lấy danh sách sản phẩm từ Shopee Affiliate Open API, chấm điểm
   theo độ hot (lượt bán, xu hướng) × tỉ lệ hoa hồng × giá × điểm đánh giá. Bỏ sản phẩm
   đã làm video gần đây. Chọn 3–5 sản phẩm.
2. **Lấy link affiliate** cho từng sản phẩm qua API.
3. **Lấy tư liệu:** ảnh và video sản phẩm, tên, giá, điểm nổi bật, đánh giá.
4. **Viết kịch bản** bằng Claude: câu mở đầu (vài biến thể), thân bài, kêu gọi hành
   động. Viết caption và hashtag cho từng nền tảng.
5. **Tạo giọng đọc** tiếng Việt cho toàn bộ kịch bản.
6. **Tạo đoạn avatar nhép miệng** chỉ cho **5–8 giây đầu** và **3–5 giây cuối**.
7. **Ghép video:** avatar (đầu/cuối) + ảnh/video sản phẩm (giữa) chạy cùng giọng đọc,
   phụ đề chạy theo lời, câu mở đầu chữ to, nhạc nền, 9:16.
8. **Duyệt:** video vào hàng chờ, gửi thông báo Telegram và hiện trên web (mục 7.7).
9. **Đăng:** chủ dự án bấm "Đăng" hoặc "Bỏ" trên Telegram hoặc web. Facebook Page đăng qua API. TikTok/YouTube
   thì tool xuất sẵn file video + caption để chủ dự án đăng tay, cho đến khi API được
   duyệt. Sau đó bật đăng qua API.
10. **Theo dõi:** ghi lượt xem, tương tác (lấy qua API nếu có, nhập tay nếu không) và
    lượt bấm/hoa hồng từ báo cáo Shopee Affiliate. Hiện trên bảng thống kê.

### 7.2 Bố cục video

```
┌─────────────────────┐
│  [Câu mở đầu chữ to] │
│   ┌─────┐  ┌──────┐ │
│   │Avatar│  │Ảnh SP│ │   0–8s: avatar nói câu mở đầu
│   └─────┘  └──────┘ │   giữa: ảnh/video sản phẩm + giọng đọc
│  phụ đề chạy theo lời│   cuối 3–5s: avatar kêu gọi bấm link
│  [Link ở bình luận/bio]│
└─────────────────────┘
```

### 7.3 Hai KOL AI: Linh và Minh (chủ dự án chọn, cập nhật 2026-11-16)

Thay cho "một avatar cố định", kênh có **hai KOL AI** được xây dựng như nhân vật có
thương hiệu riêng: có tên, tính cách, giọng và gương mặt cố định.

**Cách vận hành kênh (chủ dự án chọn):** **một kênh chung**, hai KOL **thay phiên**,
mỗi video do một người dẫn. Video đôi (hai người cùng xuất hiện) để sau. Khi kênh lớn
có thể tách mỗi KOL một kênh. Tên kênh gợi ý: "Deal cùng Linh & Minh".

| | KOL nữ: **Linh** | KOL nam: **Minh** |
|---|---|---|
| Tuổi | 22 | 25 |
| Tính cách | Mê săn deal, thực tế, nói chuyện như bạn thân | Mê đồ công nghệ, nói gọn, thẳng, hay so sánh |
| Mảng chính | Mỹ phẩm, gia dụng, đồ bếp, thời trang nữ, mẹ và bé | Đồ điện tử, phụ kiện điện thoại, đồ nam, dụng cụ, phụ kiện xe |
| Giọng | Nữ miền Bắc, tươi, nhanh | Nam miền Bắc, trầm |
| Xưng hô | Xưng "Linh", gọi "mọi người" | Xưng "Minh", gọi "anh em" |
| Câu cửa miệng | "Linh soi kỹ rồi mới dám chỉ nha" | "Minh so giá giúp anh em rồi đây" |

*(Tên, tuổi do chủ dự án chốt. Tính cách, mảng, giọng, câu cửa miệng là đề xuất của
người viết thiết kế, chủ dự án đã xem và không sửa.)*

**Hồ sơ nhân vật** lưu thành file cấu hình (một file mỗi KOL): tên, tuổi, tính cách,
xưng hô, câu cửa miệng, mảng sản phẩm, ảnh gương mặt, giọng đọc (dịch vụ + mã giọng).
Claude viết kịch bản theo đúng giọng của KOL được giao.

**Chọn KOL cho sản phẩm:** Claude xếp sản phẩm vào ngành hàng rồi giao cho KOL hợp mảng.
Sản phẩm dùng chung được thì chia sao cho số video của hai người cân bằng trong tuần.
Chủ dự án có thể đổi KOL khi duyệt.

**Gương mặt:** mỗi KOL một gương mặt **hoàn toàn hư cấu**, tạo bằng AI, chủ dự án chọn
từ vài phương án. **Không được giống người nổi tiếng hay người thật.** Giữ nhất quán
qua mọi video (dùng cùng ảnh gốc). Đổi nhà cung cấp avatar vẫn giữ được gương mặt.

**Nguyên tắc trung thực (bắt buộc):**
- KOL **không bao giờ nói đã dùng thử hoặc sở hữu sản phẩm**. Chỉ nói những gì tool
  thật sự làm: soi đánh giá, so giá, nêu điểm đáng mua dựa trên thông tin sản phẩm.
- Kênh ghi rõ trong tiểu sử là **nhân vật AI**. Mọi video bật nhãn nội dung AI.

Avatar vẫn chỉ xuất hiện đầu và cuối video (mục 7.2) để giữ chi phí thấp.

### 7.4 Đường dẫn link affiliate và theo dõi lượt bấm *(người viết thiết kế quyết)*

- Mỗi link affiliate gắn **mã theo dõi riêng (sub_id của Shopee) cho từng video và
  từng nền tảng**, để báo cáo Shopee cho biết video nào mang về lượt bấm và hoa hồng.
- **Facebook:** link đặt ở bình luận đầu tiên hoặc trong bài (bấm được).
- **TikTok và YouTube Shorts:** link trong caption, bình luận và mô tả Shorts **không
  bấm được**, và tài khoản TikTok mới thường chưa đặt được link ở bio. Vì vậy dùng
  **một trang link tĩnh** (miễn phí, ví dụ Cloudflare Pages), liệt kê sản phẩm theo
  **số thứ tự**. Video nói "sản phẩm số 23, link ở trang của mình". Link trang này đặt
  ở bio/kênh khi đặt được. Trang tĩnh không phải "chạy cloud", không trái với mục 3.
- Trước khi kênh đặt được link ở bio, TikTok/YouTube chủ yếu dùng để **kéo người xem
  về Facebook Page**. Facebook là kênh chốt đơn chính ở giai đoạn đầu.

### 7.5 Biến thể để thử nghiệm *(người viết thiết kế quyết)*

- Mặc định mỗi ngày là **các sản phẩm khác nhau**, mỗi video một kiểu câu mở đầu
  khác nhau (được gắn nhãn kiểu câu, ví dụ "giá sốc", "vấn đề → giải pháp", "so sánh").
- Sản phẩm nào có số liệu tốt thì làm thêm **video mới với câu mở đầu khác**, đăng vào
  ngày khác. Không đăng lại y nguyên một video.
- Cùng một video có thể lên cả 3 nền tảng, nhưng caption viết riêng cho từng nền tảng.
- Dữ liệu theo dõi lưu theo: sản phẩm × kiểu câu mở đầu × nền tảng.

### 7.6 Khi API Shopee thiếu dữ liệu *(người viết thiết kế quyết)*

Nếu Open API không trả về video sản phẩm hoặc đánh giá của khách: chỉ dùng ảnh, mô tả,
giá, lượt bán, điểm đánh giá mà API có. **Không cào web.** Phần giữa video làm bằng ảnh
sản phẩm có chuyển động (zoom, lia).

### 7.7 Theo dõi từ xa: Telegram + web trên tên miền (chủ dự án chọn)

Chủ dự án có tên miền riêng và chọn **cả Telegram lẫn web**.

**Telegram bot** (miễn phí, chạy trên máy Mac, không cần tên miền):
- **Video mới:** gửi video xem trước + tên sản phẩm, kiểu câu mở đầu, % hoa hồng,
  chi phí AI của video, kèm nút **Đăng / Bỏ / Làm lại câu mở đầu**. Bấm Đăng là đăng
  Facebook Page qua API. Bản cho TikTok/YouTube (file + caption) gửi kèm để đăng tay.
- **Báo cáo mỗi tối:** số video đã đăng, lượt xem, lượt bấm link, số đơn, hoa hồng,
  chi phí AI tháng này so với trần 1.000.000 đ, video tốt nhất trong ngày.
- **Cảnh báo tức thì:** chi phí chạm 80% trần, chạm trần (dừng tạo video), lỗi khi tạo
  hoặc đăng video, lỗi tài khoản/API.
- Bot **chỉ nhận lệnh từ tài khoản Telegram của chủ dự án** (kiểm tra chat ID).

**Web trên tên miền:**
- Trang duyệt và thống kê chạy trên máy Mac, được mở ra tên miền của chủ dự án qua
  **Cloudflare Tunnel**, có đăng nhập bằng **Cloudflare Access** (chỉ email của chủ dự
  án). Miễn phí. Chỉ truy cập được khi máy Mac bật.
- Có mọi chức năng như trên Telegram, cộng thêm biểu đồ chi tiết: hiệu quả theo kiểu
  câu mở đầu, theo ngành hàng, theo nền tảng, chi phí theo ngày.
- **Trang link sản phẩm** (mục 7.4) đặt trên một tên miền con của chủ dự án (ví dụ
  `deal.<tenmien>`), là trang tĩnh **mở được cả khi máy tắt** (Cloudflare Pages). Tool tự
  cập nhật trang này mỗi khi có video được đăng.
- Không thuê server riêng. Nếu sau này cần web luôn mở được thì mới cân nhắc.

### 7.8 Nguyên tắc chi phí

Chỉ chi tiền ở chỗ người xem thấy rõ (avatar, giọng đọc, câu mở đầu). Phần còn lại
dùng công cụ miễn phí. Ưu tiên dịch vụ **trả theo lượt dùng** thay vì thuê bao cố định
khi đang thử nghiệm.

### 7.9 Ngang tầm tool thương mại (chủ dự án chọn, cập nhật 2026-11-16)

Sau khi so sánh với Creatify, Arcads, HeyGen, CapCut (xem `docs/research/2026-11-16-so-sanh-tool-video-ai.md`),
chủ dự án chọn bổ sung cả 3 tính năng sau.

**A. KOL cầm sản phẩm**
- Thêm bước ghép ảnh: *ảnh mặt KOL + ảnh sản phẩm* → ảnh dọc 9:16 KOL cầm sản phẩm, bằng một
  model sửa ảnh nhận nhiều ảnh đầu vào (người xây chọn, so sánh chất lượng và giá).
- Ảnh này dùng cho đoạn avatar **mở đầu**; đoạn kết dùng ảnh mặt thường (giảm rủi ro sản phẩm méo).
- Lưu lại theo cặp (KOL, sản phẩm) để các biến thể câu mở đầu dùng chung, không tạo lại.
- Ảnh ghép hiện trên Telegram/web khi duyệt. Ghép lỗi hoặc chủ dự án bấm "bỏ ảnh cầm" →
  quay về ảnh mặt thường, video vẫn ra.
- Sản phẩm trong ảnh phải nhận ra được (đúng màu, đúng hình dáng). Không vẽ thêm logo hay chữ.
- Hình ảnh "cầm sản phẩm" là minh họa quảng cáo của nhân vật AI (kênh đã ghi rõ là AI). Lời đọc vẫn
  giữ nguyên tắc trung thực ở mục 7.3: không nói đã dùng hay sở hữu.

**B. Nhiều câu mở đầu cho cùng sản phẩm**
- Mỗi sản phẩm viết **3 câu mở đầu** khác kiểu (giá sốc, vấn đề → giải pháp, so sánh), dùng chung
  một thân bài và một câu kết.
- Mỗi biến thể chỉ tạo thêm: giọng đọc câu mở đầu + 5–8 giây avatar mở đầu, rồi ghép. Thân bài,
  câu kết, đoạn avatar kết dùng lại.
- Chủ dự án duyệt từng biến thể. Các biến thể **không** đăng cùng ngày trên cùng nền tảng (tránh bị
  coi là trùng lặp). Theo dõi hiệu quả theo kiểu câu mở đầu (mục 7.5).
- Báo cáo ghi chi phí riêng cho biến thể đầu và mỗi biến thể thêm.

**C. Phụ đề động + nhạc nền**
- Phụ đề hiện **1–3 từ mỗi lần**, từ đang đọc được tô màu; giá và 1–3 từ khóa do Claude đánh dấu
  trong kịch bản được tô màu nổi bật. Font hỗ trợ tiếng Việt, chữ không tràn khung.
- Mốc thời gian từng từ: dùng mốc của dịch vụ giọng đọc nếu có (ElevenLabs có); không có (FPT.AI)
  thì ước lượng theo độ dài từng âm tiết trong đoạn audio.
- Nhạc nền lấy từ thư mục nhạc **chủ dự án tự bỏ vào** (nhạc miễn bản quyền hoặc có giấy phép;
  tool không tự tải nhạc). Nhạc tự nhỏ đi khi có giọng nói, âm lượng không lấn giọng.
- Âm thanh nhấn nhá ngắn: tiếng "vút" khi chuyển cảnh, tiếng "ting" khi hiện giá. Lấy từ thư mục
  âm thanh của chủ dự án.
- Thiếu nhạc hoặc âm thanh → video vẫn ra, không có nhạc.

## 8. Để người xây quyết

Các lựa chọn công nghệ dưới đây là **đề xuất của người viết thiết kế**, chưa được chủ
dự án xác nhận. Người xây có thể đổi nếu có lý do:

- **Ngôn ngữ / khung:** Python 3.12. Trang duyệt: FastAPI + HTML đơn giản, chạy
  `localhost`. Lưu dữ liệu: SQLite. Hẹn giờ: launchd của macOS.
- **Viết kịch bản:** Claude API. Model rẻ (`claude-haiku-5-5`) cho nháp và caption,
  model mạnh (`claude-sonnet-5-5`) cho câu mở đầu.
- **Giọng đọc:** **so sánh trước khi chọn** giữa dịch vụ Việt (FPT.AI, Vbee, Viettel AI)
  và ElevenLabs, theo độ tự nhiên khi nói tiếng Việt và giá.
- **Avatar nhép miệng:** **so sánh trước khi chọn** giữa các dịch vụ API trả theo giây
  (HeyGen API, Hedra, các model nhép miệng trên fal.ai…), theo chất lượng khẩu hình
  tiếng Việt và giá. Avatar phải nhận được file giọng có sẵn
  (để giọng ở thân bài và ở đoạn avatar là một).
- **Ghép video:** FFmpeg (gọi từ Python) hoặc Remotion.
- **Nhạc nền:** nguồn nhạc miễn bản quyền.
- Công thức chấm điểm sản phẩm, cách lưu trữ file, cấu trúc thư mục, cách xử lý lỗi
  và thử lại.

**Bước đầu tiên bắt buộc của người xây:** làm một bản thử nhỏ, gồm 1 sản phẩm thật
(nhập tay) → 1 video hoàn chỉnh, với 2–3 lựa chọn giọng và avatar. Báo chủ dự án **chất
lượng thực tế và chi phí mỗi video** trước khi xây toàn bộ luồng. Bản thử đạt khi
chủ dự án thấy chất lượng chấp nhận được **và** chi phí đủ để làm ít nhất 2 video/ngày
trong trần 1.000.000 đ/tháng.

## 9. Việc chủ dự án phải tự làm

Tool không thay chủ dự án làm được những việc sau:

- Xin quyền Shopee Affiliate Open API (đã có tài khoản affiliate). Nên gửi đơn ngay vì
  có thể mất thời gian duyệt.
- Tạo Facebook Page, kênh YouTube, tài khoản TikTok.
- Đăng ký tài khoản và API key cho các dịch vụ AI. Nhập key vào file cấu hình trên máy.
- Xin duyệt API của TikTok và Google (khi muốn đăng tự động).
- Tạo Telegram bot qua @BotFather và đưa token vào file cấu hình.
- Bỏ vài bản nhạc nền và âm thanh ngắn (miễn bản quyền hoặc có giấy phép) vào thư mục nhạc của tool.
- Chuyển DNS của tên miền sang Cloudflare (miễn phí, vẫn giữ tên miền ở nhà đăng ký
  hiện tại) và tạo tài khoản Cloudflare.
