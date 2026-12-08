# Đánh giá kênh theo báo cáo "Tối ưu tăng trưởng hệ thống kênh video ngắn lồng tiếng/phụ đề lại" — 04/12/2026

Phạm vi: 29 kênh trong Bảng đăng bài (Facebook Page, TikTok, YouTube), số liệu 14 ngày (20/11 → 04/12). Mỗi chẩn đoán ghi số mục của báo cáo (§1–§6). Instagram và Threads (§3, §4) chưa có kênh nào trong hệ thống nên không chấm.

## Tóm tắt

1. **Các Page Facebook lồng tiếng là các Page tệ nhất (§5, §1 #1).** Đúng như báo cáo chẩn đoán, 3 Page Facebook đăng chủ yếu video Douyin/Bilibili lồng tiếng là 3 Page có trung vị thấp nhất: An Nhiên (100% lồng tiếng, trung vị 4 view), Daily moment (57%, trung vị 0, 25/44 bài 0 view) và Fantasy island (100%, trung vị 0). Các Page tự làm nội dung có trung vị cao hơn hẳn:
   - Xóm Ú Cười 166
   - Long Tâm 145
   - Bé review 141
   - Công Chúa Nhỏ 95
   - Thỏ ngọc 80

   Trên toàn hệ thống, kênh tăng người theo dõi tốt nhất là @thailinhtinh: +293 theo dõi trong 14 ngày, 100% tự quay.
2. **Hai kênh lồng tiếng vẫn sống, nhưng là rủi ro tích luỹ.**
   - TikTok Thần Y (@linkgold88): trung vị 60, không có bài 0 view, 14 theo dõi/1.000 view.
   - YouTube Chị Em Lầy Lội (@congchuanhofamily): trung vị 867.

   Báo cáo cho biết TikTok đẩy nội dung "reused without anything new" ra khỏi For You, và tái phạm thì cả tài khoản bị loại (§5, §6). Nên giữ 2 kênh này nhưng nâng mức biến đổi, đừng nhân công thức dịch sát sang kênh khác.
3. **Ba kênh đang chạy bằng nội dung tự làm vừa chuyển sang reup (§5 lớp 3).**
   - Bé review: 3 ngày gần đây 50% bài là phim Trung Quốc vietsub.
   - @.bap.bi: từ 03/12 chuyển sang "Phim Ngắn Trung Quốc Vietsub"; post kit tự ghi "giữ nguyên hình và tiếng gốc".
   - Long Tâm: bài mới nhất «Quỷ Long Trở Về» là video Bilibili "giữ nguyên video gốc".

   Đây đúng là thay đổi báo cáo khuyên tránh.
4. **Hệ thống tự tạo bản trùng (§1 #5).** Trong 14 ngày, 112 video được đăng lên từ 2 kênh trở lên; chùm "Bé Ăn Ngon" lên tới 8 kênh. 45 lượt đăng là bản sao trên cùng nền tảng. Các cặp nhiều nhất:
   - linkgold88 → .bap.bi: 8
   - congchuanhofamily → Muse10Films: 7
   - Page 1409066022295137 → Công Chúa Nhỏ: 6

   Theo Meta, các bản đăng sau bị giảm phân phối.
5. **Có view nhưng không ra người theo dõi (§3).**
   - Facebook: 352 Reel, 40.140 view, nhưng chỉ **3 lượt chia sẻ** và gần như 0 lượt theo dõi.
   - Thần Y có số tập ở 94% bài nhưng 0% caption hẹn tập sau.
   - Chỉ Long Tâm có hẹn tập sau (44% bài).
6. **Lỗi kỹ thuật làm đứt nhịp series (§1 #4, §6 #3).** Trình duyệt Muse1 đang đăng nhập TikTok @linhdo19xx thay vì @linkgold88. AutoPost từ chối đăng (`wrong_account`) từ 20:16 ngày 03/12, nên Thần Y tập 23–24 đang bị kẹt.
7. **Không có kênh đang chạy nào bị nguội quá 3 ngày (§2).** Các kênh "nguội" đều là kênh anh đã dừng. Báo cáo có lưu ý về cửa sổ 28 ngày, nhưng chỉ YouTube cho số `views_28d`; trang Facebook không có số tương ứng để đo.

## Đã làm hôm nay

- **Tạm dừng toàn bộ việc bot giao cho Muse.**
  - Lúc 08:30: `muse_telebot/channel_plans.json` → `"profiles": []`. Bot đã ghi "⏹ Dừng kế hoạch kênh" cho Muse1/2/3/5/8/9; Muse4 đã dừng từ trước.
  - Mọi kế hoạch giờ ở trạng thái `paused`, nhớ `resume_stage=make`. Bot không nhờ video mới, không nhắc, không bỏ qua video, không gửi báo cáo 21h.
  - **Không nhắn gì vào chat của Muse.**
- **Các nguồn việc khác đã tắt sẵn, không cần làm gì:** quota đội (`per_day 0`, không còn task mở), dịch vụ khách (`enabled=false`), thử chủ đề (đã kết thúc), chiến dịch tương tác (không có chiến dịch đang chạy).
- **Vẫn chạy (chưa đụng tới):**
  - AutoPost đăng video đã duyệt còn trong hàng đợi: Muse1 19, Muse10 40, Muse2 11, Muse3 36, Muse4 10 (đã tắt tick), Muse5 4, Muse8 5, Muse9 6.
  - Tự duyệt, gửi cookie lúc 06:00, tự bấm Allow, trình quản lý trình duyệt.
  - Video Muse đang làm dở mà gửi lên thì bot vẫn nhận và duyệt.
- **Mở lại:** chép lại `profiles` từ `muse_telebot/channel_plans.before-pause-20261204.json` vào `channel_plans.json`. Bot sẽ chạy tiếp từ bước làm video.
- **Công cụ đánh giá mới:** `social_post/channel_audit.py` (chỉ đọc dữ liệu), test ở `social_post/test_channel_audit.py`. Phần từ "Số liệu toàn hệ thống" trở xuống do công cụ này sinh ra.

## Việc chờ anh quyết định (cập nhật 09:35)

1. ✅ **Đã dừng hẳn 3 Page lồng tiếng** (An Nhiên, Daily moment, Fantasy island) lúc 08:56:
   - Gỡ tag khỏi `post_map` → cất trong `paused_20261204`.
   - Thêm `topics_off`: Muse1/Muse3 `tieu-pham-gia-dinh`, Muse2 `douyin-long-tieng` + `meo-mit-quan-tra-da`, Muse8 `ky-ao-long-tieng`.
   - Bỏ An Nhiên khỏi `routes` của Muse1. Tắt tick Facebook của Muse2 và Muse8 (mỗi Muse chỉ có đúng Page bị dừng).
   - AutoPost đã chuyển 10 video đang chờ sang `khong_dang\` (Muse1 2, Muse2 5, Muse8 3).
   - Bản sao lưu: `social_post/data/backup_20261204_pause/post_map.json`.
2. **Đăng nhập lại TikTok @linkgold88** trong trình duyệt Muse1. Vẫn còn lỗi: đợt kiểm tra 09:07 vẫn thấy @linhdo19xx.
3. ✅ **Đã bỏ 2 tuyến đăng chéo.** Hai tuyến này chỉ chạy từ 21 tới 24/11, khi tag Thần Y còn gắn trên nhiều kênh; hiện không còn tag nào trùng trên cùng nền tảng. Phần còn sót là `routes` của Muse1 (dùng cho video không có chủ đề). Đã bỏ .bap.bi khỏi tuyến TikTok và HoangHonCinema khỏi tuyến YouTube; còn lại linkgold88 và congchuanhofamily. Hai kênh này vẫn nhận video «Quỷ kế của thần» theo tag. Các kênh đã bỏ được ghi trong `routes_paused_20261204`.
4. **Khi mở lại kế hoạch, sửa brief cho Muse:**
   - Viết lại lời và thêm bình luận/nhân vật dẫn của kênh thay vì dịch sát (§5, thang 2–3).
   - Đặt tên series, ghi số tập và hẹn giờ tập sau (§3 #1, §6).
   - Kênh hạng A/B chỉ khoảng 1 bài/ngày cho tới khi trạng thái sạch.
5. ✅ **Đã kiểm tra trạng thái từng kênh trên trình duyệt** — xem mục ngay dưới.

## Kết quả kiểm tra trạng thái từng kênh (04/12, 09:04–09:30)

Công cụ: `social_post/status_check.py --profile <Muse>`. Công cụ này chỉ đọc. Riêng Facebook phải chuyển sang tư cách Page, kiểm tra `facebook.com/me` khớp Page, rồi chuyển về trang cá nhân khi xong. Kết quả JSON và ảnh chụp nằm trong `social_post/data/status_check/`. Với TikTok, mỗi tài khoản đọc phần Phân tích của 3 video ít view nhất (trạng thái tài khoản chỉ có trong app).

**Kết luận chính**

1. **Không Page Facebook nào bị mất tư cách đề xuất hay dính vi phạm kiếm tiền**, kể cả 3 Page lồng tiếng. Vậy view thấp của các Page này là bị giảm phân phối **từng bài** (§1 #1/#3), chưa bị phạt cấp tài khoản (§1 #2). Dừng hôm nay là phòng ngừa, và các Page này vẫn dùng lại được nếu đăng nội dung tự làm.
2. **YouTube đã phạt thật nội dung không phải của mình (§5 lớp 1):**
   - 10 tập Thần Y bị **chặn vì thông báo bản quyền** (Content ID; không phải cảnh cáo vi phạm bản quyền): 5 trên @congchuanhofamily, 5 trên @Muse10Films.
   - 5 video Douyin trên @cuoixiuthoi.official bị chặn.
3. **"Bé Ăn" (video AI em bé ăn) bị gỡ vì vi phạm Nguyên tắc cộng đồng YouTube 7 lần**: 3 trên @tramvuimoingayvn, 4 trên @cuoixiuthoi.official. YouTube ghi đây là lần đầu nên chưa phạt cảnh báo; tái phạm sẽ thành cảnh cáo. Trên TikTok @quynhvit9287, video "Bé ăn cháo gà" bị **loại khỏi For You**. Chủ đề này đã nằm trong `topics_off` của Muse9 từ trước. Nhưng các bản đã đăng lên Page Facebook (Thỏ ngọc, Long Tâm, Daily love) vẫn còn. **Anh cân nhắc xoá các bản đó**; em chưa xoá gì.
4. **TikTok For You:** có video "Your video is not eligible for recommendation in the For You feed" trên @quynhvit9287, @chillthoima.official và @nhacthanghoa9 (2/3 video kiểm). Cả 3 kênh đều đã dừng hoặc tắt tự đăng từ trước, nên quyết định dừng là đúng. Ở các kênh đang chạy (@.bap.bi, @thailinhtinh) không có nhãn hạn chế.
5. **Chưa kiểm được:**
   - TikTok @linkgold88: trình duyệt Muse1 đang đăng nhập nhầm tài khoản.
   - Page Review phim (Muse9): tài khoản Muse9 không có Page này trong danh sách chuyển tư cách. Script dừng ở bước kiểm danh tính. Business Suite vẫn báo không có vi phạm kiếm tiền.

**Facebook** (Đề xuất Trang · vi phạm kiếm tiền)

| Page | Muse | Đề xuất Trang | Vi phạm kiếm tiền | Ghi chú |
|---|---|---|---|---|
| Daily moment | Muse2 | Được đề xuất | Không | đã dừng 04/12 |
| An Nhiên | Muse1 | Được đề xuất | Không | đã dừng 04/12 |
| Fantasy island | Muse8 | Được đề xuất | Không | đã dừng 04/12 |
| Công Chúa Nhỏ | Muse1 | Được đề xuất | Không | |
| Thỏ ngọc daily | Muse3 | Recommendable | No | |
| Bé review | Muse3 | Recommendable | No | |
| Daily love | Muse4 | Recommendable | No | kiếm tiền: Not yet eligible; tắt tự đăng |
| Xóm Ú Cười | Muse5 | Recommendable | No | |
| Long Tâm - Huyền Thoại Hồ Rồng | Muse9 | Được đề xuất | Không | |
| Review phim | Muse9 | **chưa kiểm được** | Không | không chuyển được tư cách |
| LinkLink | Muse10 | Được đề xuất | Không | kiếm tiền: chưa đủ điều kiện |

**TikTok** (tài khoản đang đăng nhập · nhãn trên 3 video ít view nhất)

| Tài khoản | Muse | Đăng nhập | Kết quả |
|---|---|---|---|
| @linkgold88 | Muse1 | **@linhdo19xx (sai)** | không kiểm được |
| @vitbau2468 | Muse2 | đúng | 3 video 0 view, không có nhãn (tắt tự đăng) |
| @quynhvit9287 | Muse3 | đúng | **1/3 không đủ điều kiện For You** (Bé ăn cháo gà) |
| @motchutbinhyen997 | Muse4 | đúng | 3 video 0 view, không có nhãn (tắt tự đăng) |
| @.bap.bi | Muse5 | đúng | không có nhãn |
| @chillthoima.official | Muse8 | đúng | **1/3 không đủ điều kiện For You** (đã dừng) |
| @nhacthanghoa9 | Muse9 | đúng | **2/3 không đủ điều kiện For You** (đã dừng) |
| @thailinhtinh | Muse10 | đúng | không có nhãn |

**YouTube** (thông báo trên Tổng quan · cột Hạn chế của Shorts)

| Kênh | Muse | Hạn chế |
|---|---|---|
| @congchuanhofamily | Muse1 | **5 tập Thần Y bị chặn** (Content ID); 1 video "Có thể bị hạn chế" (Con gái lén đổi rượu, 02/12) |
| @Muse10Films | Muse10 | **5 tập Thần Y bị chặn** (Content ID) |
| @tramvuimoingayvn | Muse2 | **3 video Bé Ăn bị gỡ** (Nguyên tắc cộng đồng); 2 video "Thông báo khác" (đã dừng) |
| @cuoixiuthoi.official | Muse3 | **5 bị chặn (claim) + 4 Bé Ăn bị gỡ** (đã dừng) |
| @NhacThangHoaMuse9 | Muse9 | 1 "Thông báo khác" (video 1.520 view) |
| @phoidocungthailinhtinh | Muse10 | 1 "Thông báo khác" |
| @tiemcuoi3d, @munvati, @QuỳnhCosmos, @HoangHonCinema | Muse4/5/8 | không có |

Ghi chú: LinkLink, @thailinhtinh và @phoidocungthailinhtinh là kênh cá nhân của Muse10, chỉ để tham khảo.

## Số liệu toàn hệ thống (14 ngày tới 08:38 04/12/2026)
- 747 lượt đăng (53/ngày) của 511 video; 112 video lên ≥ 2 kênh, tối đa 8 kênh/video.
- 45 lượt đăng là **bản sao cùng nền tảng** (video đã có trên kênh khác của hệ thống). Cặp nhiều nhất: tt:linkgold88 → tt:.bap.bi (8); yt:congchuanhofamily → yt:muse10films (7); fb:1409066022295137 → fb:1382166868321227 (6); yt:cuoikhongphanh → yt:cuoixiuthoi.official (3); fb:1442128355646444 → fb:1473333029192555 (2); yt:phoidocungthailinhtinh → yt:tiemcuoi3d (2).
- 17 kênh đang đăng, 6 kênh ≥ 50% video TQ lồng tiếng/vietsub.
- Facebook: 352 Reel đo được trong kỳ, 40,140 view, **3 lượt chia sẻ** (chia sẻ/gửi là tín hiệu nặng nhất cho người chưa theo dõi — §3).
- Xếp hạng: A Dừng đăng dạng hiện tại, kiểm tra trạng thái tài khoản ngay: 4 · B Đổi cách làm nội dung trước khi đăng tiếp: 4 · C Giữ, tối ưu hook / series / chuyển đổi: 7 · D Đẩy mạnh (nhân công thức): 2 · P Đã dừng / tắt tự đăng (chỉ dùng để quyết định mở lại): 12

## Bảng tổng hợp

| Hạng | Kênh | Muse giữ | Chủ đề | Bài | Trung vị view | 0 view (≥24h) | Lồng tiếng TQ | Bản sao | Theo dõi (±) | Follow/1K view |
|---|---|---|---|---|---|---|---|---|---|---|
| A | TikTok @linkgold88 | Muse1 | Thần Y | 18 (1.3/ngày) | 60.5 | 0/18 | 100% | 0% | 567 (+27) | 14.2 |
| A | Facebook An Nhiên | Muse1 | Tiểu Phẩm Gia Đình | 27 (1.9/ngày) | 4 | 10/43 | 100% | 0% | 24 (+17) | 1.1 |
| A | Facebook Daily moment | Muse2 | Douyin Lồng Tiếng, Mèo Mít Quán Trà Đá, Tiểu Phẩm Hài Trung Quốc | 47 (3.4/ngày) | 0 | 25/44 | 57% | 0% | 3 (+0) | 0.0 |
| A | Facebook Fantasy island | Muse8 | Kỳ Ảo Lồng Tiếng | 25 (1.8/ngày) | 0 | 6/21 | 100% | 0% | 1 (+1) | 0.3 |
| B | Facebook Long Tâm - Huyền Thoại Hồ Rồng | Muse9 | Huyền Thoại Hồ Rồng AI | 32 (2.3/ngày) | 145 | 2/31 | 3% | 6% | 4 (+3) | 0.7 |
| B | Facebook Bé review | Muse3 | Khoa Học Dễ Hiểu, Phim Ngắn Trung Quốc Vietsub | 14 (1/ngày) | 141 | 0/13 | 7% | 0% | 2 (+2) | 1.5 |
| B | TikTok @.bap.bi | Muse5 | Quỷ kế của thần, Phim Ngắn Trung Quốc Vietsub | 36 (2.6/ngày) | 5 | 0/36 | 25% | 22% | 368 (-2) | -1.4 |
| B | YouTube @Muse10Films | Muse10 | Hành Động Lồng Tiếng, Phim Ngắn Trung Quốc Vietsub | 10 (0.7/ngày) | 4.5 | 2/10 | 100% | 70% | 7 (+7) | 2.1 |
| C | Facebook Xóm Ú Cười | Muse5 | Mun và Tí | 4 (0.3/ngày) | 166 | 1/1 | 0% | 0% | 0 (+0) | 0.0 |
| C | YouTube @phoidocungthailinhtinh | Muse10 | Phối đồ cùng thailinhtinh | 49 (3.5/ngày) | 105.5 | 1/42 | 0% | 0% | 39 (+13) | 1.2 |
| C | Facebook Công Chúa Nhỏ | Muse1 | Công Chúa Nhỏ 3D, Hoàng Nhật Trầm Ảnh | 29 (2.1/ngày) | 95 | 2/22 | 24% | 21% | 2 (+2) | 0.4 |
| C | Facebook Thỏ ngọc daily | Muse3 | Nhật Ký Thỏ Ngọc AI, Mẹ con nằm trên giường tâm sự trước giờ ngủ, con gái xin mẹ, Hai thí sinh đi thi như đi nhà hàng, gọi món là các dạng câu | 44 (3.1/ngày) | 80 | 12/41 | 20% | 9% | 1 (+0) | 0.0 |
| C | Facebook LinkLink | Muse10 | Phối đồ cùng thailinhtinh | 49 (3.5/ngày) | 24 | 2/49 | 0% | 0% | 51 (+4) | 1.2 |
| C | YouTube @munvati | Muse5 | Mun và Tí | 3 (0.2/ngày) | 0 | 0/0 | 0% | 0% | 0 (+0) | 0.0 |
| C | YouTube @HoangHonCinema | Muse8 | Quỷ kế của thần | 0 (0/ngày) | – | 0/0 | – | – | 0 (+0) | – |
| D | YouTube @congchuanhofamily | Muse1 | Chị Em Lầy Lội | 28 (2/ngày) | 867 | 7/28 | 75% | 4% | 12 (+12) | 1.1 |
| D | TikTok @thailinhtinh | Muse10 | Phối đồ cùng thailinhtinh | 47 (3.4/ngày) | 155 | 0/48 | 0% | 0% | 311 (+293) | 14.5 |
| P | Facebook Daily love | Muse4 | Tình Yêu Hằng Ngày | 49 (3.5/ngày) | 18 | 14/48 | 2% | 6% | 0 (+0) | 0.0 |
| P | TikTok @chillthoima.official | Muse8 | – | 19 (1.4/ngày) | 3 | 2/19 | 100% | 0% | 9 (+1) | 18.2 |
| P | TikTok @motchutbinhyen997 | Muse4 | Bình Yên Mỗi Ngày, Hoàng Nhật Trầm Ảnh | 44 (3.1/ngày) | 2.5 | 23/44 | 0% | 0% | 6 (+1) | 0.6 |
| P | YouTube @tiemcuoi3d | Muse4 | Tiểu Phẩm Hài Trung Quốc | 14 (1/ngày) | 1 | 1/14 | 0% | 14% | 14 (+3) | 25.4 |
| P | TikTok @nhacthanghoa9 | Muse9 | – | 17 (1.2/ngày) | 1 | 9/17 | 18% | 0% | 1 (+0) | 0.0 |
| P | YouTube @NhacThangHoaMuse9 | Muse9 | Nhạc Hoa Hát Mộc Vietsub, Nhạc Hoa Hát Mộc | 7 (0.5/ngày) | 1 | 1/7 | 43% | 0% | 9 (+9) | 1.8 |
| P | TikTok @vitbau2468 | Muse2 | Tiểu Phẩm Hài Trung Quốc | 19 (1.4/ngày) | 0 | 19/19 | 0% | 0% | 0 (+0) | – |
| P | YouTube @tramvuimoingayvn | Muse2 | Hoàng Nhật Trầm Ảnh | 38 (2.7/ngày) | 0 | 14/30 | 42% | 5% | 11 (+1) | 1.1 |
| P | TikTok @quynhvit9287 | Muse3 | artist | 4 (0.3/ngày) | 0 | 4/4 | 0% | 50% | 2 (+0) | – |
| P | YouTube @cuoixiuthoi.official | Muse3 | – | 10 (0.7/ngày) | 0 | 9/9 | 60% | 40% | 0 (+0) | – |
| P | YouTube @QuỳnhCosmos | Muse8 | – | 18 (1.3/ngày) | 0 | 14/18 | 28% | 0% | 1 (+0) | 0.0 |
| P | Facebook Review phim | Muse9 | Quỷ kế của thần | 0 (0/ngày) | 0 | 0/0 | – | – | 4 (+0) | – |

## Chi tiết từng kênh

### A. Dừng đăng dạng hiện tại, kiểm tra trạng thái tài khoản ngay (4)

#### [A] TikTok · @linkgold88 — Muse1
- Chủ đề: Thần Y
- 14 ngày: 18 bài (1.3/ngày); bài cuối cách 1.1 ngày; nghỉ dài nhất 2.9 ngày
- View: trung vị 60.5 (10 bài mới nhất), bài tốt nhất 529 «Thần y xuống núi va phải nữ tổng tài ngồi xe lăn, một kim chữa khỏi hà»; 0/18 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 100% · "giữ nguyên gốc" 0% · bản sao kênh khác 0% · có số tập 94% · hẹn tập sau 0%
- Theo dõi: 567 (+27 / 14 ngày, 14.15 / 1.000 view)
- Chẩn đoán: Đo lỗi: 2026-12-04T08:00: RuntimeError: TikTok dang dang nhap @linhdo19xx, khong phai @linkgold88 (§1 #4); 100% bài là video TQ lồng tiếng/phụ đề → rủi ro unoriginal cao (TikTok FYF) (§5)
- Việc cần làm:
  1. Sửa đăng nhập/checkpoint trên trình duyệt Muse trước; số liệu kênh này chưa đáng tin.
  2. TikTok Studio → Account check + thanh cảnh báo Analytics từng video; có nút Appeal thì kháng nghị, KHÔNG xoá–đăng lại (§6).
  3. Bỏ kiểu dịch sát + đọc lại: viết lại lời thoại theo văn hoá Việt, thêm mở/kết bình luận của kênh, dựng lại nhịp/thứ tự cảnh; tốt nhất có người dẫn/nhân vật dẫn của kênh (§5 thang 2–3).
  4. Series (94% bài có số tập) nhưng chỉ 0% caption hẹn tập sau: mỗi tập hook riêng + recap 1 câu + cliffhanger + giờ ra tập cố định; Playlist/ghim tập 1 (§6).

#### [A] Facebook · An Nhiên — Muse1
- Chủ đề: Tiểu Phẩm Gia Đình
- 14 ngày: 27 bài (1.9/ngày); bài cuối cách 0.0 ngày; nghỉ dài nhất 4.9 ngày
- View: trung vị 4 (10 bài mới nhất), bài tốt nhất 7.7K; 10/43 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 100% · "giữ nguyên gốc" 0% · bản sao kênh khác 0% · có số tập 0% · hẹn tập sau 0%
- Theo dõi: 24 (+17 / 14 ngày, 1.13 / 1.000 view)
- Chẩn đoán: 100% bài là video TQ lồng tiếng/phụ đề → rủi ro unoriginal cao (Meta) (§5); trung vị 4 view sau ≥ 8 bài → thua vòng phân phối thử nghiệm (hook 3 giây, giữ chân) (§1 #3 / §3)
- Việc cần làm:
  1. Mở Page Status (Settings → Page setup → Page Status) + post insights của Reel 0 view + Support home; bị cờ sai thì Request review (§1).
  2. Bỏ kiểu dịch sát + đọc lại: viết lại lời thoại theo văn hoá Việt, thêm mở/kết bình luận của kênh, dựng lại nhịp/thứ tự cảnh; tốt nhất có người dẫn/nhân vật dẫn của kênh (§5 thang 2–3).
  3. Xem retention 3 giây đầu trong Analytics: mở bằng khoảnh khắc gây tò mò nhất, chữ hook lớn nêu xung đột, bỏ intro/logo; đổi công thức nếu 14 ngày tới vẫn < 10 view (§1 #3, §3 #3).
  4. Chưa có series: đặt tên format cố định + số tập trên hình và caption, hẹn tập sau (§3 #1).

#### [A] Facebook · Daily moment — Muse2
- Chủ đề: Douyin Lồng Tiếng, Mèo Mít Quán Trà Đá, Tiểu Phẩm Hài Trung Quốc
- 14 ngày: 47 bài (3.4/ngày); bài cuối cách 0.0 ngày; nghỉ dài nhất 2.2 ngày
- View: trung vị 0 (10 bài mới nhất), bài tốt nhất 436 «Ngày đầu đi làm giáo viên mầm non của Vịt Bầu: vẽ con vịt lên bảng mà »; 25/44 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 57% · "giữ nguyên gốc" 0% · bản sao kênh khác 0% · có số tập 4% · hẹn tập sau 0%
- Theo dõi: 3 (+0 / 14 ngày, 0.00 / 1.000 view)
- Chẩn đoán: 57% bài là video TQ lồng tiếng/phụ đề → rủi ro unoriginal cao (Meta) (§5); 25/44 bài ≥24h 0 view → bị cờ/thua vòng thử nghiệm từng bài (§1 #1/#3); 3,362 view nhưng +0 theo dõi (0.00/1.000 view) → view không thành follower (§3)
- Việc cần làm:
  1. Mở Page Status (Settings → Page setup → Page Status) + post insights của Reel 0 view + Support home; bị cờ sai thì Request review (§1).
  2. Bỏ kiểu dịch sát + đọc lại: viết lại lời thoại theo văn hoá Việt, thêm mở/kết bình luận của kênh, dựng lại nhịp/thứ tự cảnh; tốt nhất có người dẫn/nhân vật dẫn của kênh (§5 thang 2–3).
  3. Chuyển đổi: bio 1 dòng (đăng gì, cho ai, giờ nào), ghim 3 bài, CTA gắn tập sau (§3).
  4. Chưa có series: đặt tên format cố định + số tập trên hình và caption, hẹn tập sau (§3 #1).

#### [A] Facebook · Fantasy island — Muse8
- Chủ đề: Kỳ Ảo Lồng Tiếng
- 14 ngày: 25 bài (1.8/ngày); bài cuối cách 0.0 ngày; nghỉ dài nhất 4.5 ngày
- View: trung vị 0 (10 bài mới nhất), bài tốt nhất 2.5K «Thắt lưng đinh tán mà không sợ cứa eo? 😎 Bản lồng tiếng Việt video rev»; 6/21 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 100% · "giữ nguyên gốc" 0% · bản sao kênh khác 0% · có số tập 0% · hẹn tập sau 4%
- Theo dõi: 1 (+1 / 14 ngày, 0.31 / 1.000 view)
- Chẩn đoán: 100% bài là video TQ lồng tiếng/phụ đề → rủi ro unoriginal cao (Meta) (§5); trung vị 0 view sau ≥ 8 bài → thua vòng phân phối thử nghiệm (hook 3 giây, giữ chân) (§1 #3 / §3); 3,177 view nhưng +1 theo dõi (0.31/1.000 view) → view không thành follower (§3)
- Việc cần làm:
  1. Mở Page Status (Settings → Page setup → Page Status) + post insights của Reel 0 view + Support home; bị cờ sai thì Request review (§1).
  2. Bỏ kiểu dịch sát + đọc lại: viết lại lời thoại theo văn hoá Việt, thêm mở/kết bình luận của kênh, dựng lại nhịp/thứ tự cảnh; tốt nhất có người dẫn/nhân vật dẫn của kênh (§5 thang 2–3).
  3. Xem retention 3 giây đầu trong Analytics: mở bằng khoảnh khắc gây tò mò nhất, chữ hook lớn nêu xung đột, bỏ intro/logo; đổi công thức nếu 14 ngày tới vẫn < 10 view (§1 #3, §3 #3).
  4. Chuyển đổi: bio 1 dòng (đăng gì, cho ai, giờ nào), ghim 3 bài, CTA gắn tập sau (§3).
  5. Chưa có series: đặt tên format cố định + số tập trên hình và caption, hẹn tập sau (§3 #1).

### B. Đổi cách làm nội dung trước khi đăng tiếp (4)

#### [B] Facebook · Long Tâm - Huyền Thoại Hồ Rồng — Muse9
- Chủ đề: Huyền Thoại Hồ Rồng AI
- 14 ngày: 32 bài (2.3/ngày); bài cuối cách 0.6 ngày; nghỉ dài nhất 2.3 ngày
- View: trung vị 145 (10 bài mới nhất), bài tốt nhất 422 «Bé rồng Long Tâm tập phun lửa lần đầu mà hắt hơi một cái cháy luôn nồi»; 2/31 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 3% · "giữ nguyên gốc" 3% · bản sao kênh khác 6% · có số tập 69% · hẹn tập sau 44%
- Theo dõi: 4 (+3 / 14 ngày, 0.69 / 1.000 view)
- Chẩn đoán: 3% post kit tự ghi "giữ nguyên video gốc" (§5 lớp 3); 4,326 view nhưng +3 theo dõi (0.69/1.000 view) → view không thành follower (§3)
- Bản gốc nằm ở: fb:1473333029192555
- Việc cần làm:
  1. Bỏ kiểu dịch sát + đọc lại: viết lại lời thoại theo văn hoá Việt, thêm mở/kết bình luận của kênh, dựng lại nhịp/thứ tự cảnh; tốt nhất có người dẫn/nhân vật dẫn của kênh (§5 thang 2–3).
  2. Chuyển đổi: bio 1 dòng (đăng gì, cho ai, giờ nào), ghim 3 bài, CTA gắn tập sau (§3).
  3. Series (69% bài có số tập) nhưng chỉ 44% caption hẹn tập sau: mỗi tập hook riêng + recap 1 câu + cliffhanger + giờ ra tập cố định; Playlist/ghim tập 1 (§6).

#### [B] Facebook · Bé review — Muse3
- Chủ đề: Khoa Học Dễ Hiểu, Phim Ngắn Trung Quốc Vietsub
- 14 ngày: 14 bài (1/ngày); bài cuối cách 0.9 ngày; nghỉ dài nhất 2.1 ngày
- View: trung vị 141 (10 bài mới nhất), bài tốt nhất 275; 0/13 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 7% · "giữ nguyên gốc" 7% · bản sao kênh khác 0% · có số tập 0% · hẹn tập sau 0%
- Theo dõi: 2 (+2 / 14 ngày, 1.46 / 1.000 view)
- Chẩn đoán: 3 ngày gần đây 50% bài đã chuyển sang video TQ lồng tiếng/vietsub (cả kỳ 7%) → đang đi vào vùng rủi ro (§5); 7% post kit tự ghi "giữ nguyên video gốc" (§5 lớp 3)
- Việc cần làm:
  1. Bỏ kiểu dịch sát + đọc lại: viết lại lời thoại theo văn hoá Việt, thêm mở/kết bình luận của kênh, dựng lại nhịp/thứ tự cảnh; tốt nhất có người dẫn/nhân vật dẫn của kênh (§5 thang 2–3).
  2. Chưa có series: đặt tên format cố định + số tập trên hình và caption, hẹn tập sau (§3 #1).

#### [B] TikTok · @.bap.bi — Muse5
- Chủ đề: Quỷ kế của thần, Phim Ngắn Trung Quốc Vietsub
- 14 ngày: 36 bài (2.6/ngày); bài cuối cách 0.9 ngày; nghỉ dài nhất 2.2 ngày
- View: trung vị 5 (10 bài mới nhất), bài tốt nhất 241 «Cửu Cửu về nhà trời sập luôn! Chị ăn hết đồ ăn vặt còn bịa chuyện 😂 #P»; 0/36 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 25% · "giữ nguyên gốc" 3% · bản sao kênh khác 22% · có số tập 22% · hẹn tập sau 0%
- Theo dõi: 368 (-2 / 14 ngày, -1.41 / 1.000 view)
- Chẩn đoán: 3% post kit tự ghi "giữ nguyên video gốc" (§5 lớp 3); trung vị 5 view sau ≥ 8 bài → thua vòng phân phối thử nghiệm (hook 3 giây, giữ chân) (§1 #3 / §3)
- Bản gốc nằm ở: tt:linkgold88
- Việc cần làm:
  1. Bỏ kiểu dịch sát + đọc lại: viết lại lời thoại theo văn hoá Việt, thêm mở/kết bình luận của kênh, dựng lại nhịp/thứ tự cảnh; tốt nhất có người dẫn/nhân vật dẫn của kênh (§5 thang 2–3).
  2. Xem retention 3 giây đầu trong Analytics: mở bằng khoảnh khắc gây tò mò nhất, chữ hook lớn nêu xung đột, bỏ intro/logo; đổi công thức nếu 14 ngày tới vẫn < 10 view (§1 #3, §3 #3).
  3. Chưa có series: đặt tên format cố định + số tập trên hình và caption, hẹn tập sau (§3 #1).

#### [B] YouTube · @Muse10Films — Muse10
- Chủ đề: Hành Động Lồng Tiếng, Phim Ngắn Trung Quốc Vietsub
- 14 ngày: 10 bài (0.7/ngày); bài cuối cách 0.9 ngày; nghỉ dài nhất 7.2 ngày
- View: trung vị 4.5 (10 bài mới nhất), bài tốt nhất 1.4K «Quyền Vương Xuất Kích: trùm áo đỏ muốn Bùi Phong chết tại nơi yêu quý »; 2/10 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 100% · "giữ nguyên gốc" 10% · bản sao kênh khác 70% · có số tập 80% · hẹn tập sau 40%
- Theo dõi: 7 (+7 / 14 ngày, 2.08 / 1.000 view)
- Chẩn đoán: 100% bài là video TQ lồng tiếng/phụ đề → YouTube có chính sách reused content riêng (báo cáo không đo YouTube) (§5 (suy rộng)); 10% post kit tự ghi "giữ nguyên video gốc" (§5 lớp 3); 70% bài là bản sao video đã đăng trước ở kênh khác (§1 #5)
- Bản gốc nằm ở: yt:congchuanhofamily
- Việc cần làm:
  1. YouTube Studio → kiểm tra cảnh báo bản quyền/Content ID và lượt hiển thị Shorts feed của các bài 0 view (ngoài phạm vi báo cáo, áp logic §1).
  2. Bỏ kiểu dịch sát + đọc lại: viết lại lời thoại theo văn hoá Việt, thêm mở/kết bình luận của kênh, dựng lại nhịp/thứ tự cảnh; tốt nhất có người dẫn/nhân vật dẫn của kênh (§5 thang 2–3).
  3. Ngừng đăng cùng 1 file lên nhiều kênh: mỗi kênh 1 bản dựng riêng (hook, cắt, lời dẫn khác), hoặc chỉ kênh mạnh nhất đăng (§1 #5).
  4. Series (80% bài có số tập) nhưng chỉ 40% caption hẹn tập sau: mỗi tập hook riêng + recap 1 câu + cliffhanger + giờ ra tập cố định; Playlist/ghim tập 1 (§6).

### C. Giữ, tối ưu hook / series / chuyển đổi (7)

#### [C] Facebook · Xóm Ú Cười — Muse5
- Chủ đề: Mun và Tí
- 14 ngày: 4 bài (0.3/ngày); bài cuối cách 0.0 ngày; nghỉ dài nhất 0.8 ngày
- View: trung vị 166 (10 bài mới nhất), bài tốt nhất 225; 1/1 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 0% · "giữ nguyên gốc" 0% · bản sao kênh khác 0% · có số tập 0% · hẹn tập sau 0%
- Theo dõi: 0 (+0 / 14 ngày, 0.00 / 1.000 view)

#### [C] YouTube · @phoidocungthailinhtinh — Muse10
- Chủ đề: Phối đồ cùng thailinhtinh
- 14 ngày: 49 bài (3.5/ngày); bài cuối cách 0.1 ngày; nghỉ dài nhất 1.9 ngày
- View: trung vị 105.5 (10 bài mới nhất), bài tốt nhất 1.3K «3 Outfit Phối Với Quần Dài Đi Làm Vừa Sang Vừa Thanh Lịch»; 1/42 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 0% · "giữ nguyên gốc" 0% · bản sao kênh khác 0% · có số tập 0% · hẹn tập sau 0%
- Theo dõi: 39 (+13 / 14 ngày, 1.16 / 1.000 view)
- Việc cần làm:
  1. Chưa có series: đặt tên format cố định + số tập trên hình và caption, hẹn tập sau (§3 #1).

#### [C] Facebook · Công Chúa Nhỏ — Muse1
- Chủ đề: Công Chúa Nhỏ 3D, Hoàng Nhật Trầm Ảnh
- 14 ngày: 29 bài (2.1/ngày); bài cuối cách 0.0 ngày; nghỉ dài nhất 3.2 ngày
- View: trung vị 95 (10 bài mới nhất), bài tốt nhất 1.3K «Bé Dỗi Bố: Con Không Quan Trọng Bằng Xe Của Bố Sao! Mẹ bảo xuống xe, M»; 2/22 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 24% · "giữ nguyên gốc" 0% · bản sao kênh khác 21% · có số tập 24% · hẹn tập sau 14%
- Theo dõi: 2 (+2 / 14 ngày, 0.35 / 1.000 view)
- Chẩn đoán: 5,653 view nhưng +2 theo dõi (0.35/1.000 view) → view không thành follower (§3)
- Bản gốc nằm ở: fb:1409066022295137
- Việc cần làm:
  1. Chuyển đổi: bio 1 dòng (đăng gì, cho ai, giờ nào), ghim 3 bài, CTA gắn tập sau (§3).
  2. Chưa có series: đặt tên format cố định + số tập trên hình và caption, hẹn tập sau (§3 #1).

#### [C] Facebook · Thỏ ngọc daily — Muse3
- Chủ đề: Nhật Ký Thỏ Ngọc AI, Mẹ con nằm trên giường tâm sự trước giờ ngủ, con gái xin mẹ, Hai thí sinh đi thi như đi nhà hàng, gọi món là các dạng câu
- 14 ngày: 44 bài (3.1/ngày); bài cuối cách 0.1 ngày; nghỉ dài nhất 2.3 ngày
- View: trung vị 80 (10 bài mới nhất), bài tốt nhất 243; 12/41 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 20% · "giữ nguyên gốc" 0% · bản sao kênh khác 9% · có số tập 0% · hẹn tập sau 7%
- Theo dõi: 1 (+0 / 14 ngày, 0.00 / 1.000 view)
- Bản gốc nằm ở: fb:1442128355646444, fb:1473333029192555
- Việc cần làm:
  1. Chưa có series: đặt tên format cố định + số tập trên hình và caption, hẹn tập sau (§3 #1).

#### [C] Facebook · LinkLink — Muse10
- Chủ đề: Phối đồ cùng thailinhtinh
- 14 ngày: 49 bài (3.5/ngày); bài cuối cách 0.0 ngày; nghỉ dài nhất 1.9 ngày
- View: trung vị 24 (10 bài mới nhất), bài tốt nhất 212 «Chân váy dài phối đi làm sao để thật thanh lịch và quyến rũ? Thái Linh»; 2/49 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 0% · "giữ nguyên gốc" 0% · bản sao kênh khác 0% · có số tập 0% · hẹn tập sau 0%
- Theo dõi: 51 (+4 / 14 ngày, 1.16 / 1.000 view)
- Việc cần làm:
  1. Chưa có series: đặt tên format cố định + số tập trên hình và caption, hẹn tập sau (§3 #1).

#### [C] YouTube · @munvati — Muse5
- Chủ đề: Mun và Tí
- 14 ngày: 3 bài (0.2/ngày); bài cuối cách 0.0 ngày; nghỉ dài nhất 0.8 ngày
- View: trung vị 0 (10 bài mới nhất), bài tốt nhất 1 «Mun Đi Câu Cá»; 0/0 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 0% · "giữ nguyên gốc" 0% · bản sao kênh khác 0% · có số tập 0% · hẹn tập sau 0%
- Theo dõi: 0 (+0 / 14 ngày, 0.00 / 1.000 view)

#### [C] YouTube · @HoangHonCinema — Muse8
- Chủ đề: Quỷ kế của thần
- 14 ngày: 0 bài (0/ngày); bài cuối cách – ngày; nghỉ dài nhất – ngày
- View: trung vị – (10 bài mới nhất), bài tốt nhất –; 0/0 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ – · "giữ nguyên gốc" – · bản sao kênh khác – · có số tập – · hẹn tập sau –
- Theo dõi: 0 (+0 / 14 ngày, – / 1.000 view)

### D. Đẩy mạnh (nhân công thức) (2)

#### [D] YouTube · @congchuanhofamily — Muse1
- Chủ đề: Chị Em Lầy Lội
- 14 ngày: 28 bài (2/ngày); bài cuối cách 1.9 ngày; nghỉ dài nhất 2.4 ngày
- View: trung vị 867 (10 bài mới nhất), bài tốt nhất 1.5K «Cửu Cửu Nhịn Ăn, Gói Đùi Gà Trong Tất Mang Về Cho Mẹ!»; 7/28 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 75% · "giữ nguyên gốc" 0% · bản sao kênh khác 4% · có số tập 25% · hẹn tập sau 14%
- Theo dõi: 12 (+12 / 14 ngày, 1.06 / 1.000 view)
- Chẩn đoán: 75% bài là video TQ lồng tiếng/phụ đề → YouTube có chính sách reused content riêng (báo cáo không đo YouTube) (§5 (suy rộng))
- Bản gốc nằm ở: yt:muse10films
- Việc cần làm:
  1. YouTube Studio → kiểm tra cảnh báo bản quyền/Content ID và lượt hiển thị Shorts feed của các bài 0 view (ngoài phạm vi báo cáo, áp logic §1).
  2. Bỏ kiểu dịch sát + đọc lại: viết lại lời thoại theo văn hoá Việt, thêm mở/kết bình luận của kênh, dựng lại nhịp/thứ tự cảnh; tốt nhất có người dẫn/nhân vật dẫn của kênh (§5 thang 2–3).
  3. Chưa có series: đặt tên format cố định + số tập trên hình và caption, hẹn tập sau (§3 #1).

#### [D] TikTok · @thailinhtinh — Muse10
- Chủ đề: Phối đồ cùng thailinhtinh
- 14 ngày: 47 bài (3.4/ngày); bài cuối cách 0.0 ngày; nghỉ dài nhất 1.9 ngày
- View: trung vị 155 (10 bài mới nhất), bài tốt nhất 11K «U30+ không thích mặc váy đi làm thì phối sao cho vừa trẻ vừa sang? Xem»; 0/48 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 0% · "giữ nguyên gốc" 0% · bản sao kênh khác 0% · có số tập 0% · hẹn tập sau 0%
- Theo dõi: 311 (+293 / 14 ngày, 14.53 / 1.000 view)
- Việc cần làm:
  1. Chưa có series: đặt tên format cố định + số tập trên hình và caption, hẹn tập sau (§3 #1).

### P. Đã dừng / tắt tự đăng (chỉ dùng để quyết định mở lại) (12)

#### [P] Facebook · Daily love — Muse4
- Chủ đề: Tình Yêu Hằng Ngày · **tắt tự đăng**
- 14 ngày: 49 bài (3.5/ngày); bài cuối cách 2.0 ngày; nghỉ dài nhất 2.3 ngày
- View: trung vị 18 (10 bài mới nhất), bài tốt nhất 206; 14/48 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 2% · "giữ nguyên gốc" 0% · bản sao kênh khác 6% · có số tập 0% · hẹn tập sau 0%
- Theo dõi: 0 (+0 / 14 ngày, 0.00 / 1.000 view)
- Bản gốc nằm ở: fb:1420330244497385, fb:1442128355646444

#### [P] TikTok · @chillthoima.official — Muse8
- Chủ đề: không có (không nhận video mới) · **chủ tạm dừng**
- 14 ngày: 19 bài (1.4/ngày); bài cuối cách 2.8 ngày; nghỉ dài nhất 2.8 ngày
- View: trung vị 3 (10 bài mới nhất), bài tốt nhất 10 «Làm vườn ngủ quên giữa luống hoa, vịt con tặng hoa hướng dương 😂 #capy»; 2/19 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 100% · "giữ nguyên gốc" 0% · bản sao kênh khác 0% · có số tập 5% · hẹn tập sau 5%
- Theo dõi: 9 (+1 / 14 ngày, 18.18 / 1.000 view)
- Chẩn đoán: 100% bài là video TQ lồng tiếng/phụ đề → rủi ro unoriginal cao (TikTok FYF) (§5)
- Việc cần làm:
  1. TikTok Studio → Account check + thanh cảnh báo Analytics từng video; có nút Appeal thì kháng nghị, KHÔNG xoá–đăng lại (§6).
  2. Bỏ kiểu dịch sát + đọc lại: viết lại lời thoại theo văn hoá Việt, thêm mở/kết bình luận của kênh, dựng lại nhịp/thứ tự cảnh; tốt nhất có người dẫn/nhân vật dẫn của kênh (§5 thang 2–3).

#### [P] TikTok · @motchutbinhyen997 — Muse4
- Chủ đề: Bình Yên Mỗi Ngày, Hoàng Nhật Trầm Ảnh · **tắt tự đăng**
- 14 ngày: 44 bài (3.1/ngày); bài cuối cách 2.0 ngày; nghỉ dài nhất 4.8 ngày
- View: trung vị 2.5 (10 bài mới nhất), bài tốt nhất 180; 23/44 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 0% · "giữ nguyên gốc" 0% · bản sao kênh khác 0% · có số tập 0% · hẹn tập sau 0%
- Theo dõi: 6 (+1 / 14 ngày, 0.58 / 1.000 view)
- Chẩn đoán: 23/44 bài ≥24h 0 view → bị cờ/thua vòng thử nghiệm từng bài (§1 #1/#3)
- Việc cần làm:
  1. TikTok Studio → Account check + thanh cảnh báo Analytics từng video; có nút Appeal thì kháng nghị, KHÔNG xoá–đăng lại (§6).

#### [P] YouTube · @tiemcuoi3d — Muse4
- Chủ đề: Tiểu Phẩm Hài Trung Quốc · **tắt tự đăng**
- 14 ngày: 14 bài (1/ngày); bài cuối cách 7.1 ngày; nghỉ dài nhất 7.1 ngày
- View: trung vị 1 (10 bài mới nhất), bài tốt nhất 4.6K «Bố Chuẩn Bị Đi Làm, Con Gái Giấu Chìa Khóa Xe Rồi Ra Điều Kiện!»; 1/14 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 0% · "giữ nguyên gốc" 0% · bản sao kênh khác 14% · có số tập 0% · hẹn tập sau 0%
- Theo dõi: 14 (+3 / 14 ngày, 25.42 / 1.000 view)
- Bản gốc nằm ở: yt:phoidocungthailinhtinh

#### [P] TikTok · @nhacthanghoa9 — Muse9
- Chủ đề: không có (không nhận video mới) · **chủ tạm dừng**
- 14 ngày: 17 bài (1.2/ngày); bài cuối cách 5.0 ngày; nghỉ dài nhất 5.0 ngày
- View: trung vị 1 (10 bài mới nhất), bài tốt nhất 2 «Nhạc Lo-Fi Nhẹ Cho 20 Giờ Tối Thư Giãn 🎧 Đèn vàng, phòng ấm, mưa ngoài»; 9/17 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 18% · "giữ nguyên gốc" 18% · bản sao kênh khác 0% · có số tập 6% · hẹn tập sau 0%
- Theo dõi: 1 (+0 / 14 ngày, 0.00 / 1.000 view)
- Chẩn đoán: 18% post kit tự ghi "giữ nguyên video gốc" (§5 lớp 3); 9/17 bài ≥24h 0 view → bị cờ/thua vòng thử nghiệm từng bài (§1 #1/#3)
- Việc cần làm:
  1. TikTok Studio → Account check + thanh cảnh báo Analytics từng video; có nút Appeal thì kháng nghị, KHÔNG xoá–đăng lại (§6).
  2. Bỏ kiểu dịch sát + đọc lại: viết lại lời thoại theo văn hoá Việt, thêm mở/kết bình luận của kênh, dựng lại nhịp/thứ tự cảnh; tốt nhất có người dẫn/nhân vật dẫn của kênh (§5 thang 2–3).

#### [P] YouTube · @NhacThangHoaMuse9 — Muse9
- Chủ đề: Nhạc Hoa Hát Mộc Vietsub, Nhạc Hoa Hát Mộc
- 14 ngày: 7 bài (0.5/ngày); bài cuối cách 5.0 ngày; nghỉ dài nhất 5.0 ngày
- View: trung vị 1 (10 bài mới nhất), bài tốt nhất 3.5K «Có Chút Ngọt Vietsub - Tiểu Thư Tử hát mộc dưới trời xanh»; 1/7 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 43% · "giữ nguyên gốc" 43% · bản sao kênh khác 0% · có số tập 14% · hẹn tập sau 14%
- Theo dõi: 9 (+9 / 14 ngày, 1.79 / 1.000 view)
- Chẩn đoán: 43% post kit tự ghi "giữ nguyên video gốc" (§5 lớp 3); 5 ngày chưa có bài mới → trang nguội (§2)
- Việc cần làm:
  1. Bỏ kiểu dịch sát + đọc lại: viết lại lời thoại theo văn hoá Việt, thêm mở/kết bình luận của kênh, dựng lại nhịp/thứ tự cảnh; tốt nhất có người dẫn/nhân vật dẫn của kênh (§5 thang 2–3).
  2. Hồi sức: 1 bài/ngày × 14 ngày, làm phần tiếp/biến thể của bài từng thắng, đo views/ngày (§2).
  3. Chưa có series: đặt tên format cố định + số tập trên hình và caption, hẹn tập sau (§3 #1).

#### [P] TikTok · @vitbau2468 — Muse2
- Chủ đề: Tiểu Phẩm Hài Trung Quốc · **tắt tự đăng**
- 14 ngày: 19 bài (1.4/ngày); bài cuối cách 10.7 ngày; nghỉ dài nhất 10.7 ngày
- View: trung vị 0 (10 bài mới nhất), bài tốt nhất 0 «Bố ngủ gật trên sofa, con gái lén trang điểm cho Bố — tỉnh dậy Bố khen»; 19/19 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 0% · "giữ nguyên gốc" 0% · bản sao kênh khác 0% · có số tập 0% · hẹn tập sau 0%
- Theo dõi: 0 (+0 / 14 ngày, – / 1.000 view)
- Chẩn đoán: 19/19 bài ≥24h vẫn 0 view → nghi mất tư cách đề xuất cấp tài khoản (§1 #2 / §6 #1)
- Việc cần làm:
  1. TikTok Studio → Account check + thanh cảnh báo Analytics từng video; có nút Appeal thì kháng nghị, KHÔNG xoá–đăng lại (§6).

#### [P] YouTube · @tramvuimoingayvn — Muse2
- Chủ đề: Hoàng Nhật Trầm Ảnh · **chủ tạm dừng**
- 14 ngày: 38 bài (2.7/ngày); bài cuối cách 2.0 ngày; nghỉ dài nhất 2.0 ngày
- View: trung vị 0 (10 bài mới nhất), bài tốt nhất 1.6K «Hôm nay ăn bánh nếp đường đỏ | Maoziqi»; 14/30 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 42% · "giữ nguyên gốc" 0% · bản sao kênh khác 5% · có số tập 3% · hẹn tập sau 0%
- Theo dõi: 11 (+1 / 14 ngày, 1.11 / 1.000 view)
- Chẩn đoán: 3 ngày gần đây 100% bài đã chuyển sang video TQ lồng tiếng/vietsub (cả kỳ 42%) → đang đi vào vùng rủi ro (§5); 14/30 bài ≥24h 0 view → bị cờ/thua vòng thử nghiệm từng bài (§1 #1/#3)
- Bản gốc nằm ở: yt:cuoikhongphanh
- Việc cần làm:
  1. YouTube Studio → kiểm tra cảnh báo bản quyền/Content ID và lượt hiển thị Shorts feed của các bài 0 view (ngoài phạm vi báo cáo, áp logic §1).
  2. Bỏ kiểu dịch sát + đọc lại: viết lại lời thoại theo văn hoá Việt, thêm mở/kết bình luận của kênh, dựng lại nhịp/thứ tự cảnh; tốt nhất có người dẫn/nhân vật dẫn của kênh (§5 thang 2–3).

#### [P] TikTok · @quynhvit9287 — Muse3
- Chủ đề: artist · **tắt tự đăng**
- 14 ngày: 4 bài (0.3/ngày); bài cuối cách 9.5 ngày; nghỉ dài nhất 9.5 ngày
- View: trung vị 0 (10 bài mới nhất), bài tốt nhất 125 «Đi chợ mua 1 củ cà rốt to hơn cả mình 😂 Kết quả bị nó kéo về nhà như x»; 4/4 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 0% · "giữ nguyên gốc" 0% · bản sao kênh khác 50% · có số tập 0% · hẹn tập sau 0%
- Theo dõi: 2 (+0 / 14 ngày, – / 1.000 view)
- Chẩn đoán: 50% bài là bản sao video đã đăng trước ở kênh khác (§1 #5)
- Bản gốc nằm ở: tt:mywayf
- Việc cần làm:
  1. Ngừng đăng cùng 1 file lên nhiều kênh: mỗi kênh 1 bản dựng riêng (hook, cắt, lời dẫn khác), hoặc chỉ kênh mạnh nhất đăng (§1 #5).

#### [P] YouTube · @cuoixiuthoi.official — Muse3
- Chủ đề: không có (không nhận video mới) · **chủ tạm dừng**
- 14 ngày: 10 bài (0.7/ngày); bài cuối cách 6.8 ngày; nghỉ dài nhất 6.8 ngày
- View: trung vị 0 (10 bài mới nhất), bài tốt nhất 295 «Thỏ Thả Diều Cà Rốt, Gió Mạnh Kéo Cả Thỏ Bay Lên Trời!»; 9/9 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 60% · "giữ nguyên gốc" 0% · bản sao kênh khác 40% · có số tập 0% · hẹn tập sau 0%
- Theo dõi: 0 (+0 / 14 ngày, – / 1.000 view)
- Chẩn đoán: 60% bài là video TQ lồng tiếng/phụ đề → YouTube có chính sách reused content riêng (báo cáo không đo YouTube) (§5 (suy rộng)); 40% bài là bản sao video đã đăng trước ở kênh khác (§1 #5); 9/9 bài ≥24h vẫn 0 view → nghi mất tư cách đề xuất cấp tài khoản (§1 #2 / §6 #1)
- Bản gốc nằm ở: yt:cuoikhongphanh, yt:tramvuimoingayvn
- Việc cần làm:
  1. YouTube Studio → kiểm tra cảnh báo bản quyền/Content ID và lượt hiển thị Shorts feed của các bài 0 view (ngoài phạm vi báo cáo, áp logic §1).
  2. Bỏ kiểu dịch sát + đọc lại: viết lại lời thoại theo văn hoá Việt, thêm mở/kết bình luận của kênh, dựng lại nhịp/thứ tự cảnh; tốt nhất có người dẫn/nhân vật dẫn của kênh (§5 thang 2–3).
  3. Ngừng đăng cùng 1 file lên nhiều kênh: mỗi kênh 1 bản dựng riêng (hook, cắt, lời dẫn khác), hoặc chỉ kênh mạnh nhất đăng (§1 #5).

#### [P] YouTube · @QuỳnhCosmos — Muse8
- Chủ đề: không có (không nhận video mới) · **chủ tạm dừng**
- 14 ngày: 18 bài (1.3/ngày); bài cuối cách 2.9 ngày; nghỉ dài nhất 2.9 ngày
- View: trung vị 0 (10 bài mới nhất), bài tốt nhất 100 «Cấp Dưới Thân Tín Bắn Vào Đầu Anh Từ Phía Sau | Liêm Chính Đệ Nhất Kíc»; 14/18 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ 28% · "giữ nguyên gốc" 0% · bản sao kênh khác 0% · có số tập 72% · hẹn tập sau 0%
- Theo dõi: 1 (+0 / 14 ngày, 0.00 / 1.000 view)
- Chẩn đoán: 14/18 bài ≥24h 0 view → bị cờ/thua vòng thử nghiệm từng bài (§1 #1/#3)
- Việc cần làm:
  1. YouTube Studio → kiểm tra cảnh báo bản quyền/Content ID và lượt hiển thị Shorts feed của các bài 0 view (ngoài phạm vi báo cáo, áp logic §1).
  2. Series (72% bài có số tập) nhưng chỉ 0% caption hẹn tập sau: mỗi tập hook riêng + recap 1 câu + cliffhanger + giờ ra tập cố định; Playlist/ghim tập 1 (§6).

#### [P] Facebook · Review phim — Muse9
- Chủ đề: Quỷ kế của thần
- 14 ngày: 0 bài (0/ngày); bài cuối cách – ngày; nghỉ dài nhất – ngày
- View: trung vị 0 (10 bài mới nhất), bài tốt nhất 971 «Nghe Thấy Tiếng Lòng Nàng #phimhaynhat #drama #phimhot #fyp»; 0/0 bài ≥24h 0 view
- Nội dung: lồng tiếng TQ – · "giữ nguyên gốc" – · bản sao kênh khác – · có số tập – · hẹn tập sau –
- Theo dõi: 4 (+0 / 14 ngày, – / 1.000 view)

## Kiểm tra tay trạng thái phân phối (máy không đọc được)

**Facebook (mỗi Page, chuyển sang tư cách Page)** — §1
1. Professional Dashboard → insights của từng Reel 0 view → mục lý do phân phối bị giới hạn / "Review issues".
2. Settings & privacy → Settings → Page setup → **Page Status**: vi phạm, IP, "sharing too much content from other sources", "not eligible for suggestions".
3. Support home: "at risk of content recommendation or monetization penalties".
4. Meta Business Suite → Monetization → Policy issues (Limited Originality) → Request review nếu bị cờ sai.
5. Đối chiếu view 1 Reel ở app và Business Suite (loại trừ lỗi đếm).

**TikTok** — §6
1. TikTok Studio → **Account check** ("Ineligible for recommendation" dưới username).
2. Analytics từng video 0 view: thanh cảnh báo đầu tab Performance → Appeal. Không xoá–đăng lại.

**YouTube** (ngoài phạm vi báo cáo): Studio → Content → cột Restrictions (bản quyền/Content ID) + Analytics → nguồn "Shorts feed" của bài 0 view.

## Cách chấm

| Mục báo cáo | Chỉ số đo được ở đây | Ngưỡng cờ |
|---|---|---|
| §1 Reel 0 view, §6 #1 FYF ineligible | bài ≥ 24h vẫn 0 view (mọi lần đo trong kỳ) | ≥ 80% (≥ 5 bài) = nghi cấp tài khoản; 30–80% = cấp từng bài |
| §1 #5 trùng lặp trong hệ thống | cùng vân tay video đã đăng trước ở kênh khác **cùng nền tảng** | ≥ 30% bài |
| §1 #3 thua vòng thử nghiệm | trung vị view < 10 sau ≥ 8 bài, kênh ≥ 7 ngày | (`channel_score` "Nên dừng") |
| §1 #4 lỗi kỹ thuật/tài khoản | lần đo gần nhất báo lỗi (đăng nhập nhầm, checkpoint) | có lỗi |
| §2 trang nguội | ngày từ bài cuối, khoảng nghỉ dài nhất | > 3 ngày |
| §3 view không thành follower | người theo dõi mới / 1.000 view của bài trong kỳ | < 1 khi ≥ 2.000 view |
| §3 #1, §6 series | % bài có số tập/phần; % caption hẹn tập sau | series ≥ 50% mà hẹn < 50% |
| §5 nội dung lồng tiếng/phụ đề lại | % bài là video Douyin/Bilibili lồng tiếng/vietsub (caption + post kit + chủ đề `longtieng`) | ≥ 50% trên FB/TikTok = rủi ro cao |
| §5 lớp 3 không thêm giá trị | post kit tự ghi "giữ nguyên video/hình/tiếng gốc" | có bài |
| §1 khôi phục: không đăng dồn | bài/ngày khi kênh đang có cờ nội dung | ≥ 4/ngày |

Nguồn: `social_post/data/stats/*.jsonl` (đo 8h/20h, ~10 bài mới nhất mỗi lần), `posted_history.json`, 922 post kit trong `social_queue/*/done/`, Bảng đăng bài, tick Tự động đăng FoxProfile (có). Chạy lại: `.venv\Scripts\python.exe social_post\channel_audit.py --out <file.md>`.
