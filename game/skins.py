"""Các kiểu bàn dùng chung một bộ luật:
- "bai": xấp bài úp, lá ĐỎ (lời nguyền) / lá ĐEN (trống).
- "sung": khẩu ổ quay 5 hoặc 6 ngăn nạp ĐẠN THẬT (đạn nguyền) / Ổ TRỐNG.
- "ly": khay ly — LY ĐỘC / LY LÀNH.  "bom": bó dây — DÂY NỔ / DÂY CÂM.  "hop": chồng rương — RƯƠNG QUỶ / RƯƠNG RỖNG.
- "bong": chùm bóng — BÓNG NỔ / BÓNG XÌ.  "banh": đĩa bánh may rủi — BÁNH NGUYỀN / BÁNH MAY.
Luật không đổi — chỉ đổi lời kể, nút bấm và hình ảnh."""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Skin:
    key: str
    name: str
    unit: str              # "lá" / "viên"
    red: str
    black: str
    red_emoji: str
    black_emoji: str
    deck_emoji: str
    btn_self: str
    btn_other: str
    ask_target: str
    busy: str
    footer: str
    rules: list[tuple[str, str]] = field(default_factory=list)
    decor: list[tuple[str, str]] = field(default_factory=list)  # thay nguyên văn, an toàn cho mọi lời kể
    # kiểu bàn mới dùng mẫu câu thay cho nhánh if (bai/sung giữ nguyên lời cũ)
    gif_prefix: str = ""          # "gun_", "ly_"... tên GIF hồi hộp/lật riêng
    board_title: str = "BÀN RỦI"
    sfx: tuple[str, str, str] = ("red", "black", "shuffle")   # trúng, trượt, chia vòng
    lead_tpl: str = ""            # {back} {actor} {toward}
    timeout_tpl: str = ""
    round_tpl: str = ""           # {n} {reds} {blacks} {R} {B}
    round_hidden_tpl: str = ""
    hit_tpl: str = ""             # {actor} {who}
    miss_tpl: str = ""
    reflect: str = "lời nguyền ngược lại!"

    def dress(self, text: str) -> str:
        """Đổi biểu tượng / câu cố định của bàn bài sang kiểu bàn này (không đụng tên người)."""
        for a, b in self.decor:
            text = text.replace(a, b)
        return text

    def tr(self, text: str) -> str:
        """Đổi lời kể từ bản 'bài' sang kiểu bàn này."""
        if not self.rules or not text:
            return text
        keep = "\x00"
        text = text.replace("Lá bài bí ẩn", keep + "A").replace("lá bài bí ẩn", keep + "B")
        for pat, rep in self.rules:
            text = re.sub(pat, rep, text)
        return text.replace(keep + "A", "Lá bài bí ẩn").replace(keep + "B", "lá bài bí ẩn")

    def lead(self, actor: str, toward: str, back: str, timeout: bool) -> str:
        if self.lead_tpl:
            return self.timeout_tpl if timeout else self.lead_tpl.format(back=back, actor=actor, toward=toward)
        if self.key == "sung":
            if timeout:
                return f"⌛ Hết giờ! Bàn tay run rẩy tự chĩa nòng về **chính mình**..."
            return f"{back} **{actor}** nâng khẩu ổ quay, chĩa nòng về {toward}... ngón tay đặt lên cò."
        if timeout:
            return "⌛ Hết giờ! Bàn tay run rẩy tự lật về **chính mình**..."
        return f"{back} **{actor}** rút lá trên cùng... và hướng nó về {toward}."

    def round_text(self, number: int, reds: int, blacks: int, hidden: bool, E) -> str:
        if self.round_tpl:
            tpl = self.round_hidden_tpl if hidden else self.round_tpl
            return tpl.format(n=number, total=reds + blacks, reds=reds, blacks=blacks,
                              R=E(self.red_emoji), B=E(self.black_emoji))
        if self.key == "sung":
            if hidden:
                return (f"**VÒNG {number}** — Nhà Cái nạp **{reds + blacks}** ổ trong màn sương... không ai thấy bao nhiêu viên ĐẠN THẬT.\n"
                        "*Chỉ còn trực giác. Hoặc Máy dò.*")
            return (f"**VÒNG {number}** — Nhà Cái nhét **{reds}** {E(self.red_emoji)} ĐẠN THẬT và để **{blacks}** {E(self.black_emoji)} Ổ TRỐNG, "
                    "rồi xoay ổ vù vù.\n*Nhớ kỹ đi. Sau đây chỉ còn tiếng cách cách.*")
        if hidden:
            return (f"**VÒNG {number}** — Nhà Cái nạp **{reds + blacks}** lá trong màn sương... "
                    "không ai thấy bao nhiêu lá ĐỎ.\n*Chỉ còn trực giác. Hoặc Máy dò.*")
        return (f"**VÒNG {number}** — Nhà Cái nạp **{reds}** {E('br_red')} ĐỎ và "
                f"**{blacks}** {E('br_black')} ĐEN rồi xáo lên.\n*Nhớ kỹ đi. Sau đây chỉ còn mặt lưng.*")

    def result(self, red: bool, actor: str, who: str) -> str:
        if self.hit_tpl:
            return (self.hit_tpl if red else self.miss_tpl).format(actor=actor, who=who)
        if self.key == "sung":
            return f"**ĐÙNG! ĐẠN THẬT!** {actor} bóp cò về {who}" if red else f"**Cạch... Ổ TRỐNG.** {actor} bóp cò về {who}"
        return f"**ĐỎ!** {actor} lật về {who}" if red else f"**ĐEN.** {actor} lật về {who}"


BAI = Skin(
    key="bai", name="🎴 Xấp bài", unit="lá", red="ĐỎ", black="ĐEN", red_emoji="br_red", black_emoji="br_black",
    deck_emoji="br_back", btn_self="Lật cho mình", btn_other="Lật cho đối thủ", ask_target="Hướng lá bài về ai?",
    busy="Bài đang được lật, chờ chút...",
    footer="Lật bài cho mình: ĐEN thì được đi tiếp • Lật cho đối thủ: ĐỎ thì họ mất máu",
)

SUNG = Skin(
    key="sung", name="🔫 Ổ quay", unit="viên", red="ĐẠN THẬT", black="Ổ TRỐNG", red_emoji="br_bullet",
    black_emoji="br_chamber", deck_emoji="br_gun", btn_self="Bóp cò về mình", btn_other="Bóp cò về đối thủ",
    ask_target="Chĩa nòng về ai?", busy="Búa đang lên cò, chờ chút...",
    footer="Bóp cò về mình: Ổ TRỐNG thì được bắn tiếp • Về đối thủ: ĐẠN THẬT thì họ mất máu",
    decor=[
        ("🎴 ", "🔫 "), ("⬛ ", "⚪ "), ("🟥 ", "🔴 "),
        ("Lật cho mình, hay hướng về kẻ khác?", "Bóp cò về mình, hay chĩa nòng về kẻ khác?"),
        ("đang nhìn xấp bài...", "đang xoay xoay khẩu ổ quay..."),
        # thoại Nhà Cái
        ("Lật bài. Cầu nguyện.", "Bóp cò. Cầu nguyện."), ("xấp bài", "ổ quay"), ("Xấp bài", "Ổ quay"),
        ("Lá này... là của ta.", "Viên này... là của ta."), ("Lá này dành cho con.", "Viên này dành cho con."),
        ("Lá trống.", "Ổ trống."), ("Nhìn bài kìa.", "Nhìn họng súng kìa."), ("chuyển bài cho", "chuyển súng cho"),
    ],
    rules=[
        (r"hơ lá trên cùng vào ngọn nến\.\.\. nó cháy, lộ ra lá", "tháo viên ở ổ kế tiếp ra hơ trên ngọn nến... đó là"),
        (r"Đốt lá trên cùng: lật ngửa cho cả bàn xem rồi bỏ đi\.", "Tháo ổ kế tiếp ra hơ nến cho cả bàn xem rồi bỏ đi."),
        (r"cúi xuống nhìn trộm lá bài kế tiếp", "ghé mắt nhìn vào ổ kế tiếp"),
        (r"Nhìn trộm lá bài kế tiếp", "Nhìn trộm ổ kế tiếp"),
        (r"lật về", "bóp cò về"),
        (r"Lá kế tiếp", "Ổ kế tiếp"),
        (r"lá (bài )?kế tiếp", "ổ kế tiếp"),
        (r"lá trên cùng", "ổ kế tiếp"),
        (r"lá thứ", "ổ thứ"),
        (r"[Ll]á ĐỎ", "viên ĐẠN THẬT"),
        (r"[Ll]á ĐEN", "Ổ TRỐNG"),
        (r"ĐỎ", "ĐẠN THẬT"),
        (r"ĐEN", "Ổ TRỐNG"),
        (r"\*\*(\d+)\*\* đỏ / \*\*(\d+)\*\* đen", r"**\1** đạn thật / **\2** ổ trống"),
        (r"(\d+) đỏ / (\d+) đen", r"\1 đạn thật / \2 ổ trống"),
        (r"khi lật", "khi bóp cò"),
        (r"Bài toàn", "Ổ quay có"),
        (r"số lá đỏ/đen", "số đạn thật/ổ trống"),
        (r"đỏ/đen", "đạn thật/ổ trống"),
        (r"ra ĐỎ", "ra ĐẠN THẬT"),
        (r"xấp bài", "ổ quay"),
        (r"[Hh]ết bài", "Hết đạn"),
        (r"lật bài", "bóp cò"),
        (r"[Xx]áo lại", "Xoay lại"),
        (r"bị xáo trộn", "bị xoay lại"),
        (r"\blá\b", "ổ"),
        (r"đổi màu", "đổi đạn"),
    ],
)

def _themed_rules(unit: str, next_: str, red: str, black: str, verb: str, pile: str, reshuffle: str,
                  candle: str) -> list[tuple[str, str]]:
    """Bộ luật đổi lời kể dùng chung cho các kiểu bàn mới (dựa theo bàn súng)."""
    return [
        (r"hơ lá trên cùng vào ngọn nến\.\.\. nó cháy, lộ ra lá", candle + "... đó là"),
        (r"Đốt lá trên cùng: lật ngửa cho cả bàn xem rồi bỏ đi\.", f"Soi {next_} dưới ngọn nến cho cả bàn xem rồi bỏ đi."),
        (r"cúi xuống nhìn trộm lá bài kế tiếp", f"ghé mắt nhìn trộm {next_}"),
        (r"Nhìn trộm lá bài kế tiếp", f"Nhìn trộm {next_}"),
        (r"lật về", verb),
        (r"Lá kế tiếp", next_[:1].upper() + next_[1:]),
        (r"lá (bài )?kế tiếp", next_),
        (r"lá trên cùng", next_),
        (r"lá thứ", f"{unit} thứ"),
        (r"[Ll]á ĐỎ", red),
        (r"[Ll]á ĐEN", black),
        (r"ĐỎ", red),
        (r"ĐEN", black),
        (r"\*\*(\d+)\*\* đỏ / \*\*(\d+)\*\* đen", rf"**\1** {red.lower()} / **\2** {black.lower()}"),
        (r"(\d+) đỏ / (\d+) đen", rf"\1 {red.lower()} / \2 {black.lower()}"),
        (r"khi lật", "khi mở"),
        (r"Bài toàn", f"{pile[:1].upper() + pile[1:]} toàn"),
        (r"số lá đỏ/đen", f"số {red.lower()}/{black.lower()}"),
        (r"đỏ/đen", f"{red.lower()}/{black.lower()}"),
        (r"ra ĐỎ", f"ra {red}"),
        (r"xấp bài", pile),
        (r"[Hh]ết bài", f"Hết {unit}"),
        (r"lật bài", verb.replace(" về", "")),
        (r"[Xx]áo lại", reshuffle),
        (r"bị xáo trộn", "bị tráo lại"),
        (r"\blá\b", unit),
        (r"đổi màu", "đổi ruột"),
    ]


def _themed_decor(deck: str, red: str, black: str, pile: str, pile_up: str, verb_sentence: str,
                  looking: str, pray: str, mine: str, yours: str, empty: str, look: str, give: str) -> list[tuple[str, str]]:
    return [
        ("🎴 ", deck + " "), ("⬛ ", black + " "), ("🟥 ", red + " "),
        ("Lật cho mình, hay hướng về kẻ khác?", verb_sentence),
        ("đang nhìn xấp bài...", looking),
        ("Lật bài. Cầu nguyện.", pray), ("xấp bài", pile), ("Xấp bài", pile_up),
        ("Lá này... là của ta.", mine), ("Lá này dành cho con.", yours),
        ("Lá trống.", empty), ("Nhìn bài kìa.", look), ("chuyển bài cho", give),
    ]


LY = Skin(
    key="ly", name="🍷 Ly độc", unit="ly", red="LY ĐỘC", black="LY LÀNH", red_emoji="br_ly_doc",
    black_emoji="br_ly_lanh", deck_emoji="br_ly", btn_self="Tự uống", btn_other="Ép đối thủ uống",
    ask_target="Đưa ly cho ai uống?", busy="Ly đang được rót, chờ chút...",
    footer="Tự uống: LY LÀNH thì được đi tiếp • Ép đối thủ: LY ĐỘC thì họ mất máu",
    gif_prefix="ly_", board_title="KHAY LY ĐỘC", sfx=("red", "black", "shuffle"),
    lead_tpl="{back} **{actor}** nhấc ly kế tiếp trên khay... và đưa cho {toward}.",
    timeout_tpl="⌛ Hết giờ! Bàn tay run rẩy tự đưa ly lên môi **chính mình**...",
    round_tpl=("**VÒNG {n}** — Nhà Cái rót **{reds}** {R} LY ĐỘC và **{blacks}** {B} LY LÀNH rồi tráo khay.\n"
               "*Nhớ kỹ đi. Ly nào cũng một màu rượu.*"),
    round_hidden_tpl=("**VÒNG {n}** — Nhà Cái rót **{total}** ly trong màn sương... không ai thấy bao nhiêu LY ĐỘC.\n"
                      "*Chỉ còn trực giác. Hoặc Máy dò.*"),
    hit_tpl="**ỰC... LY ĐỘC!** {actor} đưa ly cho {who}", miss_tpl="**Chỉ là nước lã.** {actor} đưa ly cho {who}",
    reflect="ly độc ngược lại!",
    rules=_themed_rules("ly", "ly kế tiếp", "LY ĐỘC", "LY LÀNH", "đưa ly về", "khay ly", "Rót lại",
                        "nhỏ một giọt sáp nến vào ly kế tiếp... nó sủi lên"),
    decor=_themed_decor("🍷", "☠️", "💧", "khay ly", "Khay ly", "Tự uống, hay ép kẻ khác uống?",
                        "đang nhìn khay ly...", "Uống đi. Cầu nguyện.", "Ly này... là của ta.",
                        "Ly này dành cho con.", "Nước lã.", "Nhìn ly kìa.", "chuyển khay cho"),
)

BOM = Skin(
    key="bom", name="💣 Gỡ bom", unit="dây", red="DÂY NỔ", black="DÂY CÂM", red_emoji="br_day_no",
    black_emoji="br_day_cam", deck_emoji="br_bom", btn_self="Tự cắt dây", btn_other="Bắt đối thủ cắt",
    ask_target="Bắt ai cắt sợi dây này?", busy="Kìm đang kẹp dây, chờ chút...",
    footer="Tự cắt: DÂY CÂM thì được đi tiếp • Bắt đối thủ cắt: DÂY NỔ thì họ mất máu",
    gif_prefix="bom_", board_title="GỠ BOM", sfx=("bang", "click", "spin"),
    lead_tpl="{back} **{actor}** kẹp kìm vào sợi dây kế tiếp... và đẩy quả bom về {toward}.",
    timeout_tpl="⌛ Hết giờ! Bàn tay run rẩy tự bóp kìm về **chính mình**...",
    round_tpl=("**VÒNG {n}** — Nhà Cái nối **{reds}** {R} DÂY NỔ và **{blacks}** {B} DÂY CÂM rồi quấn rối hết lại.\n"
               "*Nhớ kỹ đi. Dây nào cũng một màu.*"),
    round_hidden_tpl=("**VÒNG {n}** — Nhà Cái nối **{total}** sợi dây trong bóng tối... không ai biết bao nhiêu DÂY NỔ.\n"
                      "*Chỉ còn trực giác. Hoặc Máy dò.*"),
    hit_tpl="**BÙM! DÂY NỔ!** {actor} đẩy bom về {who}", miss_tpl="**Tách... DÂY CÂM.** {actor} đẩy bom về {who}",
    reflect="quả bom ngược lại!",
    rules=_themed_rules("dây", "sợi dây kế tiếp", "DÂY NỔ", "DÂY CÂM", "đẩy bom về", "bó dây", "Quấn lại",
                        "hơ sợi dây kế tiếp trên ngọn nến... lớp vỏ chảy ra"),
    decor=_themed_decor("💣", "💥", "➖", "bó dây", "Bó dây", "Tự cắt, hay bắt kẻ khác cắt?",
                        "đang nhìn quả bom...", "Cắt đi. Cầu nguyện.", "Sợi này... là của ta.",
                        "Sợi này dành cho con.", "Dây câm.", "Nhìn đồng hồ kìa.", "chuyển bom cho"),
)

HOP = Skin(
    key="hop", name="📦 Rương quỷ", unit="rương", red="RƯƠNG QUỶ", black="RƯƠNG RỖNG", red_emoji="br_hop_quy",
    black_emoji="br_hop_rong", deck_emoji="br_hop", btn_self="Tự mở rương", btn_other="Đẩy rương cho đối thủ",
    ask_target="Đẩy rương cho ai mở?", busy="Nắp rương đang kẽo kẹt, chờ chút...",
    footer="Tự mở: RƯƠNG RỖNG thì được đi tiếp • Đẩy cho đối thủ: RƯƠNG QUỶ thì họ mất máu",
    gif_prefix="hop_", board_title="RƯƠNG QUỶ", sfx=("red", "black", "shuffle"),
    lead_tpl="{back} **{actor}** kéo rương kế tiếp ra... và đẩy nó về {toward}.",
    timeout_tpl="⌛ Hết giờ! Nắp rương tự bật mở trước mặt **chính mình**...",
    round_tpl=("**VÒNG {n}** — Nhà Cái nhốt quỷ vào **{reds}** {R} rương, để **{blacks}** {B} rương RỖNG rồi chất chồng lên.\n"
               "*Nhớ kỹ đi. Rương nào cũng y hệt nhau.*"),
    round_hidden_tpl=("**VÒNG {n}** — Nhà Cái chất **{total}** rương trong màn sương... không ai biết bao nhiêu RƯƠNG QUỶ.\n"
                      "*Chỉ còn trực giác. Hoặc Máy dò.*"),
    hit_tpl="**KÉÉÉT... RƯƠNG QUỶ!** {actor} đẩy rương về {who}", miss_tpl="**Rương rỗng.** {actor} đẩy rương về {who}",
    reflect="con quỷ ngược lại!",
    rules=_themed_rules("rương", "rương kế tiếp", "RƯƠNG QUỶ", "RƯƠNG RỖNG", "đẩy rương về", "chồng rương",
                        "Chất lại", "soi nến vào khe rương kế tiếp... bên trong"),
    decor=_themed_decor("📦", "👹", "📭", "chồng rương", "Chồng rương", "Tự mở, hay đẩy cho kẻ khác mở?",
                        "đang nhìn chồng rương...", "Mở đi. Cầu nguyện.", "Rương này... là của ta.",
                        "Rương này dành cho con.", "Rương rỗng.", "Nhìn cái khoá kìa.", "chuyển rương cho"),
)

BONG = Skin(
    key="bong", name="🎈 Chùm bóng bay", unit="bóng", red="BÓNG NỔ", black="BÓNG XÌ", red_emoji="br_bong_no",
    black_emoji="br_bong_xi", deck_emoji="br_bong", btn_self="Tự chọc bóng", btn_other="Bắt đối thủ chọc",
    ask_target="Bắt ai chọc quả bóng này?", busy="Cây kim đang tiến lại gần, chờ chút...",
    footer="Tự chọc: BÓNG XÌ thì được đi tiếp • Bắt đối thủ chọc: BÓNG NỔ thì họ mất máu",
    gif_prefix="bong_", board_title="CHÙM BÓNG", sfx=("bang", "black", "shuffle"),
    lead_tpl="{back} **{actor}** cầm cây kim, kề vào quả bóng kế tiếp... và giơ nó về phía {toward}.",
    timeout_tpl="⌛ Hết giờ! Cây kim tuột tay, đâm vào quả bóng trước mặt **chính mình**...",
    round_tpl=("**VÒNG {n}** — Nhà Cái thổi **{reds}** {R} BÓNG NỔ và **{blacks}** {B} BÓNG XÌ rồi buộc thành một chùm.\n"
               "*Nhớ kỹ đi. Quả nào cũng căng tròn như nhau.*"),
    round_hidden_tpl=("**VÒNG {n}** — Nhà Cái thổi **{total}** quả bóng trong màn sương... không ai biết bao nhiêu BÓNG NỔ.\n"
                      "*Chỉ còn trực giác. Hoặc Máy dò.*"),
    hit_tpl="**BỤP! BÓNG NỔ!** {actor} chọc bóng về {who}", miss_tpl="**Xì xì... BÓNG XÌ.** {actor} chọc bóng về {who}",
    reflect="quả bóng ngược lại!",
    rules=_themed_rules("bóng", "quả bóng kế tiếp", "BÓNG NỔ", "BÓNG XÌ", "chọc bóng về", "chùm bóng", "Thổi lại",
                        "hơ quả bóng kế tiếp gần ngọn nến... lớp cao su căng lên"),
    decor=_themed_decor("🎈", "💥", "🫧", "chùm bóng", "Chùm bóng", "Tự chọc, hay bắt kẻ khác chọc?",
                        "đang nhìn chùm bóng...", "Chọc đi. Cầu nguyện.", "Quả này... là của ta.",
                        "Quả này dành cho con.", "Bóng xì.", "Nhìn quả bóng kìa.", "chuyển chùm bóng cho"),
)

BANH = Skin(
    key="banh", name="🥠 Bánh may rủi", unit="bánh", red="BÁNH NGUYỀN", black="BÁNH MAY", red_emoji="br_banh_nguyen",
    black_emoji="br_banh_may", deck_emoji="br_banh", btn_self="Tự bẻ bánh", btn_other="Mời đối thủ bẻ",
    ask_target="Mời ai bẻ chiếc bánh này?", busy="Bánh đang được bẻ, chờ chút...",
    footer="Tự bẻ: BÁNH MAY thì được đi tiếp • Mời đối thủ: BÁNH NGUYỀN thì họ mất máu",
    gif_prefix="banh_", board_title="BÁNH MAY RỦI", sfx=("red", "black", "shuffle"),
    lead_tpl="{back} **{actor}** nhặt chiếc bánh kế tiếp trong đĩa... và đưa cho {toward} bẻ.",
    timeout_tpl="⌛ Hết giờ! Chiếc bánh tự nứt toác trong tay **chính mình**...",
    round_tpl=("**VÒNG {n}** — Nhà Cái nướng **{reds}** {R} BÁNH NGUYỀN và **{blacks}** {B} BÁNH MAY rồi trộn đều trong đĩa.\n"
               "*Nhớ kỹ đi. Bánh nào cũng vàng ươm như nhau.*"),
    round_hidden_tpl=("**VÒNG {n}** — Nhà Cái nướng **{total}** chiếc bánh trong màn sương... không ai biết bao nhiêu BÁNH NGUYỀN.\n"
                      "*Chỉ còn trực giác. Hoặc Máy dò.*"),
    hit_tpl="**Rắc... BÁNH NGUYỀN!** {actor} đưa bánh cho {who}", miss_tpl="**Rắc... BÁNH MAY.** {actor} đưa bánh cho {who}",
    reflect="lời nguyền ngược lại!",
    rules=_themed_rules("bánh", "chiếc bánh kế tiếp", "BÁNH NGUYỀN", "BÁNH MAY", "đưa bánh về", "đĩa bánh", "Nướng lại",
                        "soi chiếc bánh kế tiếp dưới ngọn nến... tờ giấy bên trong"),
    decor=_themed_decor("🥠", "📜", "🍀", "đĩa bánh", "Đĩa bánh", "Tự bẻ, hay mời kẻ khác bẻ?",
                        "đang nhìn đĩa bánh...", "Bẻ đi. Cầu nguyện.", "Chiếc này... là của ta.",
                        "Chiếc này dành cho con.", "Bánh may.", "Nhìn đĩa bánh kìa.", "chuyển đĩa bánh cho"),
)

SKINS = {"bai": BAI, "sung": SUNG, "ly": LY, "bom": BOM, "hop": HOP, "bong": BONG, "banh": BANH}
THEMED = ("ly", "bom", "hop", "bong", "banh")
CHAMBER_OPTIONS = (5, 6)
