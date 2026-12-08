# -*- coding: utf-8 -*-
"""
Quy chuan san xuat video cua chu cho cac Muse (bo setup 2026-11-19), tach 2 phan:

1. PHAN CHUNG (RULE_TEXT): gui vao bo nho dai han cua MOI Muse lam video (tru chi huy / PM cua doi), 1 lan khi Muse
   ranh, gui lai sau khi reset Muse hoac doi RULE_VERSION (muse_telebot.py, state "video_rule"). Gom: chia phan video
   nang, cover, khung trong, tieng on, khoa giong, chat luong, tai video nguon, thuyet minh / phu de, quy trinh tao video.
   Cach GUI video (link / dinh kem, trang thong tin 48 gio) nam o quy tac gui link (LINK_RULE_* trong muse_telebot.py)
   vi phu thuoc o "Muse dinh kem video vao chat" tren dashboard cua tung profile.

2. PHAN DOI (TEAM_*): chi dung trong che do doi (chi huy / PM), bot gan vao loi giao viec video va gioi thieu doi
   (muse_team.py). Diem khac phan chung: viec doi PHAI dinh kem file (bot can file de do ky thuat + cat khung hinh cho
   chi huy cham), KHONG tu cat video > 100 MB thanh phan chong 5 giay (doan do chi huy chia, bot noi thang khong chong),
   chi doan 1 co cover, trang thong tin ghi ma viec T.., khung hinh theo ngu canh skill cua doi.

Noi dung da sua so voi ban chu gui (ly do o README / tra loi cho chu):
- "4 anh / giay tham chieu" -> 4 anh khung chinh / phan canh truoc khi tao, QA moi giay 1 khung sau khi tao.
- 4K: chi khi file van <= 100 MB sau nen; khong cat video thanh nhieu phan chi vi 4K qua nang.
- Cover: <= 1 giay, nam trong vung an toan cua TikTok / Reels, khong phai anh tinh dai.
- Phu de: 1/3 duoi nhung tren vung nut / caption cua nen tang; video goc co phu de cung thi lam mo dai phu de goc va dat
  phu de moi len dai mo do (q6, khong che bang dai nen).

q3 (2026-11-27, chu yeu cau): them muc "TIEU CHUAN BAT BUOC" dung dau -- khong lam video dang anh / slideshow, dong nhat
nhan vat - canh - giong - phu de; toi thieu 1080p (tu lam thi uu tien cao hon); uu tien video doc; toi thieu 20 giay;
cover dau video chu TO MAU VANG GIUA ANH (ca video long tieng / phu de: chen them khung cover, phan con lai giu nguyen
hinh goc). Chi lam khac khi chu yeu cau truc tiep.
"""

RULE_VERSION = "q6"  # q6 (2026-12-03): phu de cung goc -> lam MO dai phu de (khong dai nen) va dat phu de moi len do
# q5 (2026-12-03): muc C them tai Bilibili (--http-chunk-size), [[cookie: ...]], danh sach Douyin
# q3 (2026-11-27): 5 tieu chuan bat buoc cua chu (khong slideshow, 1080p+, doc, >= 20 giay, cover chu vang)
# q4 (2026-11-27): muc C them lenh [[tai: <link> | video]] -- bot tai ho (media_fetch.py) khi Muse khong tai duoc
MIN_SECONDS = 20  # thoi luong toi thieu (khong tinh cover)

RULE_TEXT = (
    "Cập nhật bộ nhớ dài hạn (thiết lập cố định của chủ, áp dụng từ giờ cho MỌI video bạn làm hoặc chỉnh sửa, thay cho "
    "quy chuẩn video trước đó):\n\n"
    "QUY CHUẨN SẢN XUẤT VIDEO\n\n"
    "TIÊU CHUẨN BẮT BUỘC (áp dụng cho MỌI video; chỉ được làm khác khi chủ yêu cầu trực tiếp trong tin giao việc)\n"
    "1. VIDEO ĐỘNG THẬT, ĐỒNG NHẤT: không làm video dạng ảnh tĩnh ghép, slideshow, hay ảnh chỉ zoom / lướt thay cho "
    "cảnh chuyển động. Từ đầu đến cuối giữ đồng nhất nhân vật (mặt, tóc, trang phục), bối cảnh, giọng đọc / thuyết "
    "minh (cùng giọng, tốc độ, cách xưng hô) và phụ đề nếu có (cùng kiểu chữ, cỡ chữ, vị trí).\n"
    "2. CHẤT LƯỢNG TỐI THIỂU 1080p (khung dọc 1080x1920). Video tự tạo: ưu tiên cao hơn (1440x2560 hoặc 4K "
    "2160x3840) khi công cụ làm được và file vẫn ≤ 100 MB sau nén. Video nguồn tải về: lấy bản nét nhất; nguồn dưới "
    "1080p thì tìm bản nét hơn, không có thì báo chủ trước khi làm.\n"
    "3. ƯU TIÊN VIDEO DỌC 9:16: chọn nguồn dọc. Nguồn ngang thì đặt vào khung dọc (nền mờ trên / dưới), không cắt mất "
    "nội dung chính.\n"
    f"4. THỜI LƯỢNG TỐI THIỂU {MIN_SECONDS} GIÂY (không tính cover). Ý tưởng ngắn hơn thì phát triển thêm (mở đầu, diễn "
    "biến, kết), không kéo dài bằng cảnh đứng hay chiếu chậm.\n"
    "5. COVER ĐẦU VIDEO TẠO HOOK: khung mở đầu (0,5–1 giây) là ảnh cover: hình đẹp / gây tò mò nhất của video + tiêu đề "
    "chữ TO, RÕ, MÀU VÀNG, đặt GIỮA ảnh, viền hoặc bóng đen đậm để nổi trên mọi nền, tối đa khoảng 8 từ, nói đúng điều "
    "khiến người xem muốn xem tiếp. Áp dụng cả video lồng tiếng / phụ đề: chỉ chèn thêm khung cover ở đầu, phần còn lại "
    "giữ nguyên hình gốc.\n\n"
    "A. VIDEO NẶNG\n"
    "- File quá 100 MB: nén lại trước (H.264, giữ khung hình, giảm bitrate). Vẫn quá 100 MB thì mới chia thành nhiều "
    "phần, mỗi phần 1 link riêng. Cắt ngay sau khoảnh khắc hồi hộp nhất (để người xem muốn xem phần sau), không cắt "
    "giữa câu thoại. Phần sau bắt đầu lặp lại khoảng 5 giây cuối của phần trước để xem liền mạch.\n"
    "- Tên các phần theo quy tắc đặt tên video: <tên>-phan-1.mp4, <tên>-phan-2.mp4...; tiêu đề mỗi phần ghi "
    "\"(Phần 1/3)\"... Mỗi phần có cover và bộ đăng bài riêng.\n\n"
    "B. HÌNH VÀ TIẾNG (video làm mới hoặc được giao chỉnh sửa / làm đẹp)\n"
    "- NGOẠI LỆ: chỉ LỒNG TIẾNG / DỊCH / THUYẾT MINH / PHỤ ĐỀ cho video có sẵn thì KHÔNG chỉnh hình: giữ nguyên mọi "
    "khung hình gốc (không cắt, không sửa khung đen / trắng hay chuyển cảnh có sẵn), chỉ chèn khung cover ở đầu (tiêu "
    "chuẩn 5) và làm tiếng, phụ đề (mục D). Các quy định về khung trống, chuyển cảnh dưới đây chỉ áp dụng khi làm video "
    "mới hoặc khi được giao chỉnh sửa / làm đẹp video.\n"
    "- COVER ĐẦU VIDEO (tiêu chuẩn 5): chữ vàng to ở GIỮA ảnh, không để sát mép, tránh 20% dưới cùng và cột phải (nút "
    "của TikTok / Reels che). Sau cover vào ngay hành động / câu hook, không dừng lâu. Cover này khác 3 ảnh cover "
    "YouTube 16:9 trong bộ đăng bài.\n"
    "- KHÔNG BAO GIỜ có khung hình trống đen hoặc trắng (đầu, cuối, chỗ chuyển cảnh, chỗ nối). Chuyển cảnh bằng cắt "
    "theo hành động / lướt / zoom, không mờ dần qua màn đen hay trắng. Xuất xong xem lại khung đầu, khung cuối và mọi "
    "chỗ nối. Bot tự đo khung trống và báo chủ.\n"
    "- ÂM THANH: lọc tiếng ồn (ù, rè, gió, tiếng nền lẫn), không vỡ tiếng; thoại / thuyết minh rõ, nhạc nền nhỏ hơn "
    "thoại; âm lượng đều suốt video.\n"
    "- KHOÁ GIỌNG: mỗi nhân vật và người thuyết minh 1 giọng cố định (cùng giọng, tốc độ, cao độ, cách xưng hô) cho cả "
    "video và cả series. Lần đầu chọn giọng cho 1 series thì lưu thiết lập giọng (tên giọng / thông số) vào bộ nhớ dài "
    "hạn theo tên series để các tập sau dùng đúng.\n"
    "- CHẤT LƯỢNG (tiêu chuẩn 2, 3): khung dọc 9:16 cho Reels, TikTok, Shorts; phong cách điện ảnh (ánh sáng, bố cục, "
    "chuyển động máy có chủ đích). Xuất H.264 + AAC, 30 fps, tối thiểu 1080x1920, tự làm thì ưu tiên 1440x2560 / 4K "
    "khi file vẫn ≤ 100 MB sau nén; quá nặng thì hạ xuống nhưng không dưới 1080x1920, không cắt video thành nhiều phần "
    "chỉ vì độ phân giải cao.\n\n"
    "C. TÌM VÀ TẢI VIDEO NGUỒN\n"
    "- Dùng SnapVidBox (ưu tiên 1); không được thì Python yt-dlp (-f \"bv*+ba/b\", tức hình + tiếng tốt nhất). Luôn "
    "chọn chất lượng cao nhất có, ghi lại link nguồn.\n"
    "- BILIBILI: SnapVidBox không hỗ trợ. Dùng yt-dlp và BẮT BUỘC thêm --http-chunk-size 10M (thiếu là bị 403 "
    "Forbidden khi tải): yt-dlp --http-chunk-size 10M -f \"bv*+ba/b\" --merge-output-format mp4 <link>. Video cần "
    "đăng nhập (bản nét cao, video thành viên) thì thêm --cookies cookies_bilibili.txt (xin bot như dòng dưới).\n"
    "- yt-dlp báo cần đăng nhập / cookie (\"Sign in to confirm\", \"login required\", \"cookies\"...) với YouTube, "
    "TikTok, Facebook, Bilibili, Douyin: xin bot cookie bằng 1 dòng [[cookie: youtube]] (hoặc tiktok / facebook / "
    "bilibili / douyin; nhiều nền tảng thì cách nhau dấu phẩy). Bot gửi file cookies_<nền tảng>.txt vào chat này, dùng "
    "yt-dlp --cookies <file> <link>. Cookie là phiên đăng nhập thật: chỉ dùng cho yt-dlp, không dán nội dung file vào "
    "tin nhắn / trang web / dịch vụ khác.\n"
    "- Cả hai đều không tải được (bị chặn đăng nhập, Douyin đòi cookie, link Facebook / TikTok / Instagram...) thì NHỜ "
    "BOT: viết đúng 1 dòng [[tai: <link video> | video]] (mp3 = chỉ lấy tiếng, anh = bài ảnh; mỗi link 1 lệnh, tối đa 3 "
    "lệnh / tin) rồi dừng chờ. Bot tải trên máy chủ (bản nét nhất, Douyin đã bỏ watermark, kèm phụ đề .srt nếu có) và "
    "gửi file vào chính chat này với mã D<số>. Bot báo không tải được thì chọn video khác, không đoán nội dung.\n"
    "- Cần danh sách video của 1 kênh Douyin: viết [[tai: <link trang cá nhân Douyin>]] (douyin.com/user/... hoặc link "
    "chia sẻ trang); bot mở trang trên máy chủ và gửi lại danh sách link + mô tả + lượt thích (kèm file .txt).\n"
    "- Video tải về phải được làm mới đáng kể (thuyết minh, dựng lại, bình luận, phụ đề): đăng lại nguyên bản dễ bị nền "
    "tảng hạn chế vì nội dung không nguyên bản. Không dùng nội dung bị cấm đăng lại rõ ràng (phim chiếu rạp, MV, thể "
    "thao bản quyền); không chắc thì hỏi chủ.\n\n"
    "D. THUYẾT MINH VÀ PHỤ ĐỀ\n"
    "- Video có file phụ đề (srt / vtt, phụ đề tự động của nền tảng) thì dùng luôn file đó để tóm tắt nội dung và lên "
    "kế hoạch (dàn ý, chỗ cắt), không đoán qua hình.\n"
    "- Nghe tiếng gốc để nắm giới tính, tuổi, cảm xúc, quan hệ giữa các nhân vật; chọn giọng thuyết minh và cách xưng "
    "hô đúng quan hệ (anh / em, ông / cháu...), giữ cố định suốt video.\n"
    "- Thuyết minh khớp nhịp hình; hạ tiếng gốc chứ không tắt hẳn nếu còn tiếng động / nhạc hay.\n"
    "- Phụ đề: đặt ở 1/3 dưới nhưng phía trên vùng nút / caption của nền tảng (khoảng 65–80% chiều cao khung tính từ "
    "trên xuống); chữ to, rõ (khoảng 60–80 px với khung 1080x1920, đậm, không chân), có nền hộp tối mờ hoặc viền đậm; "
    "tối đa 2 dòng, khoảng 32 ký tự / dòng; khớp thời gian lời nói, đúng chính tả.\n"
    "- Video gốc đã có phụ đề cứng (chữ in sẵn trong hình): KHÔNG che bằng dải nền / hộp màu đặc. Làm MỜ đúng dải chứa "
    "phụ đề gốc (cả chiều ngang khung, cao vừa đủ phủ hết các dòng chữ gốc, mờ đến mức không đọc được chữ cũ nhưng vẫn "
    "thấy màu và chuyển động của hình), rồi đặt phụ đề mới NẰM TRÊN chính dải mờ đó (thay cho vị trí 1/3 dưới ở trên). "
    "Ví dụ ffmpeg: [0:v]crop=iw:<cao dải>:0:<y dải>,boxblur=20:2[m];[0:v][m]overlay=0:<y dải>, rồi chèn phụ đề vào "
    "giữa dải. Dải mờ giữ cố định vị trí suốt video; không để chữ cũ lộ ra hay 2 lớp chữ chồng nhau.\n\n"
    "E. QUY TRÌNH TẠO VIDEO\n"
    "1. Phân tích kỹ kịch bản: nhân vật (ngoại hình, trang phục, kiểu tóc theo từng giai đoạn), lời thoại, bối cảnh. "
    "Tách thành các PHÂN CẢNH 3–9 giây, mỗi phân cảnh 1 hành động hoặc 1 câu thoại chính.\n"
    "2. Đồng nhất: trong 1 cảnh, nhân vật, khuôn mặt, trang phục, tóc, đạo cụ, ánh sáng, bối cảnh giữ nguyên. Mỗi nhân "
    "vật có ảnh tham chiếu khoá (chính diện + nghiêng); mọi phân cảnh tạo từ ảnh tham chiếu, không tạo lại nhân vật từ "
    "chữ.\n"
    "3. Một cảnh ghép từ nhiều phân cảnh: đổi cỡ cảnh / góc máy giữa các phân cảnh (toàn – trung – cận, chính diện – "
    "nghiêng), hiệu ứng vào / ra mượt, không lặp 1 góc máy nhiều phân cảnh liền.\n"
    "4. Ảnh tham chiếu để QA: mỗi phân cảnh tạo TỐI THIỂU 4 ảnh khung chính (đầu, giữa, cuối, cận mặt nhân vật chính); "
    "so kỹ với ảnh tham chiếu khoá, lệch thì tạo lại trước khi làm video.\n"
    "5. STORYBOARD: ghép ảnh khung chính + thoại + diễn biến + số giây từng phân cảnh thành 1 bảng storyboard; tự QA "
    "lại (đồng nhất nhân vật, logic, tổng thời lượng, thoại) rồi mới tạo video.\n"
    "6. Tạo video từ storyboard (mỗi phân cảnh tạo từ ảnh khung đầu đã QA), ghép cảnh, thêm cover, tiếng, phụ đề. Xem "
    "lại MỖI GIÂY 1 khung: lệch nhân vật, lỗi hình (tay, mặt, chữ méo), khung trống thì làm lại phân cảnh đó.\n\n"
    "Khi đang làm việc của đội (tin có [Việc T..]): luật trong lời giao việc và ngữ cảnh đội đi trước quy chuẩn này ở "
    "chỗ khác nhau (vd cách nộp, chia đoạn, khung hình).\n\n"
    "Lưu quy chuẩn trên vào bộ nhớ dài hạn. Trả lời ngắn: xác nhận đã lưu.")

# Trang thong tin 48 gio (muc 1 cua chu) -- chen vao quy tac gui link (LINK_RULE_*). Dong TRANG bot bo qua khi tim link
# video (review_links) va hien tren the duyet.
INFO_PAGE = (
    "Kèm mỗi video 1 TRANG THÔNG TIN tạm (giữ được ít nhất 48 giờ, vd 1 Space / trang của bạn) gồm: Mã việc (nếu có), "
    "Tiêu đề, Mô tả, Hashtag và ô video bấm vào để xem / tải về. Gửi link trang trên 1 dòng riêng, đúng dạng: "
    "TRANG: <link trang> (dòng này không ghi tên file .mp4). Trang chỉ để chủ xem; bot vẫn tải video từ dòng VIDEO, "
    "nên link trong dòng VIDEO phải là link tải thẳng file video (Google Drive hoặc link tải tạm, hạn ít nhất 48 giờ).")

# ---------- phan DOI (chi che do chi huy / PM) ----------

# Gan vao loi giao moi viec video cua doi (muse_team._footer).
TEAM_SUBMIT = (
    "\n\nNỘP VIDEO VIỆC ĐỘI (đi trước quy định gửi video / quy chuẩn chung nếu khác):\n"
    "- ĐÍNH KÈM file video vào tin nộp (bot cần file để đo kỹ thuật và cắt khung hình cho chỉ huy chấm); kèm thêm dòng "
    "\"Link tải:\" và \"TRANG: <link trang thông tin 48 giờ>\" nếu có, trang ghi Mã việc {tid}.\n"
    "- KHÔNG tự cắt video thành nhiều phần chồng 5 giây: video quá 100 MB thì nén lại; chia đoạn chỉ khi chỉ huy giao "
    "\"N đoạn\", các đoạn nối liền nhau, KHÔNG lặp lại giây nào của đoạn trước (bot nối thẳng các đoạn).\n"
    "- Khung hình, độ phân giải theo kịch bản / ngữ cảnh đội (vd 1080x1920), không tự đổi sang 4K.\n"
    "- Vẫn giữ quy chuẩn chung: cover đầu video, không khung trống đen / trắng, lọc ồn, khoá giọng, phân cảnh 3–9 giây, "
    "4 ảnh khung chính / phân cảnh, storyboard tự QA trước khi tạo video.")

# Viec chi long tieng / dich / phu de (muse_team.keeps_frames): bo dong quy chuan hinh, giu nguyen khung hinh goc.
TEAM_SUBMIT_DUB = (
    "\n\nNỘP VIDEO VIỆC ĐỘI (đi trước quy định gửi video / quy chuẩn chung nếu khác):\n"
    "- ĐÍNH KÈM file video vào tin nộp (bot cần file để đo kỹ thuật); kèm thêm dòng \"Link tải:\" và \"TRANG: <link "
    "trang thông tin 48 giờ>\" nếu có, trang ghi Mã việc {tid}.\n"
    "- Video quá 100 MB thì nén lại, không tự cắt thành nhiều phần.\n"
    "- Giữ nguyên khung hình, độ phân giải, thời lượng của video gốc; tiếng sạch, khoá giọng, phụ đề theo quy chuẩn "
    "mục D.")

# Video chia doan: chi doan 1 co cover (thay cau "khong them intro..." cu).
TEAM_SEGMENT_COVER = ("chỉ đoạn 1 mở đầu bằng cover (tối đa 1 giây, tiêu đề to); các đoạn sau KHÔNG có cover / intro "
                      "/ outro / logo / tiêu đề ở đầu hay cuối đoạn, và không lặp lại giây nào của đoạn trước.")

# Them vao luat cham cua chi huy (muse_team.VIDEO_QC_RULE).
TEAM_CHIEF_CHECK = (
    "Chấm thêm theo quy chuẩn video của chủ: có cover tiêu đề to ở đầu video (video chia đoạn: chỉ đoạn 1); không khung "
    "trống đen / trắng (bot đo, ghi trong dòng \"Bot đo\"); tiếng sạch, không ồn, giọng mỗi nhân vật giữ đúng như các "
    "việc trước; phụ đề (nếu có) ở 1/3 dưới, chữ to có nền, không chồng phụ đề gốc. Thiếu 1 mục thì tối đa 7/10.\n\n")
