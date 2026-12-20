# 🩸 BÀN RỦI — Discord bot

Trò chơi **xác suất, đọc tâm lý** trên Discord: bàn chơi u tối, Nhà Cái bí ẩn, vật phẩm chiến thuật.
Không có vũ khí, chỉ có một xấp bài úp gồm lá **ĐỎ** (lời nguyền) và lá **ĐEN** (lá trống).

Toàn bộ emoji, lá bài, bàn chơi, GIF và âm thanh đều được **vẽ/tổng hợp bằng code**
(`render/art.py`, `render/sfx.py`), không dùng ảnh hay âm thanh lấy từ nơi khác.

![bàn chơi](docs/preview_board.png)
![emoji](docs/preview_emojis.png)

## Luật chơi
- Đầu mỗi vòng, Nhà Cái nạp bài và **công bố số ĐỎ/ĐEN**, rồi xáo lên (có GIF nạp bài theo đúng số lá).
- Tới lượt, bạn lật lá trên cùng và chọn hướng nó về ai:
  - Về **đối thủ**: ĐỎ → đối thủ mất 1 ❤. ĐEN → hết lượt.
  - Về **chính mình**: ĐỎ → bạn mất 1 ❤. ĐEN → an toàn **và được đi tiếp**.
- Hết bài thì sang vòng mới, mỗi người nhận 2 vật phẩm (tối đa 6). Ai còn trụ lại cuối cùng sẽ thắng.
- Mỗi lượt có 60 giây (hiện đồng hồ đếm ngược ngay trong embed). Hết giờ thì bài tự lật về bạn, bỏ lượt 3 lần liền sẽ bị loại.

| Vật phẩm | Tác dụng |
|---|---|
| 🔍 Kính soi | Nhìn trộm lá kế tiếp (chỉ bạn thấy) |
| 💊 Thuốc hồi phục | +1 ❤ |
| 📻 Máy dò | Đếm số đỏ/đen còn lại, dò trộm 1 lá phía sau, tính xác suất lá kế ra ĐỎ |
| 🃏 Lá bài bí ẩn | Bẻ luật: Lời nguyền kép (ĐỎ x2) · Đảo chiều · Xáo lại · Xiềng xích (đối thủ mất lượt) · Cống nạp (cướp đồ) |
| ⏳ Đồng hồ cát | +30 giây suy nghĩ |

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
   Lần chạy đầu, bot tự **upload 16 emoji đã vẽ** thành *application emoji* của bot,
   nên không cần quyền quản lý emoji của server.
4. Âm thanh (tuỳ chọn): cần `ffmpeg`. Tạo phòng với `am_thanh: True` trong lúc bạn đang ở một kênh voice,
   bot sẽ vào kênh đó và phát tiếng tim đập, tiếng "đùng" khi ra ĐỎ, tiếng thở phào khi ra ĐEN.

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
| `create <pvp\|multi\|solo\|giai> [máu] [on]` | `tao` | Tạo phòng (`on` = bật âm thanh voice) |
| `join` / `leave` | `vao` / `roi` | Vào / rời phòng |
| `start` | `batdau` | Bắt đầu |
| `inventory` | `do`, `inv`, `kho` | Kho đồ |
| `status` | `st` | Trạng thái |
| `surrender` | `dauhang`, `ff` | Đầu hàng |
| `stats [@người]` | `tk` | Thống kê |
| `help` | `luat` | Luật chơi |
| `backupdb <backup\|list\|restore> [id]` | `backup` | Sao lưu dữ liệu |

### Tham số lệnh gạch chéo
| Lệnh | Chức năng |
|---|---|
| `/br create che_do mau am_thanh` | Tạo phòng: PvP, Nhiều người (2–4), Solo với Nhà Cái, Giải đấu (2–8) |
| `/br join` · `/br leave` | Vào / rời phòng chờ (hoặc bấm nút) |
| `/br start` | Bắt đầu (chủ phòng) |
| `/br inventory` | Kho đồ + nút dùng vật phẩm (chỉ bạn thấy) |
| `/br status` | Trạng thái bàn / bảng đấu |
| `/br surrender` | Đầu hàng (trong giải đấu thì rút khỏi giải) |
| `/br stats [nguoi_choi]` | Thống kê + bảng xếp hạng |
| `/br backupdb` | Sao lưu / danh sách / khôi phục dữ liệu qua kênh Discord (admin) |
| `/br help` | Luật chơi |

Trong ván có 4 nút: **Lật cho mình**, **Lật cho đối thủ** (từ 3 người trở lên sẽ hiện menu chọn mục tiêu), **Vật phẩm**, **Diễn biến**.

## Cấu trúc
```
game/engine.py      luật chơi thuần Python (không phụ thuộc Discord)
game/dealer.py      Nhà Cái AI (đếm bài, dùng đồ có tính toán) + kho thoại
game/tournament.py  nhánh đấu loại trực tiếp (miễn đấu, rút lui)
render/art.py       vẽ emoji, lá bài, bàn chơi, mọi GIF
render/sfx.py       tổng hợp âm thanh .wav
bot/session.py      một ván đang chạy: hoạt cảnh, nút bấm, hẹn giờ, lượt AI
bot/cog.py          lệnh /br, phòng chờ, giải đấu, thống kê
storage/stats.py    SQLite (+ chụp / khôi phục snapshot)
bot/backup.py       sao lưu database lên kênh Discord
bot/prefix.py       lệnh tiền tố tbr (dùng lại logic của /br)
tests/              test luật + giả lập Discord chạy trọn ván
```

Chạy test: `python -m pytest -q`

Font: Anton & Be Vietnam Pro (SIL Open Font License, xem `assets/fonts/OFL-*.txt`).
