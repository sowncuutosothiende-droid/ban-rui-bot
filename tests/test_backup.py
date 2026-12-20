"""Sao lưu/khôi phục qua một kênh Discord giả lập."""
import asyncio
import gzip
import itertools
from datetime import datetime, timezone

import pytest

from bot.backup import BackupError, DiscordBackup
from storage.stats import StatsDB

ids = itertools.count(1000)


class FakeUser:
    def __init__(self, uid):
        self.id = uid


class FakeAttachment:
    def __init__(self, data, filename):
        self.data = data
        self.filename = filename
        self.size = len(data)

    async def read(self):
        return self.data


class FakeMessage:
    def __init__(self, ch, content, author, attachments):
        self.channel = ch
        self.id = next(ids)
        self.content = content
        self.author = author
        self.attachments = attachments
        self.created_at = datetime.now(timezone.utc)
        self.jump_url = f"https://discord.com/channels/1/2/{self.id}"

    async def delete(self):
        self.channel.messages.remove(self)


class FakeChannel:
    def __init__(self, bot_user):
        self.bot_user = bot_user
        self.messages = []

    async def send(self, content=None, *, file=None):
        atts = [FakeAttachment(file.fp.read(), file.filename)] if file else []
        m = FakeMessage(self, content or "", self.bot_user, atts)
        self.messages.append(m)
        return m

    async def history(self, limit=100):
        for m in list(reversed(self.messages))[:limit]:
            yield m


class FakeClient:
    def __init__(self):
        self.user = FakeUser(1)
        self.ch = FakeChannel(self.user)

    def get_channel(self, _):
        return self.ch


def fill(db, n):
    for i in range(n):
        db.record_game(i, f"P{i}", won=i % 2 == 0, vs_dealer=False, reds_dealt=i, reds_taken=1, items_used=2, surrendered=False)


def test_backup_and_restore_into_empty_db(tmp_path):
    async def run():
        client = FakeClient()
        src = StatsDB(tmp_path / "a.db")
        fill(src, 5)
        bk = DiscordBackup(client, src, 99)
        assert bk.dirty
        info = await bk.backup()
        assert not bk.dirty and info.rows == 5
        msg = client.ch.messages[-1]
        assert msg.attachments[0].filename.endswith(".db.gz")
        assert gzip.decompress(msg.attachments[0].data)[:16] == b"SQLite format 3\x00"

        # bot khởi động lại trên host mới: database trống -> tự khôi phục
        fresh = StatsDB(tmp_path / "b.db")
        bk2 = DiscordBackup(client, fresh, 99)
        assert await bk2.restore_latest_if_empty() == 5
        assert fresh.get(4)["reds_dealt"] == 4 and fresh.get(0)["wins"] == 1
        assert not bk2.dirty  # không đẩy ngược lên ngay
        # đã có dữ liệu thì không ghi đè
        assert await bk2.restore_latest_if_empty() is None
        # khởi động lại với dữ liệu y hệt bản trên Discord -> không đăng bản trùng
        before = len(client.ch.messages)
        bk3 = DiscordBackup(client, fresh, 99)
        await bk3._auto()
        assert len(client.ch.messages) == before and not bk3.dirty
    asyncio.run(run())


def test_tampered_backup_rejected_and_older_one_used(tmp_path):
    async def run():
        client = FakeClient()
        db = StatsDB(tmp_path / "a.db")
        fill(db, 3)
        bk = DiscordBackup(client, db, 99)
        await bk.backup()
        fill(db, 4)
        await bk.backup()
        client.ch.messages[-1].attachments[0].data = gzip.compress(b"rac")  # bản mới nhất bị sửa
        items = await bk.list_backups()
        with pytest.raises(BackupError, match="SHA-256"):
            await bk.restore(items[0])
        fresh = StatsDB(tmp_path / "b.db")
        assert await DiscordBackup(client, fresh, 99).restore_latest_if_empty() == 3
    asyncio.run(run())


def test_garbage_db_rejected_and_data_kept(tmp_path):
    db = StatsDB(tmp_path / "a.db")
    fill(db, 2)
    with pytest.raises(ValueError):
        db.restore_bytes(b"khong phai sqlite" * 100)
    assert db.row_count() == 2


def test_prune_keeps_latest_and_ignores_other_messages(tmp_path):
    async def run():
        client = FakeClient()
        db = StatsDB(tmp_path / "a.db")
        bk = DiscordBackup(client, db, 99, keep=3)
        await client.ch.send("tin nhắn thường của bot")
        other = FakeMessage(client.ch, "BANRUI_BACKUP v1 giả mạo sha256=" + "a" * 64, FakeUser(2), [FakeAttachment(b"x", "x")])
        client.ch.messages.append(other)
        for i in range(6):
            fill(db, i + 1)
            await bk.backup()
        backups = await bk.list_backups()
        assert len(backups) == 3
        assert all(b.message.author.id == 1 for b in backups)  # bỏ qua tin của người khác
        assert other in client.ch.messages and len(client.ch.messages) == 5
    asyncio.run(run())


def test_auto_backup_only_when_changed(tmp_path):
    async def run():
        client = FakeClient()
        db = StatsDB(tmp_path / "a.db")
        bk = DiscordBackup(client, db, 99)
        await bk._auto()
        assert len(client.ch.messages) == 1  # lần đầu: chưa có bản nào trên Discord -> sao lưu
        await bk._auto()
        assert len(client.ch.messages) == 1  # không đổi gì -> không sao lưu lại
        fill(db, 1)
        await bk._auto()
        await bk._auto()
        assert len(client.ch.messages) == 2
        fill(db, 1)
        await bk.shutdown()
        assert len(client.ch.messages) == 3
    asyncio.run(run())
