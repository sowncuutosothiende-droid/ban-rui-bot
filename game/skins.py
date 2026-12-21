"""Hai kiểu bàn dùng chung một bộ luật:
- "bai": xấp bài úp, lá ĐỎ (lời nguyền) / lá ĐEN (trống).
- "sung": khẩu ổ quay 5 hoặc 6 ngăn nạp ĐẠN THẬT (đạn nguyền) / Ổ TRỐNG.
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
        if self.key == "sung":
            if timeout:
                return f"⌛ Hết giờ! Bàn tay run rẩy tự chĩa nòng về **chính mình**..."
            return f"{back} **{actor}** nâng khẩu ổ quay, chĩa nòng về {toward}... ngón tay đặt lên cò."
        if timeout:
            return "⌛ Hết giờ! Bàn tay run rẩy tự lật về **chính mình**..."
        return f"{back} **{actor}** rút lá trên cùng... và hướng nó về {toward}."

    def round_text(self, number: int, reds: int, blacks: int, hidden: bool, E) -> str:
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

SKINS = {"bai": BAI, "sung": SUNG}
CHAMBER_OPTIONS = (5, 6)
