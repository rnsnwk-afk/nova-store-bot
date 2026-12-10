from __future__ import annotations

import re

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from bot import keyboards as kb
from bot import texts
from bot.db import Database
from bot.handlers.common import IsAdmin, show
from bot.services.shop import ShopService

router = Router(name="admin")
router.message.filter(F.chat.type == "private", IsAdmin())
router.callback_query.filter(IsAdmin())

MAX_STOCK_FILE = 256 * 1024
PROMO_RE = re.compile(r"^([A-Za-z0-9_-]{3,20})\s+(\d{1,2})(?:\s+(\d{1,6}))?$")


class NewProduct(StatesGroup):
    title = State()
    desc = State()
    price = State()
    kind = State()
    static = State()
    photo = State()


class Edit(StatesGroup):
    stock = State()
    price = State()
    photo = State()
    category = State()
    promo = State()


def parse_price(text: str) -> tuple[int, int] | None:
    m = re.fullmatch(r"\s*(\d{1,6})\s+(\d{1,7})\s*", text or "")
    if not m or int(m[1]) < 1 or int(m[2]) < 1:
        return None
    return int(m[1]), int(m[2])


# ---- entry -------------------------------------------------------------------
@router.message(Command("admin"))
async def admin_cmd(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(texts.ADMIN, reply_markup=kb.admin())


@router.callback_query(F.data == "adm")
async def admin_cb(call: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await call.answer()
    await show(call, texts.ADMIN, kb.admin())


@router.callback_query(F.data == "a:stats")
async def stats(call: CallbackQuery, db: Database) -> None:
    await call.answer()
    await show(call, texts.admin_stats(await db.stats()), kb.back_admin())


# ---- products ------------------------------------------------------------------
async def products_screen(target, db: Database) -> None:
    rows = await db.products(only_active=False)
    await show(target, texts.admin_products(rows), kb.admin_products(rows))


async def product_screen(target, db: Database, pid: int) -> None:
    p = await db.get_product(pid)
    await show(target, texts.admin_product(p), kb.admin_product(p))


@router.callback_query(F.data == "a:prods")
async def products(call: CallbackQuery, db: Database, state: FSMContext) -> None:
    await state.clear()
    await call.answer()
    await products_screen(call, db)


@router.callback_query(F.data.regexp(r"^a:p:(\d+)$"))
async def product(call: CallbackQuery, db: Database) -> None:
    await call.answer()
    await product_screen(call, db, int(call.data.split(":")[2]))


@router.callback_query(F.data.regexp(r"^a:ptoggle:(\d+)$"))
async def product_toggle(call: CallbackQuery, db: Database) -> None:
    pid = int(call.data.split(":")[2])
    p = await db.get_product(pid)
    await db.update_product(pid, active=0 if p["active"] else 1)
    await call.answer("Готово")
    await product_screen(call, db, pid)


@router.callback_query(F.data.regexp(r"^a:(stock|price|photo):(\d+)$"))
async def product_edit(call: CallbackQuery, state: FSMContext) -> None:
    _, what, pid = call.data.split(":")
    await call.answer()
    await state.set_state({"stock": Edit.stock, "price": Edit.price, "photo": Edit.photo}[what])
    await state.update_data(pid=int(pid))
    prompt = {"stock": texts.ASK_STOCK, "price": texts.ASK_PRICE_EDIT, "photo": texts.ASK_PHOTO_EDIT}[what]
    await show(call, prompt, kb.cancel_input())


@router.message(Edit.stock, F.text | F.document)
async def stock_input(message: Message, state: FSMContext, db: Database) -> None:
    pid = (await state.get_data())["pid"]
    if message.document:
        if (message.document.file_size or 0) > MAX_STOCK_FILE:
            await message.answer("Файл слишком большой (макс. 256 КБ)")
            return
        f = await message.bot.download(message.document)
        raw = f.read().decode("utf-8", errors="replace")
    else:
        raw = message.text
    items = [ln.strip() for ln in raw.splitlines() if ln.strip()][:5000]
    if not items:
        await message.answer("Пусто. Отправь хотя бы одну строку или /cancel")
        return
    await state.clear()
    n = await db.add_stock(pid, items)
    p = await db.get_product(pid)
    await message.answer(texts.stock_added(n, p["title"]))
    await product_screen(message, db, pid)


@router.message(Edit.price, F.text)
async def price_input(message: Message, state: FSMContext, db: Database) -> None:
    price = parse_price(message.text)
    if not price:
        await message.answer(texts.BAD_PRICE)
        return
    pid = (await state.get_data())["pid"]
    await state.clear()
    await db.update_product(pid, price_stars=price[0], price_rub=price[1])
    await product_screen(message, db, pid)


@router.message(Edit.photo, F.photo)
async def photo_input(message: Message, state: FSMContext, db: Database) -> None:
    pid = (await state.get_data())["pid"]
    await state.clear()
    await db.update_product(pid, photo=message.photo[-1].file_id)
    await product_screen(message, db, pid)


# ---- new product wizard ----------------------------------------------------------
@router.callback_query(F.data == "a:pnew")
async def new_product(call: CallbackQuery, db: Database) -> None:
    cats = await db.categories(only_active=False)
    if not cats:
        await call.answer("Сначала создай категорию", show_alert=True)
        return
    await call.answer()
    await show(call, texts.ASK_P_CATEGORY, kb.pick_category(cats))


@router.callback_query(F.data.regexp(r"^a:pc:(\d+)$"))
async def np_category(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    await state.set_state(NewProduct.title)
    await state.update_data(category_id=int(call.data.split(":")[2]))
    await show(call, texts.ASK_P_TITLE, kb.cancel_input())


@router.message(NewProduct.title, F.text)
async def np_title(message: Message, state: FSMContext) -> None:
    title = message.text.strip()
    if not 2 <= len(title) <= 60:
        await message.answer("Название: от 2 до 60 символов")
        return
    await state.update_data(title=title)
    await state.set_state(NewProduct.desc)
    await message.answer(texts.ASK_P_DESC, reply_markup=kb.skip())


async def _ask_price(target, state: FSMContext) -> None:
    await state.set_state(NewProduct.price)
    await show(target, texts.ASK_P_PRICE, kb.cancel_input())


@router.message(NewProduct.desc, F.text)
async def np_desc(message: Message, state: FSMContext) -> None:
    if len(message.text) > 500:
        await message.answer("Описание до 500 символов")
        return
    await state.update_data(desc=message.text.strip())
    await _ask_price(message, state)


@router.callback_query(NewProduct.desc, F.data == "a:skip")
async def np_desc_skip(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    await state.update_data(desc="")
    await _ask_price(call, state)


@router.message(NewProduct.price, F.text)
async def np_price(message: Message, state: FSMContext) -> None:
    price = parse_price(message.text)
    if not price:
        await message.answer(texts.BAD_PRICE)
        return
    await state.update_data(price=price)
    await state.set_state(NewProduct.kind)
    await message.answer(texts.ASK_P_KIND, reply_markup=kb.kinds())


@router.callback_query(NewProduct.kind, F.data.in_({"a:kind:stock", "a:kind:static"}))
async def np_kind(call: CallbackQuery, state: FSMContext) -> None:
    kind = call.data.split(":")[2]
    await call.answer()
    await state.update_data(kind=kind)
    if kind == "static":
        await state.set_state(NewProduct.static)
        await show(call, texts.ASK_P_STATIC, kb.cancel_input())
    else:
        await state.set_state(NewProduct.photo)
        await show(call, texts.ASK_P_PHOTO, kb.skip())


@router.message(NewProduct.static, F.text)
async def np_static(message: Message, state: FSMContext) -> None:
    await state.update_data(static=message.text.strip()[:3000])
    await state.set_state(NewProduct.photo)
    await message.answer(texts.ASK_P_PHOTO, reply_markup=kb.skip())


async def _create(target, state: FSMContext, db: Database, photo: str | None) -> None:
    d = await state.get_data()
    await state.clear()
    pid = await db.add_product(d["category_id"], d["title"], d.get("desc", ""), d["price"][0], d["price"][1],
                               d["kind"], d.get("static"), photo)
    await target.bot.send_message(target.from_user.id, texts.product_created(d["title"]))
    await product_screen(target, db, pid)


@router.message(NewProduct.photo, F.photo)
async def np_photo(message: Message, state: FSMContext, db: Database) -> None:
    await _create(message, state, db, message.photo[-1].file_id)


@router.callback_query(NewProduct.photo, F.data == "a:skip")
async def np_photo_skip(call: CallbackQuery, state: FSMContext, db: Database) -> None:
    await call.answer()
    await _create(call, state, db, None)


# ---- categories -------------------------------------------------------------------
async def categories_screen(target, db: Database) -> None:
    cats = await db.categories(only_active=False)
    await show(target, texts.admin_categories(cats), kb.admin_categories(cats))


@router.callback_query(F.data == "a:cats")
async def categories(call: CallbackQuery, db: Database) -> None:
    await call.answer()
    await categories_screen(call, db)


@router.callback_query(F.data.regexp(r"^a:ctoggle:(\d+)$"))
async def category_toggle(call: CallbackQuery, db: Database) -> None:
    await db.toggle_category(int(call.data.split(":")[2]))
    await call.answer("Готово")
    await categories_screen(call, db)


@router.callback_query(F.data == "a:cnew")
async def category_new(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    await state.set_state(Edit.category)
    await show(call, texts.ASK_CATEGORY, kb.cancel_input())


@router.message(Edit.category, F.text)
async def category_input(message: Message, state: FSMContext, db: Database) -> None:
    parts = message.text.strip().split(maxsplit=1)
    if len(parts) != 2 or len(parts[0]) > 8 or not 2 <= len(parts[1]) <= 40:
        await message.answer(texts.BAD_CATEGORY)
        return
    await state.clear()
    await db.add_category(parts[1], parts[0])
    await categories_screen(message, db)


# ---- orders ------------------------------------------------------------------------
@router.callback_query(F.data == "a:orders")
async def orders(call: CallbackQuery, db: Database) -> None:
    await call.answer()
    rows = await db.recent_orders()
    await show(call, texts.admin_orders(rows), kb.admin_orders(rows))


async def order_screen(call: CallbackQuery, db: Database, oid: int) -> None:
    o = await db.get_order(oid)
    await show(call, texts.admin_order(o, await db.order_items(oid), await db.get_user(o["user_id"])),
               kb.admin_order(o))


@router.callback_query(F.data.regexp(r"^a:o:(\d+)$"))
async def order(call: CallbackQuery, db: Database) -> None:
    await call.answer()
    await order_screen(call, db, int(call.data.split(":")[2]))


@router.callback_query(F.data.regexp(r"^a:refund:(\d+)$"))
async def refund_ask(call: CallbackQuery) -> None:
    await call.answer()
    oid = int(call.data.split(":")[2])
    await call.message.edit_reply_markup(reply_markup=kb.confirm_refund(oid))


@router.callback_query(F.data.regexp(r"^a:refund_ok:(\d+)$"))
async def refund(call: CallbackQuery, db: Database, svc: ShopService) -> None:
    oid = int(call.data.split(":")[2])
    await call.answer(await svc.refund_stars(oid), show_alert=True)
    await order_screen(call, db, oid)


@router.callback_query(F.data.regexp(r"^a:redeliver:(\d+)$"))
async def redeliver(call: CallbackQuery, db: Database, svc: ShopService) -> None:
    oid = int(call.data.split(":")[2])
    ok = await svc.deliver(oid)
    await call.answer("Выдано" if ok else "Не удалось отправить (бот заблокирован?)", show_alert=not ok)
    await order_screen(call, db, oid)


# ---- promo codes ---------------------------------------------------------------------
async def promos_screen(target, db: Database) -> None:
    rows = await db.promos()
    await show(target, texts.admin_promos(rows), kb.admin_promos(rows))


@router.callback_query(F.data == "a:promos")
async def promos(call: CallbackQuery, db: Database) -> None:
    await call.answer()
    await promos_screen(call, db)


@router.callback_query(F.data.regexp(r"^a:promo:([A-Za-z0-9_-]+)$"))
async def promo_toggle(call: CallbackQuery, db: Database) -> None:
    await db.toggle_promo(call.data.split(":", 2)[2])
    await call.answer("Готово")
    await promos_screen(call, db)


@router.callback_query(F.data == "a:promonew")
async def promo_new(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    await state.set_state(Edit.promo)
    await show(call, texts.ASK_PROMO_NEW, kb.cancel_input())


@router.message(Edit.promo, F.text)
async def promo_input(message: Message, state: FSMContext, db: Database) -> None:
    m = PROMO_RE.match(message.text.strip())
    if not m or not 1 <= int(m[2]) <= 90:
        await message.answer(texts.BAD_PROMO)
        return
    code, percent, uses = m[1].upper(), int(m[2]), int(m[3] or 0)
    if not await db.add_promo(code, percent, uses):
        await message.answer(texts.PROMO_EXISTS)
        return
    await state.clear()
    await message.answer(texts.promo_created(code, percent, uses))
    await promos_screen(message, db)
