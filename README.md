# 🩸 BÀN RỦI — Discord bot

Trò chơi **xác suất, đọc tâm lý** trên Discord: bàn chơi u tối, Nhà Cái bí ẩn, vật phẩm chiến thuật.
Không có vũ khí, chỉ có một xấp bài úp gồm lá **ĐỎ** (lời nguyền) và lá **ĐEN** (lá trống).

Toàn bộ 26 emoji, lá bài, bàn chơi, GIF, hiệu ứng âm thanh và **4 bản nhạc nền** đều được **vẽ/soạn bằng code**
(`render/art.py`, `render/sfx.py`, `render/music.py`), không dùng ảnh hay âm thanh lấy từ nơi khác.

![bàn chơi](docs/preview_board.png)
![emoji](docs/preview_emojis.png)
![phần thưởng](docs/preview_reward.gif)

Nghe thử nhạc chủ đề: [docs/banrui_theme.wav](docs/banrui_theme.wav)

## Luật chơi
- Đầu mỗi vòng, Nhà Cái nạp bài và **công bố số ĐỎ/ĐEN**, rồi xáo lên (có GIF nạp bài theo đúng số lá).
- Tới lượt, bạn lật lá trên cùng và chọn hướng nó về ai:
  - Về **đối thủ**: ĐỎ → đối thủ mất 1 ❤. ĐEN → hết lượt.
  - Về **chính mình**: ĐỎ → bạn mất 1 ❤. ĐEN → an toàn **và được đi tiếp**.
- Hết bài thì sang vòng mới, mỗi người nhận 2 vật phẩm (tối đa 6). Ai còn trụ lại cuối cùng sẽ thắng.
- Mỗi lượt có 60 giây (hiện đồng hồ đếm ngược ngay trong embed). Hết giờ mà chưa quyết định thì **lượt bị huỷ**:
  không lật lá nào, bài chuyển cho người kế tiếp. Sau 30 giây, người đang chờ có thể bấm **⏭️ Bỏ lượt người đang treo**
  để khỏi phải đợi. Treo **2 lượt liền** sẽ bị **xử THUA**.

| Vật phẩm | Tác dụng |
|---|---|
| 🔍 Kính soi | Nhìn trộm lá kế tiếp (chỉ bạn thấy) |
| 💊 Thuốc hồi phục | +1 ❤ |
| 📻 Máy dò | Đếm số đỏ/đen còn lại, dò trộm 1 lá phía sau, tính xác suất lá kế ra ĐỎ |
| 🃏 Lá bài bí ẩn | Bẻ luật: Lời nguyền kép (ĐỎ x2) · Đảo chiều · Xáo lại · Xiềng xích (đối thủ mất lượt) · Cống nạp (cướp đồ) · Tráo túi · Ánh nến ban phước (mọi người +1 ❤) |
| ⏳ Đồng hồ cát | +30 giây suy nghĩ |
| 🪞 Gương nứt | Lá ĐỎ kế tiếp nhắm vào bạn sẽ **dội ngược** về kẻ lật |
| 🧿 Bùa hộ mệnh | Chặn lần mất máu kế tiếp |
| 🕯️ Nến | Đốt bỏ lá trên cùng, cả bàn thấy nó màu gì |
| 🩸 Khế ước máu | -1 ❤ đổi lấy 2 vật phẩm (không dùng được khi còn 1 ❤) |
| 🎲 Xúc xắc vận mệnh | Gieo 1–6: mất máu · nhặt đồ · hồi máu · lời nguyền kép |

### Sự kiện vòng
Từ vòng 2, mỗi vòng có 40% xảy ra một sự kiện: 🌕 **Trăng máu** (ĐỎ gây thêm 1) · 🌫️ **Sương mù** (giấu số đỏ/đen) ·
🎁 **Hào phóng** (3 vật phẩm) · 🏜️ **Hạn hán** (không chia đồ) · 🍷 **Yến tiệc** (mọi người +1 ❤) · 🕳️ **Lễ đen** (nhiều lá ĐEN).

### 🔫 Bàn ổ quay (5 hoặc 6 viên)
Thay xấp bài bằng một khẩu ổ quay 5 hoặc 6 ngăn: mỗi vòng Nhà Cái nhét vài viên **ĐẠN THẬT** (mất 1 ❤)
và để còn lại **Ổ TRỐNG**, rồi xoay ổ. Tới lượt, bạn bóp cò về mình (ổ trống thì được bắn tiếp) hoặc chĩa về đối thủ.
Luật, vật phẩm và Nhà Cái giống hệt bàn bài; chỉ đổi hình, chữ, GIF (lên cò, ĐÙNG! hoặc CẠCH.) và âm thanh.
Chọn khi tạo phòng: `/br create ... ban:🔫 Ổ quay 6 viên` hoặc `tbr tao pvp sung` / `tbr tao solo sung5`.
Đây là trò chơi giả tưởng: không có người, không có máu me, chỉ có ổ quay và lá bùa.

### 🍷💣📦🎈🥠 Năm kiểu bàn mới
Luật y hệt, chỉ đổi đồ vật, chữ, emoji và GIF:

| Kiểu bàn | Trúng (mất ❤) | Trượt (đi tiếp) | Gõ khi tạo phòng |
|---|---|---|---|
| 🍷 Khay ly độc | **LY ĐỘC** | **LY LÀNH** | `tbr tao solo ly` |
| 💣 Gỡ bom | **DÂY NỔ** | **DÂY CÂM** | `tbr tao pvp bom` |
| 📦 Rương quỷ | **RƯƠNG QUỶ** | **RƯƠNG RỖNG** | `tbr tao multi ruong` |
| 🎈 Chùm bóng bay | **BÓNG NỔ** | **BÓNG XÌ** | `tbr tao solo bong` |
| 🥠 Bánh may rủi | **BÁNH NGUYỀN** | **BÁNH MAY** | `tbr tao pvp banh` |

Lệnh gạch chéo: `/br create ... ban:🍷 Khay ly độc`. Nút bấm đổi theo bàn: *Tự uống / Ép đối thủ uống*,
*Tự cắt dây / Bắt đối thủ cắt*, *Tự mở rương / Đẩy rương cho đối thủ*.

### Độ khó Nhà Cái (chế độ solo)
| Độ khó | Nhà Cái | Xu khi thắng |
|---|---|---|
| 😶 Dễ | Hay đoán bừa, ít dùng đồ | x0.6 |
| 🎩 Thường | Đếm bài, dùng đồ có tính toán | x1 |
| 👁️ Ác mộng | +1 ❤, +1 vật phẩm mỗi vòng, không bao giờ sai | x2 |

## Nhà Cái biết học
- **Huấn luyện trước bằng tự đấu**: `scripts/train_dealer.py` cho Nhà Cái đấu hàng triệu ván với 4 kiểu người chơi giả lập
  (cao thủ đếm bài, người đếm bài thường, kẻ hung hăng, người bấm bừa) và tiến hoá dần 15 ngưỡng quyết định
  (khi nào ném lá về đối thủ, khi nào soi, đốt nến, đeo bùa, ký khế ước...). Kết quả nằm trong `game/dealer_weights.json`,
  bot tự đọc khi khởi động. Muốn huấn luyện thêm: `python scripts/train_dealer.py` (học tiếp từ bản đang dùng,
  chỉ lưu khi thắng nhiều hơn trên bộ ván mới; thêm `--gens 100` để lâu hơn, `--fresh` để học lại từ đầu).
  Đối thủ tập gồm cả **chính nó bản trước** (tự đấu để vượt qua chính mình). Sau khoảng 20 triệu ván,
  Nhà Cái (độ khó Thường) thắng 62% cao thủ đếm bài, 83% người đếm bài thường, 75% kẻ hung hăng, 96% người bấm bừa,
  và thắng bản trước của chính nó 50,5%. Nó còn học 2 kỹ năng: **kết liễu** (đối thủ còn đúng 1 lá ĐỎ là chết thì ném
  dù khả năng ĐỎ thấp) và **liều khi sắp chết** (còn 1 ❤ thì gần như không bao giờ lật về mình nếu chưa chắc ĐEN).
  Xem hồ sơ Nhà Cái: `tbr nhacai`.
- **Không phí thông tin**: đã soi bằng Kính soi / Nến hoặc suy ra chắc chắn màu lá kế tiếp thì Nhà Cái không bao giờ
  lật ĐỎ về mình hay ném ĐEN cho đối thủ, kể cả ở độ khó Dễ (Dễ chỉ đoán bừa khi chưa biết gì).
- **Nhớ mặt từng người chơi**: Nhà Cái ghi lại 10 ván gần nhất bạn đấu với nó và thói quen của bạn khi chưa chắc màu bài.
  Bạn thắng nó càng nhiều thì nó càng cảnh giác:

  | Mức | Khi nào | Nhà Cái |
  |---|---|---|
  | 🧐 Cảnh giác | thắng ≥ 40% | sơ suất ít đi hẳn (ở độ khó Dễ) |
  | 😠 Ghi thù | thắng ≥ 55% hoặc thắng 3 ván liền | không sơ suất, thêm 1 vật phẩm mỗi vòng |
  | 👁️ Thù dai | thắng ≥ 70% | như trên + thêm 1 ❤ |

  Mỗi mức cảnh giác cộng thêm x0.25 xu khi bạn thắng. Gặp người hay ném bài về nó, Nhà Cái đeo bùa hộ mệnh sớm hơn.

## Thắng được gì?
- **Xu 🪙**: ngồi vào bàn +10, thắng +50 (+15 mỗi đối thủ thêm), thắng còn nguyên máu +25,
  thắng khi chỉ còn 1 ❤ +25, chuỗi thắng +10/trận (tối đa +50), vô địch giải đấu +200.
  Điểm danh mỗi ngày +100 (liên tiếp mỗi ngày +20, tối đa 7 ngày). Đầu hàng không có thưởng.
- **Danh hiệu**: 21 danh hiệu chia 4 cấp Đồng / Bạc / Vàng / Huyết. 18 cái mở khoá bằng thành tích
  (thắng 5 trận liền, thắng Nhà Cái Ác mộng, vô địch giải...), 3 cái mua ở cửa hàng.
  Danh hiệu đang đeo hiện cạnh tên bạn trên bàn chơi. Mở khoá thì có GIF *"DANH HIỆU MỚI"*.
- **Nhiệm vụ 📜**: xem phần dưới.
- **Thẻ hồ sơ**: `tbr tk` vẽ một thẻ ảnh có avatar, danh hiệu, tỉ lệ thắng, ví, chuỗi thắng, lãi mini game...
- Bảng xếp hạng theo số trận thắng hoặc theo xu.

## Chuyển xu 💸
- `tbr chuyen @người 500 [lời nhắn]` (bí danh `ck`, viết `2k` = 2000) hoặc `/xu chuyen`.
- Từ 1000 xu trở lên phải bấm **✅ Xác nhận chuyển** (chỉ người chuyển bấm được) để tránh gõ nhầm.
- Mỗi người chuyển tối đa 20.000 xu mỗi ngày (chống nuôi tài khoản phụ). Không chuyển cho bot hay cho chính mình.
- `tbr lichsu` hoặc `/xu lichsu`: 10 giao dịch gần nhất.

## Giveaway xu 🎉
- Tặng xu của bạn: `tbr gw 1000 3 30p Mừng server 100 người` (1000 xu, 3 người thắng, quay sau 30 phút).
  Thời gian viết `30p`, `2h`, `1d` (tối đa 7 ngày); tối đa 10 người thắng; xu chia đều, phần lẻ cho người đầu.
- Xu của người tặng bị giữ ngay khi tạo. Không ai tham gia hoặc huỷ (`tbr gw huy <số>`) thì xu được trả lại.
- Mọi người bấm nút **🎉 Tham gia** (bấm lần nữa để rút). Người tặng không tự tham gia được.
- Hết giờ bot tự quay số bằng GIF cuộn tên chậm dần rồi dừng ở người thắng, trả xu ngay. `tbr gw end <số>` để quay sớm.
- Admin (quyền Quản lý server) tặng xu của server: `tbr gw admin 5000 5 1d` (tối đa 50.000 xu mỗi giveaway).
- Giveaway lưu trong database: bot khởi động lại giữa chừng vẫn quay số đúng hạn và nút Tham gia vẫn bấm được.
- Tối đa 5 giveaway cùng lúc mỗi server. Xem đang mở: `tbr gw ds`. Lệnh gạch chéo: `/gw tao`, `/gw end`, `/gw huy`, `/gw ds`.

## Nhiệm vụ (cày xu)
- **Hằng ngày**: mỗi người 3 nhiệm vụ riêng (đổi lúc 0h giờ VN), ví dụ chơi 3 ván, gây 4 lá ĐỎ, thắng 1 ván ổ quay,
  cược 500 xu ở mini game. Xong cả 3 được thưởng thêm 100 xu.
- **Hằng tuần**: 2 nhiệm vụ lớn hơn (400–600 xu), đổi tối Chủ nhật.
- **Nhiệm vụ server**: admin (quyền Quản lý server) tự tạo cho cả server, tối đa 5 cái cùng lúc, thưởng tối đa 2000 xu/người:
  `/nv tao` hoặc `tbr nv tao thang 10 500 7 Đêm Trăng Máu` (thắng 10 ván, 500 xu, 7 ngày). `tbr nv sukien` xem các việc đặt được.
- Tiến độ tự cộng khi chơi. `tbr nv` hiện **bảng nhiệm vụ dạng ảnh** với nút **🪙 Nhận tất cả**; `tbr nv nhan` để nhận nhanh.
- Danh hiệu mới: *Kẻ Cày Thuê* (20 nhiệm vụ), *Thợ Săn Tiền Thưởng* (75 nhiệm vụ), *Tay Súng Lạnh Lùng* (thắng 10 ván ổ quay).

## Cược xu giữa người chơi
Tạo phòng PvP / nhiều người / giải đấu kèm mức cược: `/br create ... cuoc:200` hoặc `tbr tao pvp 4 200xu`.
Ai vào bàn phải đủ xu; lúc bắt đầu, xu của mọi người được giữ vào **hũ** (hiện trên bàn chơi).
Người thắng (hoặc nhà vô địch giải đấu) ăn cả hũ, Nhà Cái thu 5% phí bàn. Đầu hàng hay bị xử thua thì mất phần cược.
Ván bị lỗi giữa chừng thì xu được trả lại. Chế độ solo không cược được.

## Mini game
Lệnh `/mg ...` hoặc `tbr ...`. Cược 10–5000 xu, gõ số, `1k`, `nua` (nửa ví) hoặc `tat` (tất tay).
Mỗi trò có GIF hồi hộp riêng, kết quả chỉ hiện khi GIF chạy xong.

| Trò | Lệnh `tbr` | Cách chơi | Trả về kỳ vọng |
|---|---|---|---|
| 🟥 Đỏ hay Đen | `lat do 100` | Đoán màu lá bài, trúng x1.9 | 95% |
| 🎲 Tài Xỉu | `tx tai 100` | 3 xúc xắc trong bát: Tài/Xỉu x2, Bão x30 | 97% / 83% |
| 📈 Cao Thấp | `ct 100` | Đoán lá kế cao hay thấp, nhân dồn tới 10 bước, chốt lúc nào tuỳ bạn | 96% |
| 💣 Bãi Bài Đỏ | `dm 100 3` | 20 lá úp giấu 1–10 lá ĐỎ: lật lá ĐEN để nhân xu, dính ĐỎ mất hết | 97% |
| 🎡 Vòng Quay | `quay 100` | Bánh xe 16 ô, cao nhất x5 | 97% |
| 🧰 Ba Cái Rương | `ruong 100` | Chọn 1 trong 3: x2.4 / x0.5 / trống | 97% |
| ⚔️ Thách Đấu | `td @người 100` | Hai người đấu tổng 2 xúc xắc, ai cao hơn ăn cả (phí 5%) | — |
| 🦀 Bầu Cua | `bc cua 100` | Chọn 1 trong 6 con, lắc 3 xúc xắc: 1 con x2, 2 con x3, 3 con x10 | 95% |
| 🃏 Xì Dách | `xd 100` | Rút / Dằn sát 21 hơn Nhà Cái: thắng x2, Xì Dách x2.5, Xì Bàn x3, Ngũ Linh x3 | ~97% |
| 🐎 Đua Ngựa | `dn 3 100` | Chọn 1 trong 5 con ngựa, về nhất ăn x4.75 | 95% |
| 🎰 Nổ Hũ | `nohu 100` | 3 cuộn: 2 hình giống x1.5, 3 hình giống x6 … x100 | 94% |
| ✂️ Oẳn Tù Tì | `keo bua 100` | Kéo / Búa / Bao với Nhà Cái: thắng x1.92, hoà trả lại | 97% |
| 🐉 Rồng Hổ | `rh rong 100` | Mỗi bên 1 lá, bên cao hơn x2 (ra Hoà trả nửa) · đặt Hoà x12.5 | 96% |
| 🔢 Đoán Số | `so 7 100` | Đoán số 1–10 Nhà Cái quay ra: trúng x9.5 | 95% |

![mini game](docs/preview_minigames.png)

`tbr mg` xem danh sách. Danh hiệu mới: **Con Nghiện Lá Bài** (100 lượt mini game), **Thần Bài** (lãi 3000 xu),
**Kẻ Tất Tay** (ăn hũ từ 1000 xu). Xu chỉ là xu ảo trong game, không quy đổi ra tiền thật.

## Nhạc nền
Bật âm thanh khi tạo phòng (`am_thanh: True` hoặc `tbr tao ... on`) lúc bạn đang ở kênh voice:
bot phát **nhạc chủ đề** suốt ván, chuyển sang **"Sợi tóc"** khi có người chỉ còn 1 ❤,
rồi **nhạc thắng / thua** lúc kết thúc, chồng lên tiếng tim đập và tiếng lật bài.
Không cần ffmpeg. `/br nhac` (hoặc `tbr nhac`) gửi bản nhạc dạng file để nghe trong kênh chat.

## Hồi hộp, không ra kết quả ngay
Mỗi lần lật bài, bot sửa tin nhắn qua nhiều nhịp:
1. **GIF tim đập**: lá bài run rẩy, viền đỏ đập theo nhịp tim, kèm thoại của Nhà Cái.
2. Lúc căng thẳng (người bị nhắm chỉ còn 1 ❤) thì thêm nhịp *"Không ai dám thở..."*.
3. **GIF lật bài**: nhấc lên, rung mạnh dần, đôi khi **lật nửa chừng rồi đặt xuống** ("KHOAN ĐÃ..."),
   rồi mới lật thật: ĐỎ thì loé đỏ, rung màn hình, máu bắn; ĐEN thì tắt lịm, khói tan.
   Nếu đang có hiệu ứng Đảo chiều, lá sẽ đổi màu ngay trước mắt.
4. Sau cùng mới hiện bàn chơi kèm kết quả.

File GIF luôn được đặt tên `reveal.gif`, nên nhìn tên file không đoán được kết quả.

## Cài đặt
1. Vào https://discord.com/developers/applications, chọn **New Application**, mở tab **Bot** rồi bấm **Reset Token** để lấy token.
2. Mở **OAuth2 → URL Generator**, chọn scope `bot` + `applications.commands` và các quyền:
   Send Messages, Embed Links, Attach Files, Use External Emojis, Read Message History
   (muốn có âm thanh thì thêm Connect + Speak). Mở link vừa tạo để mời bot vào server.
   Ở tab **Bot**, bật **Message Content Intent** để dùng được lệnh tiền tố `tbr`.
3. Cài và chạy:
   ```bash
   pip install -r requirements.txt
   cp .env.example .env        # điền DISCORD_TOKEN (và GUILD_ID nếu muốn lệnh hiện ngay)
   python main.py
   ```
   Lần chạy đầu, bot tự **upload 26 emoji đã vẽ** thành *application emoji* của bot,
   nên không cần quyền quản lý emoji của server.
4. Âm thanh (tuỳ chọn, **không cần ffmpeg**): tạo phòng với `am_thanh: True` trong lúc bạn đang ở một kênh voice,
   bot sẽ vào kênh đó, phát nhạc nền và tiếng tim đập, tiếng "đùng" khi ra ĐỎ, tiếng thở phào khi ra ĐEN.

### Sao lưu dữ liệu lên Discord
Thống kê nằm trong file `stats.db`. Nhiều host miễn phí xoá ổ đĩa mỗi lần khởi động lại, nên bot có thể tự lưu một bản lên một kênh Discord:

1. Tạo một kênh **riêng tư** (chỉ bot và admin thấy), cho bot quyền View Channel, Send Messages, Attach Files, Read Message History và Manage Messages (để xoá bản cũ).
2. Bật Developer Mode, chuột phải vào kênh, chọn **Copy Channel ID**, rồi dán vào `.env`:
   ```
   BACKUP_CHANNEL_ID=123456789012345678
   BACKUP_INTERVAL_MIN=60   # mỗi 60 phút, chỉ khi có thay đổi
   BACKUP_KEEP=10           # giữ 10 bản mới nhất
   ```

Bot sẽ tự:
- **sao lưu định kỳ** mỗi khi có ván mới được ghi, và sao lưu thêm một bản lúc tắt bot. Mỗi bản là file `.db.gz` kèm mã SHA-256 để phát hiện file bị sửa hoặc hỏng.
- **khôi phục khi khởi động** nếu database trên máy trống. Nếu bản mới nhất hỏng, bot thử tiếp các bản cũ hơn.
- **không đăng bản trùng**: dữ liệu giống hệt bản mới nhất trên kênh thì bỏ qua.

Lệnh `/br backupdb` (dành cho admin server hoặc chủ bot):
| Hành động | |
|---|---|
| 💾 Sao lưu ngay | Gửi bản mới lên kênh |
| 📋 Danh sách | Liệt kê các bản kèm ID tin nhắn |
| ♻️ Khôi phục | **Chỉ chủ bot**. Chọn bản mới nhất hoặc nhập `ma_tin_nhan`. Có nút xác nhận, và bot tự sao lưu dữ liệu hiện tại trước khi ghi đè |

> Bản sao lưu chứa ID và tên Discord của người chơi, nên hãy để kênh ở chế độ riêng tư.

### Vẽ lại hình
Sửa `render/art.py` rồi chạy:
```bash
python scripts/generate_assets.py     # vẽ lại emoji + GIF + âm thanh vào assets/
python main.py --resync-emojis        # upload lại emoji lên Discord
```

## Lệnh
Có hai cách gõ, kết quả như nhau:
- **Lệnh gạch chéo**: `/br create ...`
- **Lệnh tiền tố `tbr`**: `tbr create pvp 5`, `tbr tao solo`, `tbr vao`, `tbr batdau`, `tbr do`, `tbr ff`...
  Gõ `thelp` (hoặc `tbr`) để xem bảng hướng dẫn. Nhận cả `Tbr`, `TBR` và `t br`. Nhắc tên bot (`@BànRủi br ...`) cũng được.

Đổi tiền tố bằng `PREFIX=` trong `.env`, để trống thì chỉ còn `/br`. Muốn dùng tiền tố phải bật
**Message Content Intent**: Developer Portal → Bot → Privileged Gateway Intents.

Với lệnh tiền tố, câu trả lời riêng tư như kho đồ hay trạng thái bàn được giấu sau nút **👁 Xem (chỉ mình bạn)**,
nên không lộ kết quả Kính soi cho cả kênh.

| Lệnh | Bí danh `tbr` | Chức năng |
|---|---|---|
| `create <pvp\|multi\|solo\|giai> [máu] [on] [de\|thuong\|acmong] [sung\|sung5\|ly\|bom\|ruong\|bong\|banh] [200xu]` | `tao` | Tạo phòng (`on` = bật nhạc/âm thanh voice, độ khó cho solo, kiểu bàn) |
| `join` / `leave` | `vao` / `roi` | Vào / rời phòng |
| `start` | `batdau` | Bắt đầu |
| `inventory` | `do`, `inv`, `kho` | Kho đồ |
| `status` | `st` | Trạng thái |
| `surrender` | `dauhang`, `ff` | Đầu hàng |
| `stats [@người]` | `tk` | Thống kê |
| `top [xu]` | `bxh` | Bảng xếp hạng (theo thắng hoặc xu) |
| `daily` | `diemdanh`, `dd` | Điểm danh nhận xu |
| `xu` | `vi` | Xem ví |
| `danhhieu [mã]` | `dh` | Xem / đeo danh hiệu |
| `shop` · `mua <mã>` | `cuahang` | Cửa hàng danh hiệu |
| `nhac [chude\|cang\|thang\|thua]` | `music` | Nghe nhạc nền |
| `help` | `luat` | Luật chơi |
| `backupdb <backup\|list\|restore> [id]` | `backup` | Sao lưu dữ liệu |
| `gw <xu> [số người] [thời gian] [lời nhắn]` · `gw admin ...` · `gw ds\|end\|huy` | `giveaway`, `tang` | Giveaway xu |
| `nhacai` | `nc`, `dealer` | Hồ sơ Nhà Cái |
| `chuyen @người <xu> [lời nhắn]` · `lichsu` | `ck` · `ls` | Chuyển xu / lịch sử giao dịch |
| `nv [nhan\|server\|sukien]` | `nhiemvu`, `q` | Bảng nhiệm vụ / nhận thưởng |
| `nv tao <việc> <số lần> <xu> [ngày] <tên>` · `nv xoa <số>` | | Admin tạo / xoá nhiệm vụ server |

### Tham số lệnh gạch chéo
| Lệnh | Chức năng |
|---|---|
| `/br create che_do mau am_thanh do_kho cuoc ban` | Tạo phòng: PvP, Nhiều người (2–4), Solo với Nhà Cái, Giải đấu (2–8) |
| `/br join` · `/br leave` | Vào / rời phòng chờ (hoặc bấm nút) |
| `/br start` | Bắt đầu (chủ phòng) |
| `/br inventory` | Kho đồ + nút dùng vật phẩm (chỉ bạn thấy) |
| `/br status` | Trạng thái bàn / bảng đấu |
| `/br surrender` | Đầu hàng (trong giải đấu thì rút khỏi giải) |
| `/br stats [nguoi_choi] [bang]` | Thống kê, ví, danh hiệu + bảng xếp hạng |
| `/br daily` | Điểm danh nhận xu |
| `/br danhhieu [deo]` | Xem / đeo danh hiệu |
| `/br shop [mua]` | Cửa hàng danh hiệu |
| `/br nhac [bai]` | Gửi bản nhạc nền |
| `/br backupdb` | Sao lưu / danh sách / khôi phục dữ liệu qua kênh Discord (admin) |
| `/br help` | Luật chơi |
| `/nv xem` · `/nv nhan` | Bảng nhiệm vụ (ảnh) · nhận thưởng |
| `/nv tao` · `/nv xoa` · `/nv server` · `/nv sukien` | Nhiệm vụ server (admin tạo / xoá) |

Trong ván có 4 nút: **Lật cho mình**, **Lật cho đối thủ** (từ 3 người trở lên sẽ hiện menu chọn mục tiêu), **Vật phẩm**, **Diễn biến**.

## Cấu trúc
```
game/engine.py      luật chơi thuần Python (không phụ thuộc Discord)
game/dealer.py      Nhà Cái AI (trọng số huấn luyện, trí nhớ người chơi) + kho thoại
game/dealer_weights.json  trọng số Nhà Cái sau huấn luyện
scripts/train_dealer.py   huấn luyện Nhà Cái bằng tự đấu
game/tournament.py  nhánh đấu loại trực tiếp (miễn đấu, rút lui)
game/progress.py    xu, danh hiệu, cửa hàng
game/quests.py      nhiệm vụ ngày / tuần / server
game/skins.py       đổi lời kể giữa các kiểu bàn (bài, ổ quay, ly độc, gỡ bom, rương quỷ)
render/theme_art.py vẽ ly / bom / rương / bóng bay / bánh may rủi, GIF chia vòng và mở
render/minigame_art2.py  GIF Bầu Cua, Xì Dách, Đua Ngựa, Nổ Hũ, Oẳn Tù Tì, Rồng Hổ, Đoán Số
render/gun_art.py   vẽ ổ quay, GIF lên cò / ĐÙNG! / CẠCH.
render/cards_art.py ảnh bảng nhiệm vụ + thẻ hồ sơ
bot/quests.py       lệnh /nv
bot/trade.py        chuyển xu giữa người chơi (/xu)
bot/giveaway.py     lệnh /gw, nút Tham gia bền qua khởi động lại, hẹn giờ quay số
game/giveaway.py    luật giveaway (chia xu, chọn người thắng, đọc thời gian)
render/giveaway_art.py  GIF quay số
render/art.py       vẽ emoji, lá bài, bàn chơi, mọi GIF
render/sfx.py       tổng hợp âm thanh .wav
render/music.py     soạn 4 bản nhạc nền bằng numpy
render/minigame_art.py  GIF mini game (bát Tài Xỉu, vòng quay, rương, Cao Thấp, thách đấu)
game/minigames.py   luật + tỉ lệ trả thưởng các mini game
bot/minigames.py    lệnh /mg và nút bấm mini game
bot/voice.py        trộn nhạc nền + hiệu ứng phát trong kênh voice
bot/session.py      một ván đang chạy: hoạt cảnh, nút bấm, hẹn giờ, lượt AI
bot/cog.py          lệnh /br, phòng chờ, giải đấu, thống kê
storage/stats.py    SQLite (+ chụp / khôi phục snapshot)
bot/backup.py       sao lưu database lên kênh Discord
bot/prefix.py       lệnh tiền tố tbr (dùng lại logic của /br)
tests/              test luật + giả lập Discord chạy trọn ván
```

Chạy test: `python -m pytest -q`

Font: Anton & Be Vietnam Pro (SIL Open Font License, xem `assets/fonts/OFL-*.txt`).
