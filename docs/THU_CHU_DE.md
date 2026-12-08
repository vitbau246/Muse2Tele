# Thử chủ đề: mỗi Muse tự vận hành một kênh

Tài liệu này ghi lại cách vận hành "thử chủ đề" để sau này dạy lại cho Muse team: mỗi Muse tự chọn một chủ đề, làm 5
video mỗi ngày, bot đăng lên các kênh của Muse đó, rồi chấm sau 1 ngày. Phần cuối là nhật ký bài học. Mỗi lần chấm lô
thì thêm vào đó chủ đề nào đạt, chủ đề nào trượt và lý do.

Bắt đầu chạy ngày 2026-11-16 với Muse2, Muse3, Muse4, Muse5, Muse8, Muse9.

## 1. Luật chơi

| Mục | Giá trị | Ở đâu |
|---|---|---|
| Video mỗi ngày / Muse | 6 (từ 2026-11-18; trước đó 5) | `videos_per_day` |
| Làm trước | 2 ngày: lô đủ video thì bot mở ngay lô cho ngày tiếp theo, luôn có sẵn video cho 2 ngày tới | `days_ahead` (0 = chỉ làm trong ngày) |
| Lịch đăng | tối đa 6 bài/ngày/kênh, khung 7-8, 10-11, 12-13, 17-18, 19-20, 21-22 giờ, các bài cách nhau ít nhất 90 phút; AutoPost đăng theo thứ tự vào hàng đợi | Bảng đăng bài (`max_per_day`, `hours`) |
| Chấm sau | 72 giờ kể từ bài đầu tiên của lô (từ 2026-11-17; trước đó 24) (bài cuối phải đăng được ít nhất 12 giờ) | `eval_hours` |
| Đạt khi | tổng view của 5 video (cộng mọi nền tảng) ≥ 1000 **hoặc** có follower mới trên bất kỳ kênh nào | `min_views` |
| Không đạt | reset Muse (xoá bộ nhớ), Muse chọn chủ đề khác, không được chọn lại chủ đề đã trượt | |
| Đạt | giữ chủ đề, hôm sau làm tiếp lô 5 video mới | |

File điều khiển là `muse_telebot/topic_trials.json` (không đưa lên git):

```json
{"profiles": ["Muse2", "Muse3", "Muse4", "Muse5", "Muse8", "Muse9"],
 "videos_per_day": 6, "min_views": 1000, "eval_hours": 72, "days_ahead": 2,
 "wipe_on_start": true, "rebrand": true}
```

Lệnh Telegram:

- `/thuchude` xem từng Muse đang ở bước nào, chủ đề gì, lô bao nhiêu video, giờ chấm và kết quả lô gần nhất.
- `/thuchude bat Muse6 Muse7` thêm Muse vào chương trình.
- `/thuchude tat Muse2` cho Muse ra khỏi chương trình. Kênh và Tự động đăng giữ nguyên, Muse không bị reset.

Trạng thái chi tiết của từng Muse (lô, file, kết quả, nhật ký) nằm trong `muse_telebot/topic_trials_state.json`.

## 2. Vòng đời một Muse

```
setup ──► topic ──► brand ──► make (lô 1, lô 2, ...) ──┐
  ▲                                                   │ lô trượt
  └───────────────────────────────────────────────────┘
```

1. **setup**: tạm tắt Tự động đăng, cất video chưa đăng khỏi hàng đợi (thư mục con `truoc_thu_chu_de_*` hoặc
   `bo_chu_de_*`), reset Muse và tạo lại topic Telegram. Ở lần đầu, bot còn xoá **toàn bộ** bài cũ trên Trang FB,
   kênh YouTube và TikTok trong Bảng đăng bài (`wipe_posts.py`). Khi đổi chủ đề thì bot không xoá bài. Cách xoá:
   - Xoá chạy nền, **lần lượt từng profile**, và **chỉ khi Muse của profile đó đang rảnh**. Nếu 6 trình duyệt cùng
     chạy, hoặc Muse đang vẽ ảnh trên cùng trình duyệt, lệnh rơi nhầm tab hoặc trang tải không xong, và lần thử ngày
     16/11 không xoá được bài nào.
   - Facebook xoá với `--keep-today`: ngày bắt đầu thử không có bài cũ nào đăng trong ngày, nên lệnh này xoá hết bài
     cũ mà vẫn giữ bài đổi ảnh đại diện/bìa và bài mới. Vì vậy Facebook không chặn bước nào.
   - YouTube và TikTok chỉ chặn **đăng video** (không chặn chọn chủ đề hay làm nhận diện) cho tới khi xoá xong. Mỗi
     nền tảng được thử tối đa 4 lần, mỗi lần cách nhau 10 phút. Hết 4 lần thì bot báo để xoá tay bằng `/xoabai`.
   - Xoá bài chặn làm video **tối đa 3 giờ** kể từ lúc reset Muse (`TRIAL_WIPE_MAX_SECONDS`). Quá 3 giờ, hoặc khi lô
     video đầu đã mở, bot bỏ phần xoá còn lại và **không bao giờ xoá nữa**, vì xoá YouTube/TikTok lúc đó sẽ xoá luôn
     video mới. Bài cũ còn sót không ảnh hưởng điểm: lô chỉ tính bài theo tên file, hoặc bài đăng sau lúc mở lô.
   - TikTok: video đang được xét duyệt thì bị khoá, không xoá được. Script bỏ qua video đó và xoá video tiếp theo.
2. **topic**: bot gửi tin `CHUDE <mã>` nhờ Muse chọn chủ đề (nội dung tin ở `topic_trial.topic_prompt`). Muse trả
   lời bằng JSON gồm `topic`, `audience`, `format`, `hook`, `why` và 5 `ideas`. Tin nhờ kèm danh sách chủ đề đã trượt
   và chủ đề các Muse khác đang làm để không bị trùng.
3. **brand**: dùng `/rebrand` ở chế độ `trial`: Muse làm bộ nhận diện (BRANDKIT gồm chữ và 3 ảnh), rồi
   `rebrand.py --in-place` **sửa ngay trên kênh đang có** chứ không tạo kênh mới:
   - Trang Facebook: đổi ảnh đại diện, ảnh bìa và tiểu sử (`fb_page_edit.py`). **Không đổi tên Trang**, vì đổi tên
     cần mật khẩu, chờ duyệt tới 3 ngày rồi bị khoá 60 ngày.
   - YouTube: đổi tên, handle, ảnh, banner và mô tả (`create_channels.py --channel <handle>`).
   - TikTok: đổi tên, tiểu sử, ảnh đại diện và username nếu còn trống (`tiktok_manage.py --edit-profile`).
   - Lần đầu: **tên kênh phải là tên chung**, không gắn với một chủ đề, vì chủ đề có thể đổi sau 1 ngày. Khi đổi chủ
     đề thì giữ tên (`--keep-name`), chỉ thay ảnh, tiểu sử và mô tả.
4. **make**: mỗi lô 5 video. Bot nhờ **từng video một** và chỉ nhờ khi Muse rảnh, video trước đã có link và mỗi tin
   nhờ gợi ý 1 ý tưởng trong `ideas`. Muse gửi `VIDEO: <tên>.mp4 - <link>`, sau đó bot tải video về, nhờ Muse làm
   post kit (tiêu đề, mô tả, 3 cover). Bot kiểm tra video bằng `video_sample.check`: khung dọc, có tiếng, không trùng
   file đã nộp. Video đạt thì bot **tự duyệt** (không gửi thẻ duyệt) và AutoPost đăng theo lịch: tối đa 5 bài mỗi
   ngày mỗi kênh, cách nhau ít nhất 90 phút, từ 7h đến 23h. Video lỗi thì bot trả lại cho Muse làm lại.
   - Nếu Muse rảnh mà 75 phút chưa gửi video thì bot nhắc (tối đa 2 lần). Sau 4 giờ vẫn chưa có thì bot bỏ video đó
     và nhờ video tiếp theo.
   - Khi đủ 5 video và đã sang ngày mới thì bot mở lô mới với cùng chủ đề.
5. **Chấm lô**: đến hạn, bot chạy `stats.py` cho profile, cộng view của các bài thuộc lô (ghép theo tên file) và so
   follower với lúc mở lô. Kết quả gửi vào topic của Muse và mục General. Lô trượt thì Muse quay lại bước 1 (không xoá
   bài, giữ tên kênh).

## 3. Cách dạy Muse (những gì đã đúc kết)

Đây là những điều cần đưa vào lời giao việc hoặc ngữ cảnh khi dạy Muse team làm kênh, rút ra từ các lần thử trước
(xem `muse-silent-template-trials`, `muse-sample-video-tasks` trong bộ nhớ của Claude):

- **Mỗi lần chỉ giao 1 video**, kèm 1 ý tưởng cụ thể và danh sách tiêu đề đã làm để Muse không lặp lại. Giao cả 5
  video một lúc thì Muse hay gộp, bỏ bớt hoặc nộp lại file cũ.
- **Đổi bối cảnh thì phải reset Muse.** Nếu chỉ nhắn "làm tiếp", Muse sẽ quay lại làm theo trí nhớ của việc cũ.
- **Định dạng Muse làm tốt**: động vật 3D có tính cách (8.5/10), mèo chân thực (8.5/10), skit gia đình 32 giây có
  phụ đề. **Định dạng Muse làm kém**: cảnh cận mặt người (mặt bị trôi), đạo cụ và bối cảnh thay đổi giữa các cảnh,
  payoff quá ngắn nên người xem không kịp hiểu.
- Không tin lời Muse "đã QA". Bot phải tự đo (tiếng, khung hình, trùng file) và tự xem ảnh ghép khung hình.
- Mỗi bài đăng cần tiêu đề, mô tả và cover do chính Muse làm (post kit), không đăng bằng tên file.
- Đăng dồn dập thì bài sau gần như 0 view (4 TikTok trong 11 phút). Phải giãn tối thiểu 90 phút giữa 2 bài.
- Cùng một nội dung đăng lên 2 tài khoản cách nhau 20 phút thì tài khoản sau bị coi là trùng (0 view).

## 4. Rủi ro và cách xử lý

| Rủi ro | Cách xử lý |
|---|---|
| Xoá nhầm bài trên trang cá nhân Facebook (đã xảy ra 2026-11-16 với Muse10) | `wipe_posts` và `fb_page_edit` kiểm tra `facebook.com/me` trước **mỗi** lượt xoá hoặc sửa; nếu tư cách đang dùng không phải Trang thì dừng. Nút chuyển tư cách có thể ghi "Chuyển ngay" hoặc "Chuyển". Làm xong thì chuyển về trang cá nhân. |
| Facebook checkpoint ("xác nhận bạn là người thật"), như Muse5 | Người phải vào trình duyệt của profile để xác minh. Trong thời gian đó, Trang FB của Muse đó không đăng được. |
| YouTube đòi xác minh số điện thoại trước khi cho đổi tên, handle hoặc thumbnail | Làm tay. Bước brand vẫn chạy tiếp với phần đã sửa được. |
| Đổi tên hoặc handle YouTube bị giới hạn 2 lần / 14 ngày; tên TikTok khoá 7 ngày | Vì vậy dùng tên kênh chung và chỉ đổi tên ở lần đầu. |
| Muse không trả lời chủ đề | Bot nhờ lại sau mỗi 30 phút, 3 lần. Sau đó nhờ lại mỗi 2 giờ và báo trong topic. |
| Hồ sơ của Page kẹt ở màn hình logo Facebook (qua proxy, nhất là ban đêm) | Script chuyển tư cách qua menu tài khoản ("Chuyển sang <tên Trang>") và bắt buộc `facebook.com/me` trùng đúng ID Page mà URL chuyển hướng tới. Không khớp thì không xoá. |
| Chạy thử tay (dry-run) cùng lúc với bot trên **cùng một profile** | Hai script dùng chung một trình duyệt sẽ làm hỏng nhau. Trước khi chạy tay, phải tạm dừng lượt xoá của bot (đặt `wipe_retry_at` trong `topic_trials_state.json`). |
| Bot báo `MemoryError` liên tục, vòng đối soát chết, không mở lô (2026-11-17 sáng) | Không phải do bot (bot chỉ dùng ~95 MB). Khoảng 90 trình duyệt camoufox chạy từ hôm trước giữ 21 GB bộ nhớ commit, máy còn dưới 5 GB. Khởi động lại trình duyệt các Muse (`muse_sync.restart_profile`, lần lượt từng profile) giải phóng ~7 GB. Nên khởi động lại trình duyệt Muse mỗi ngày một lần lúc Muse rảnh. |
| Cả đêm xoá bài và sửa kênh đều lỗi, nên 9 tiếng không làm được video nào | Nguyên nhân là trình duyệt sập/thiếu bộ nhớ, nút "Xóa vĩnh viễn" của YouTube Studio đổi, và TikTok Studio không đọc được dòng "Posts N". Bài học: việc dọn dẹp **không bao giờ** được chặn việc chính (làm video) quá vài giờ. |
| Sửa Trang Facebook (ảnh, bìa, tiểu sử) lỗi hết (2026-11-17) | Có 4 nguyên nhân, đã sửa: (1) giao diện Trang mới để tên Trang trong thẻ `h2`, không còn `h1`, nên script không đọc được tên và phải đi đường vòng qua menu; (2) tab làm việc bị bot hoặc AutoPost đẩy xuống dưới, Camoufox ngừng vẽ, trang đứng ở màn logo, nên lúc chờ phải liên tục đưa tab lên trước; (3) ô chọn file ảnh đại diện nằm ngoài hộp thoại, chọn nhầm sẽ rơi vào ô ảnh bìa, nên phải bấm "Tải ảnh lên" và bắt hộp chọn file; (4) tiểu sử giờ sửa ở nút "Chỉnh sửa" rồi bút chì "Chỉnh sửa tiểu sử" trong tab Giới thiệu. |
| Tab Facebook kẹt ở màn logo sau khi chuyển tư cách sang Trang; tải lại bao nhiêu lần vẫn kẹt | Mở **tab làm việc mới** (`fox_common.renew_work_tab`): tab mới tải trong vài giây. Trang kiểu cũ (Muse2) để tiểu sử ở `sk=about_details`, mục "Giới thiệu về bản thân"; Facebook của Muse3 hiển thị tiếng Anh ("About you"). |
| Một kênh đăng lỗi mãi (Trang FB chưa đăng nhập), làm kẹt hàng đợi của cả profile (Muse5: TikTok/YouTube chỉ đăng 1/5) | Tắt Tự động đăng của kênh lỗi (`auto_post_fanpage`) và đặt cờ trong `topic_trials_state.json` (`flags[0]=false`) để bot không bật lại; bật lại sau khi người xác minh tài khoản. |
| Chạy lại rebrand đổi tên YouTube thêm lần nữa (giới hạn 2 lần / 14 ngày) | Chạy lại phần lỗi bằng `rebrand.py --in-place --only facebook,tiktok`, chỉ bước nào lỗi mới chạy lại. |
| Page file nằm trên ổ C: đầy (còn 5 GB) nên giới hạn bộ nhớ commit kẹt ở 47 GB, khoảng 100 tiến trình trình duyệt làm cạn | Cần admin: thêm page file trên ổ E: rồi khởi động lại máy. Trước mắt bot khởi động lại trình duyệt các Muse mỗi ngày. |
| Sau sự cố mất trạng thái bot (BSOD 17/11), Muse gửi lại bản "-v2" của video đã đăng / đang chờ; 13 video trùng lọt vào hàng đợi | Bot bỏ video có tên chuẩn hoá (`topic_trial.norm_name`: bỏ `duyetN_`, `-v2`) trùng video đã đăng, đang chờ hoặc đã duyệt; video bị bỏ nằm ở `social_queue/<Muse>/trung_ten/`. Danh sách "video đã làm" gửi cho Muse lấy cả tên trong các lô, để Muse vừa reset không lặp lại ý cũ. |
| Muse từ chối làm video vì nhầm với việc của đội đã dừng (Muse4, 18/11) | Reset bộ nhớ Muse (`muse_sync.reset_muse`), xoá dấu đã dạy quy tắc gửi link và bộ đăng bài để bot dạy lại; topic Telegram giữ nguyên. |
| Dry-run chạy được nhưng xoá thật lại lỗi | `--dry-run` của `wipe_posts` không chạy tới bước bấm xoá, nên dry-run chạy được chưa có nghĩa là xoá thật cũng chạy được. Lỗi `YT_HEADER_BOX` (chuỗi JS bị xuống dòng) chỉ lộ ra khi xoá thật. |
| AutoPost chết lặng lẽ lúc 15:05 ngày 2026-11-17 (log không có lỗi), không có gì tự mở lại | Không có tác vụ `Muse2tele_AutoPost` trong Task Scheduler, `apps_list.py` cũng không theo dõi AutoPost, nên video đã duyệt nằm chờ mãi (Muse5 còn 2 video). Mở lại bằng `/dang` → ▶️ Bật AutoPost hoặc `start_autopost.bat`; nên thêm AutoPost vào watchdog. |
| Chấm lô bỏ sót view YouTube và một phần Facebook | YouTube Studio chỉ ghi NGÀY (giờ Mỹ) nên so giờ với lúc mở lô luôn trượt; `stats.py` gắn tên file cho bài cũ nên cả nền tảng chuyển sang "chỉ theo file" và bỏ bài mới. Đã sửa (2026-11-17): nhận bài theo caption đã đăng trong `auto_post_events.jsonl` (`topic_trial.posted_captions` / `batch_posts`). Còn thiếu: Trang FB của Muse4 (giao diện tiếng Anh, bài không có tiêu đề và giờ) và Muse3 (không đọc được bảng bài viết) nên view FB của hai Muse này chưa được tính. |

## 5. Nhật ký bài học

Ghi theo mẫu: ngày, Muse, chủ đề, view của lô và follower mới, đạt hay trượt, nhận xét (hook nào ăn, nền tảng nào kéo
view, lỗi Muse hay mắc).

| Ngày | Muse | Chủ đề | Lô | View | Follower mới | Kết quả | Nhận xét |
|---|---|---|---|---|---|---|---|
| 2026-11-16 | 6 Muse | — | — | — | — | — | Chủ đề Muse tự chọn: Muse2 Vịt Bầu 3D thử nghề mới, Muse3 Thỏ Ngọc 3D hài không lời, Muse4 Mèo Cam 3D nói tiếng Việt, Muse5 Cún Corgi 3D hài không lời, Muse8 Capybara 3D chill, Muse9 Bé Rồng Long Tâm. Cả 6 Muse đều chọn **thú cưng 3D**, vì lời nhờ ưu tiên dạng này. Lần đổi chủ đề sau nên khuyến khích dạng khác để thử nhiều hướng. |
| 2026-11-17 | 6 Muse | — | — | — | — | — | Tên kênh chung Muse tự đặt: Trạm Vui Mỗi Ngày, Cười Xíu Thôi, Tiệm Cười 3D, Cười Tít Mắt, Chill Thôi Mà, Cười Không Phanh. Sửa kênh mới được một phần (YouTube/TikTok một số kênh), Trang FB lỗi hết. Lô 1 mở lúc 08:15. |
| 2026-11-17 | 6 Muse | (lô 1) | 1 | — | — | — | Sau khi gỡ chặn, cả 6 Muse nộp đủ 5/5 video trong khoảng 2 giờ (08:16 đến 10:22), video nào cũng qua kiểm tra (dọc 1080x1920, 20-30 giây, có tiếng), không video nào bị trả lại. Giao từng video một kèm 1 ý tưởng là cách làm hiệu quả. |
| 2026-11-17 | 6 Muse | (lô 1, số liệu 20:00, bài đăng 08:24-15:05) | 1 | Muse2 914 · Muse9 514 · Muse8 317 · Muse3 194 · Muse4 68 (+~199 FB chưa đọc được) · Muse5 9 (3/5 bài) | Muse2 +1 (FB); còn lại 0 | Dự kiến: Muse2 đạt (nhờ 1 follower FB), 4 Muse trượt | **Facebook Page là nguồn view duy nhất** (Muse2 913, Muse9 511, Muse8 313). Trên Trang mới, 2 bài đầu ngày được 200+ view, từ bài thứ 3 rơi về 0-11 (Muse8, Muse9), riêng Trang cũ của Muse2 giữ được 137-216 mỗi bài. **TikTok của Muse2, Muse8, Muse9 = 0 view mọi bài từ trước tới nay** (10, 18, 13 bài): tài khoản bị bóp, đổi chủ đề không cứu được. Muse5 `.bap.bi` có 370 follower nhưng chỉ 3 view mỗi bài. TikTok sống duy nhất là Muse3 (194 view, 8 like). YouTube Shorts gần 0 sau 12 giờ ở cả 6 kênh (tổng 28 view / 30 bài). Tương tác gần như 0 (like 0-3, không bình luận, không chia sẻ). Cả 5 bài đăng trước 15:00, không bài nào vào giờ vàng tối. |
| 2026-11-17 | 6 Muse | — | — | — | — | — | Chủ cho chạy tiếp 2 ngày để theo dõi: 6 bài/ngày, làm sẵn video cho 18/11 và 19/11, chấm sau 72 giờ (tránh reset sáng 18/11 cất mất video làm sẵn). Muse5 tự gửi 1 video lạ ("Ugly-Girl-is-Chaos-Queen", 6 phút 23 giây, lệch chủ đề) lúc bot không nhờ, bot vẫn tự duyệt; đã cất vào `social_queue/Muse5/lech_chu_de_20261117/`. Cần chặn: chỉ tự duyệt video khi đang có video được nhờ. |
