from __future__ import annotations

import re

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message, PreCheckoutQuery

from bot import keyboards as kb
from bot import texts
from bot.config import Config
from bot.db import Database
from bot.handlers.common import show
from bot.services.shop import ShopService

router = Router(name="shop")
router.message.filter(F.chat.type == "private")


class PromoInput(StatesGroup):
    code = State()


async def menu_screen(target: Message | CallbackQuery, db: Database, cfg: Config) -> None:
    u = target.from_user
    n = await db.cart_count(u.id)
    await show(target, texts.welcome(u.first_name or "друг", cfg.shop_name, n),
               kb.main_menu(n, u.id in cfg.admin_ids))


async def product_screen(target: Message | CallbackQuery, pid: int, db: Database) -> bool:
    p = await db.get_product(pid)
    if not p or not p["active"]:
        return False
    in_cart = await db.cart_qty(target.from_user.id, pid)
    msg = await show(target, texts.product(p, in_cart), kb.product(p, in_cart), photo=p["photo"])
    if p["photo"] and p["photo"].startswith("local:") and msg and msg.photo:
        await db.update_product(pid, photo=msg.photo[-1].file_id)  # upload once, reuse file_id
    return True


async def cart_screen(target: Message | CallbackQuery, svc: ShopService) -> None:
    v = await svc.cart_view(target.from_user.id)
    await show(target, texts.cart(v), kb.cart(v))


# ---- commands ------------------------------------------------------------------
@router.message(CommandStart(deep_link=True, magic=F.args.regexp(r"^p_(\d+)$")))
async def start_product(message: Message, command: CommandObject, db: Database, cfg: Config,
                        state: FSMContext) -> None:
    await state.clear()
    if not await product_screen(message, int(command.args[2:]), db):
        await menu_screen(message, db, cfg)


@router.message(CommandStart())
async def start(message: Message, db: Database, cfg: Config, state: FSMContext) -> None:
    await state.clear()
    await menu_screen(message, db, cfg)


@router.message(Command("paysupport"))
async def paysupport(message: Message, cfg: Config) -> None:
    await message.answer(texts.paysupport(cfg.support_username), reply_markup=kb.back_menu())


@router.message(Command("terms"))
async def terms(message: Message, cfg: Config) -> None:
    await message.answer(texts.terms(cfg.shop_name), reply_markup=kb.back_menu())


@router.message(Command("cancel"))
async def cancel(message: Message, state: FSMContext, db: Database, cfg: Config) -> None:
    await state.clear()
    await message.answer(texts.CANCELLED_INPUT)
    await menu_screen(message, db, cfg)


@router.callback_query(F.data == "input_cancel")
async def cancel_cb(call: CallbackQuery, state: FSMContext, db: Database, cfg: Config) -> None:
    await state.clear()
    await call.answer()
    await menu_screen(call, db, cfg)


# ---- navigation --------------------------------------------------------------------
@router.callback_query(F.data == "menu")
async def menu(call: CallbackQuery, db: Database, cfg: Config, state: FSMContext) -> None:
    await state.clear()
    await call.answer()
    await menu_screen(call, db, cfg)


@router.callback_query(F.data == "help")
async def help_(call: CallbackQuery) -> None:
    await call.answer()
    await show(call, texts.HELP, kb.back_menu())


@router.callback_query(F.data == "support")
async def support(call: CallbackQuery, cfg: Config) -> None:
    await call.answer()
    await show(call, texts.paysupport(cfg.support_username), kb.back_menu())


@router.callback_query(F.data == "cat")
async def catalog(call: CallbackQuery, db: Database) -> None:
    await call.answer()
    cats = [c for c in await db.categories() if c["n"]]
    await show(call, texts.catalog(cats), kb.categories(cats))


@router.callback_query(F.data.regexp(r"^c:(\d+)$"))
async def category(call: CallbackQuery, db: Database) -> None:
    cat = await db.get_category(int(call.data[2:]))
    if not cat or not cat["active"]:
        await call.answer(texts.TOAST_GONE, show_alert=True)
        return
    await call.answer()
    products = await db.products(cat["id"])
    await show(call, texts.category(cat, products), kb.products(products))


@router.callback_query(F.data.regexp(r"^p:(\d+)$"))
async def product(call: CallbackQuery, db: Database) -> None:
    if not await product_screen(call, int(call.data[2:]), db):
        await call.answer(texts.TOAST_GONE, show_alert=True)
        return
    await call.answer()


@router.callback_query(F.data.regexp(r"^(q|cq):(\d+):(-?1)$"))
async def change_qty(call: CallbackQuery, db: Database, svc: ShopService) -> None:
    where, pid, delta = call.data.split(":")
    _, toast = await svc.add_to_cart(call.from_user.id, int(pid), int(delta))
    await call.answer(toast or "")
    if where == "q":
        await product_screen(call, int(pid), db)
    else:
        await cart_screen(call, svc)


@router.callback_query(F.data.regexp(r"^buy:(\d+)$"))
async def buy_now(call: CallbackQuery, db: Database, svc: ShopService) -> None:
    pid = int(call.data[4:])
    if not await db.cart_qty(call.from_user.id, pid):
        _, toast = await svc.add_to_cart(call.from_user.id, pid, 1)
        if not await db.cart_qty(call.from_user.id, pid):
            await call.answer(toast or texts.TOAST_SOLD_OUT, show_alert=True)
            return
    await checkout(call, svc)


# ---- cart -----------------------------------------------------------------------
@router.callback_query(F.data == "cart")
async def cart(call: CallbackQuery, svc: ShopService) -> None:
    await call.answer()
    await cart_screen(call, svc)


@router.callback_query(F.data == "cart_clear")
async def cart_clear(call: CallbackQuery, db: Database, svc: ShopService) -> None:
    await db.cart_clear(call.from_user.id)
    await call.answer("Корзина очищена")
    await cart_screen(call, svc)


@router.callback_query(F.data == "promo")
async def promo(call: CallbackQuery, state: FSMContext) -> None:
    await call.answer()
    await state.set_state(PromoInput.code)
    await show(call, texts.ASK_PROMO, kb.cancel_input())


@router.callback_query(F.data == "promo_off")
async def promo_off(call: CallbackQuery, db: Database, svc: ShopService) -> None:
    await db.set_cart_promo(call.from_user.id, None)
    await call.answer("Промокод убран")
    await cart_screen(call, svc)


@router.message(PromoInput.code, F.text)
async def promo_input(message: Message, state: FSMContext, db: Database, svc: ShopService) -> None:
    code = message.text.strip()
    p = await db.valid_promo(code) if re.fullmatch(r"[\w-]{2,24}", code) else None
    if not p:
        await message.answer(texts.PROMO_BAD, reply_markup=kb.cancel_input())
        return
    await state.clear()
    await db.set_cart_promo(message.from_user.id, p["code"])
    await message.answer(texts.promo_ok(p["code"], p["percent"]))
    await cart_screen(message, svc)


# ---- checkout & payment ------------------------------------------------------------
@router.callback_query(F.data == "checkout")
async def checkout(call: CallbackQuery, svc: ShopService) -> None:
    v = await svc.cart_view(call.from_user.id)
    if v.empty:
        await call.answer(texts.CART_EMPTY_TOAST, show_alert=True)
        return
    if v.problems:
        await call.answer(texts.FIX_CART_TOAST, show_alert=True)
        await cart_screen(call, svc)
        return
    await call.answer()
    await show(call, texts.choose_method(v), kb.methods(v, bool(svc.platega or svc.cfg.demo_payments)))


@router.callback_query(F.data.in_({"pay:stars", "pay:sbp"}))
async def pay(call: CallbackQuery, svc: ShopService) -> None:
    method = call.data.split(":")[1]
    html, markup, err = await svc.checkout(call.from_user.id, call.from_user.username, method)
    if err:
        await call.answer(err, show_alert=True)
        await cart_screen(call, svc)
        return
    await call.answer()
    if method == "stars":
        # the invoice was just sent below; put the order summary under it
        if call.message:
            await call.message.delete()
        await call.bot.send_message(call.from_user.id, html, reply_markup=markup)
    else:
        await show(call, html, markup)


@router.callback_query(F.data.regexp(r"^demo:(\d+)$"))
async def demo_pay(call: CallbackQuery, svc: ShopService) -> None:
    err = await svc.demo_pay(int(call.data[5:]), call.from_user.id)
    if err:
        await call.answer(err, show_alert=True)
        return
    await call.answer("🧪 Демо-оплата подтверждена")
    if call.message:
        await call.message.delete()


@router.callback_query(F.data.regexp(r"^ocheck:(\d+)$"))
async def check_sbp(call: CallbackQuery, db: Database, svc: ShopService) -> None:
    order = await db.get_order(int(call.data[7:]))
    if not order or order["user_id"] != call.from_user.id:
        await call.answer(texts.ORDER_NOT_FOUND, show_alert=True)
        return
    await svc.check_sbp(order)
    order = await db.get_order(order["id"])
    if order["status"] in ("paid", "delivered"):
        await call.answer("✅ Оплата найдена!")
        if call.message:
            await call.message.delete()
    else:
        await call.answer("Оплата пока не поступила. Если ты уже заплатил, подожди минуту.", show_alert=True)


@router.callback_query(F.data.regexp(r"^ocancel:(\d+)$"))
async def cancel_order(call: CallbackQuery, db: Database, svc: ShopService) -> None:
    order = await db.get_order(int(call.data[8:]))
    if not order or order["user_id"] != call.from_user.id:
        await call.answer(texts.ORDER_NOT_FOUND, show_alert=True)
        return
    ok = await db.cancel_order(order["id"])
    await call.answer("Заказ отменён, резерв снят" if ok else texts.PRECHECK_CLOSED)
    await cart_screen(call, svc)


@router.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery, svc: ShopService) -> None:
    err = await svc.pre_checkout(q)
    if err:
        await q.answer(ok=False, error_message=err)
    else:
        await q.answer(ok=True)


@router.message(F.successful_payment)
async def successful_payment(message: Message, svc: ShopService) -> None:
    await svc.on_stars_paid(message)


# ---- my orders ------------------------------------------------------------------
@router.callback_query(F.data == "orders")
async def orders(call: CallbackQuery, db: Database) -> None:
    await call.answer()
    rows = await db.user_orders(call.from_user.id)
    await show(call, texts.my_orders(rows), kb.my_orders(rows))


@router.callback_query(F.data.regexp(r"^o:(\d+)$"))
async def order(call: CallbackQuery, db: Database) -> None:
    o = await db.get_order(int(call.data[2:]))
    if not o or o["user_id"] != call.from_user.id or o["status"] not in ("paid", "delivered", "refunded"):
        await call.answer(texts.ORDER_NOT_FOUND, show_alert=True)
        return
    await call.answer()
    if o["status"] == "refunded":
        await show(call, texts.refunded(o), kb.back_orders())
        return
    await show(call, texts.delivery(o, await db.delivered_content(o["id"])), kb.back_orders())
