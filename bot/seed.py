"""Fill an empty shop with a demo catalog and generated cover images.

    python -m bot.seed            # only if the catalog is empty
    python -m bot.seed --force    # add demo data anyway
"""
from __future__ import annotations

import asyncio
import random
import string
import sys
from pathlib import Path

from bot.config import load_config
from bot.db import Database

ASSETS = Path(__file__).resolve().parent.parent / "assets"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def key(groups: int = 4, size: int = 4) -> str:
    return "-".join("".join(random.choices(string.ascii_uppercase + string.digits, k=size)) for _ in range(groups))


CATALOG = [
    ("🎮", "Игры", [
        dict(title="Ключ игры «Starfall»", emoji="★", colors=("#1e1b4b", "#7c3aed"),
             desc="Космический roguelike: ключ активации для ПК. Демо-товар, ключи сгенерированы.",
             stars=49, rub=199, kind="stock", stock=lambda: [f"SF-{key()}" for _ in range(12)]),
        dict(title="1000 кристаллов", emoji="◆", colors=("#083344", "#06b6d4"),
             desc="Код пополнения внутриигровой валюты. Активируется в профиле игры.",
             stars=25, rub=99, kind="stock", stock=lambda: [f"GEM-{key(3, 5)}" for _ in range(20)]),
    ]),
    ("🎨", "Дизайн", [
        dict(title="Пак из 120 иконок", emoji="✎", colors=("#4a044e", "#ec4899"),
             desc="SVG + PNG, светлая и тёмная темы, лицензия на коммерческое использование.",
             stars=30, rub=129, kind="static", content="https://example.com/downloads/icons-pack-120.zip"),
        dict(title="Шаблоны сторис (30 шт.)", emoji="✦", colors=("#431407", "#f97316"),
             desc="Редактируемые шаблоны для Figma и Canva: анонсы, акции, отзывы.",
             stars=40, rub=159, kind="static", content="https://example.com/downloads/stories-templates.fig"),
    ]),
    ("📚", "Обучение", [
        dict(title="Гайд: Telegram-боты на aiogram", emoji="❖", colors=("#052e16", "#22c55e"),
             desc="80 страниц: FSM, платежи Stars, вебхуки, деплой. PDF + исходники.",
             stars=75, rub=299, kind="static", content="https://example.com/downloads/aiogram-guide.pdf"),
        dict(title="Консультация 30 минут", emoji="☎", colors=("#172554", "#3b82f6"),
             desc="Созвон с разбором твоего проекта. После оплаты придёт код записи.",
             stars=150, rub=590, kind="stock", stock=lambda: [f"CALL-{key(2, 4)}" for _ in range(5)]),
    ]),
    ("🔑", "Подписки", [
        dict(title="VPN на 1 месяц", emoji="⚡", colors=("#0f172a", "#14b8a6"),
             desc="Ключ доступа на 30 дней, до 3 устройств. Демо-товар.",
             stars=99, rub=349, kind="stock", stock=lambda: [f"vless-demo-{key(1, 12).lower()}" for _ in range(8)]),
        dict(title="Премиум-доступ к каналу", emoji="♛", colors=("#422006", "#eab308"),
             desc="Приглашение в закрытый канал с разборами. Ссылка выдаётся сразу.",
             stars=60, rub=249, kind="static", content="https://t.me/+demo_invite_link"),
    ]),
]

PROMOS = [("NOVA10", 10, 0), ("WELCOME25", 25, 50)]


def cover(path: Path, title: str, emoji: str, colors: tuple[str, str], price: str) -> None:
    from PIL import Image, ImageDraw, ImageFont

    w, hgt = 1280, 720
    c1 = tuple(int(colors[0][i:i + 2], 16) for i in (1, 3, 5))
    c2 = tuple(int(colors[1][i:i + 2], 16) for i in (1, 3, 5))
    img = Image.new("RGB", (w, hgt))
    px = img.load()
    for y in range(hgt):
        for x in range(0, w):
            t = (x / w * 0.65 + y / hgt * 0.35)
            px[x, y] = tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))
    d = ImageDraw.Draw(img, "RGBA")
    # soft glow circles
    for cx, cy, r, a in ((1050, 150, 320, 40), (180, 650, 260, 30), (900, 600, 180, 25)):
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(255, 255, 255, a))
    # glass tile with a symbol (DejaVu glyphs: colour emoji fonts aren't portable)
    d.rounded_rectangle((870, 200, 1170, 500), radius=64, fill=(255, 255, 255, 46),
                        outline=(255, 255, 255, 110), width=3)
    glyph = ImageFont.truetype(FONT, 170)
    gw = d.textlength(emoji, font=glyph)
    d.text((1020 - gw / 2, 245), emoji, font=glyph, fill=(255, 255, 255, 240))
    big = ImageFont.truetype(FONT, 64)
    small = ImageFont.truetype(FONT_REG, 34)
    d.text((80, 80), "NOVA STORE", font=small, fill=(255, 255, 255, 180))
    # wrap title
    words, lines, line = title.split(), [], ""
    for wd in words:
        test = f"{line} {wd}".strip()
        if d.textlength(test, font=big) > 720:
            lines.append(line)
            line = wd
        else:
            line = test
    lines.append(line)
    y = 300 - 40 * (len(lines) - 1)
    for ln in lines:
        d.text((80, y), ln, font=big, fill="white")
        y += 80
    chip_w = d.textlength(price, font=small) + 60
    d.rounded_rectangle((80, y + 40, 80 + chip_w, y + 110), radius=35, fill=(255, 255, 255, 235))
    d.text((110, y + 55), price, font=small, fill=c1)
    img.save(path, quality=90)


async def seed(force: bool = False) -> None:
    cfg = load_config()
    db = Database(cfg.db_path)
    await db.connect()
    try:
        if await db.products(only_active=False) and not force:
            print("Catalog is not empty, use --force")
            return
        ASSETS.mkdir(exist_ok=True)
        n = 0
        for emoji, title, products in CATALOG:
            cid = await db.add_category(title, emoji)
            for p in products:
                n += 1
                img = ASSETS / f"cover_{n}.jpg"
                cover(img, p["title"], p["emoji"], p["colors"], f"{p['stars']} ★  ·  {p['rub']} ₽")
                pid = await db.add_product(cid, p["title"], p["desc"], p["stars"], p["rub"], p["kind"],
                                           p.get("content"), f"local:{img.relative_to(ASSETS.parent)}")
                if p["kind"] == "stock":
                    await db.add_stock(pid, p["stock"]())
        for code, pct, uses in PROMOS:
            await db.add_promo(code, pct, uses)
        print(f"Seeded {n} products, promo codes: {', '.join(c for c, *_ in PROMOS)}")
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(seed("--force" in sys.argv))
