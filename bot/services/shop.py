"""Shop logic: pricing, checkout, payments (Stars / SBP / demo), delivery.

Payment safety rules:
* stock is reserved when an order is created and re-checked right before
  Telegram charges Stars (pre_checkout_query), so a buyer is never charged for
  goods that ran out;
* the invoice payload is `o:<order id>:<random token>`; payload, currency and
  amount are verified both at pre-checkout and at successful_payment;
* a payment is applied by `db.mark_paid` exactly once (conditional update +
  unique charge id), so repeated notifications never deliver twice;
* SBP status always comes from GET /transaction/{id}, never from the callback
  body alone.
"""
from __future__ import annotations

import asyncio
import logging
import math
import secrets
from dataclasses import dataclass, field
from typing import Any

from aiogram import Bot
from aiogram.types import LabeledPrice, Message, PreCheckoutQuery

from bot import keyboards as kb
from bot import texts
from bot.config import Config
from bot.db import Database, OutOfStock
from bot.services.platega import Platega, PlategaError
from bot.services.tg import tg_call

log = logging.getLogger(__name__)


@dataclass
class CartView:
    lines: list[dict] = field(default_factory=list)
    sub_stars: int = 0
    sub_rub: int = 0
    promo: Any = None
    discount: int = 0
    total_stars: int = 0
    total_rub: int = 0
    problems: list[str] = field(default_factory=list)

    @property
    def empty(self) -> bool:
        return not self.lines


def apply_discount(amount: int, percent: int) -> int:
    return max(1, math.ceil(amount * (100 - percent) / 100)) if percent else amount


def parse_payload(payload: str) -> tuple[int, str] | None:
    parts = (payload or "").split(":")
    if len(parts) != 3 or parts[0] != "o" or not parts[1].isdigit():
        return None
    return int(parts[1]), parts[2]


class ShopService:
    def __init__(self, bot: Bot, db: Database, cfg: Config, platega: Platega | None) -> None:
        self.bot, self.db, self.cfg, self.platega = bot, db, cfg, platega
        self._user_locks: dict[int, asyncio.Lock] = {}

    def user_lock(self, user_id: int) -> asyncio.Lock:
        """Serialises checkout per user (double taps on "Pay")."""
        return self._user_locks.setdefault(user_id, asyncio.Lock())

    # ---- cart ----------------------------------------------------------------
    async def cart_view(self, user_id: int) -> CartView:
        v = CartView()
        for r in await self.db.cart(user_id):
            line = dict(r)
            if not r["active"]:
                v.problems.append(texts.problem_inactive(r["title"]))
                continue
            if r["kind"] == "stock" and r["free"] < r["qty"]:
                v.problems.append(texts.problem_stock(r["title"], r["free"]))
            v.lines.append(line)
            v.sub_stars += r["price_stars"] * r["qty"]
            v.sub_rub += r["price_rub"] * r["qty"]
        user = await self.db.get_user(user_id)
        v.promo = await self.db.valid_promo(user["promo"] if user else None)
        v.discount = v.promo["percent"] if v.promo else 0
        v.total_stars = apply_discount(v.sub_stars, v.discount)
        v.total_rub = apply_discount(v.sub_rub, v.discount)
        return v

    async def add_to_cart(self, user_id: int, pid: int, delta: int) -> tuple[int, str | None]:
        """Change the quantity of a product in the cart, respecting stock and MAX_QTY.
        Returns (new qty, toast)."""
        p = await self.db.get_product(pid)
        if not p or not p["active"]:
            return 0, texts.TOAST_GONE
        cur = await self.db.cart_qty(user_id, pid)
        new = max(0, cur + delta)
        limit = self.cfg.max_qty if p["kind"] == "static" else min(self.cfg.max_qty, p["free"])
        if delta > 0 and new > limit:
            return cur, texts.TOAST_LIMIT if limit else texts.TOAST_SOLD_OUT
        await self.db.cart_set(user_id, pid, new)
        if delta > 0:
            return new, texts.toast_added(p["title"], new)
        return new, texts.TOAST_REMOVED if new == 0 else None

    # ---- checkout ------------------------------------------------------------
    async def checkout(self, user_id: int, username: str | None, method: str) -> tuple[str, Any, str | None]:
        """Create an order and start the payment.
        Returns (html, keyboard, error). On success for Stars the invoice is sent
        separately and html is the order summary."""
        async with self.user_lock(user_id):
            v = await self.cart_view(user_id)
            if v.empty:
                return "", None, texts.CART_EMPTY_TOAST
            if v.problems:
                return "", None, texts.FIX_CART_TOAST
            if method == "sbp" and not (self.platega or self.cfg.demo_payments):
                return "", None, texts.SBP_OFF
            try:
                oid, token = await self.db.create_order(
                    user_id, method, v.lines, v.total_stars, v.total_rub, v.discount,
                    v.promo["code"] if v.promo else None, self.cfg.order_ttl_min * 60)
            except OutOfStock as e:
                return "", None, texts.problem_stock(e.title, 0)
            order = await self.db.get_order(oid)
            items = await self.db.order_items(oid)

            if method == "stars":
                sent = await self.send_invoice(order, items)
                if not sent:
                    await self.db.cancel_order(oid)
                    return "", None, texts.PAY_ERROR
                return texts.order_stars(order, items, self.cfg.demo_payments), \
                    kb.order_stars(oid, self.cfg.demo_payments), None

            # SBP
            if self.platega:
                try:
                    pay = await self.platega.create_sbp(
                        amount_rub=order["total_rub"], description=texts.pay_description(self.cfg.shop_name, oid),
                        order_ref=f"o:{oid}:{token}", user_id=user_id, username=username,
                        return_url=self.cfg.platega_return_url or f"https://t.me/{(await self.bot.me()).username}")
                except PlategaError as e:
                    log.error("Platega create failed for order %s: %s", oid, e)
                    await self.db.cancel_order(oid)
                    return "", None, texts.PAY_ERROR
                await self.db.set_payment_link(oid, pay.id, pay.url)
                return texts.order_sbp(order, items, demo=False), kb.order_sbp(oid, pay.url, demo=False), None
            return texts.order_sbp(order, items, demo=True), kb.order_sbp(oid, None, demo=True), None

    async def send_invoice(self, order: Any, items: list) -> bool:
        title = texts.invoice_title(self.cfg.shop_name, order["id"])
        desc = texts.invoice_description(items, order["discount"])
        msg = await tg_call(lambda: self.bot.send_invoice(
            chat_id=order["user_id"], title=title, description=desc,
            payload=f"o:{order['id']}:{order['token']}", currency="XTR", provider_token="",
            prices=[LabeledPrice(label=f"Заказ #{order['id']}", amount=order["total_stars"])],
        ), f"invoice for order {order['id']}")
        return msg is not None

    # ---- Stars ---------------------------------------------------------------
    async def pre_checkout(self, q: PreCheckoutQuery) -> str | None:
        """Last check before Telegram charges the buyer. Returns None to accept,
        or an error text shown to the buyer."""
        parsed = parse_payload(q.invoice_payload)
        if not parsed:
            return texts.PRECHECK_BAD
        oid, token = parsed
        order = await self.db.get_order(oid)
        if (not order or order["user_id"] != q.from_user.id or not secrets.compare_digest(order["token"], token)
                or q.currency != "XTR" or q.total_amount != order["total_stars"]):
            log.warning("Pre-checkout rejected: order %s user %s amount %s", oid, q.from_user.id, q.total_amount)
            return texts.PRECHECK_BAD
        if order["status"] not in ("pending", "expired"):
            return texts.PRECHECK_CLOSED
        try:
            err = await self.db.ensure_reserved(oid, 15 * 60)
        except OutOfStock as e:
            return texts.precheck_out_of_stock(e.title)
        return texts.PRECHECK_CLOSED if err else None

    async def on_stars_paid(self, message: Message) -> None:
        sp = message.successful_payment
        parsed = parse_payload(sp.invoice_payload)
        order = await self.db.get_order(parsed[0]) if parsed else None
        if (not order or sp.currency != "XTR" or sp.total_amount != order["total_stars"]
                or order["user_id"] != message.from_user.id
                or not secrets.compare_digest(order["token"], parsed[1])):
            # Money arrived but doesn't match an order: never lose it silently.
            log.error("Unmatched Stars payment %s from %s", sp.telegram_payment_charge_id, message.from_user.id)
            await self.notify_admins(texts.admin_unmatched(message.from_user, sp))
            await message.answer(texts.PAID_UNMATCHED)
            return
        await self._apply_payment(order["id"], "stars", sp.telegram_payment_charge_id)

    # ---- SBP -----------------------------------------------------------------
    async def check_sbp(self, order: Any) -> None:
        """Ask Platega for the real status of an SBP order and act on it."""
        if not self.platega or not order["external_id"]:
            return
        try:
            st = await self.platega.status(order["external_id"])
        except PlategaError as e:
            log.warning("Platega status for order %s failed: %s", order["id"], e)
            return
        status = st["status"]
        if status == "CONFIRMED":
            amount_ok = st["amount"] is not None and abs(float(st["amount"]) - order["total_rub"]) < 0.01 \
                and (st["currency"] or "RUB") == "RUB"
            if not amount_ok:
                log.error("SBP amount mismatch on order %s: %s", order["id"], st)
                await self.notify_admins(texts.admin_amount_mismatch(order, st))
                return
            await self._apply_payment(order["id"], "sbp", order["external_id"])
        elif status in ("CANCELED", "CHARGEBACKED") and order["status"] == "pending":
            if await self.db.cancel_order(order["id"]):
                await tg_call(lambda: self.bot.send_message(order["user_id"], texts.sbp_cancelled(order["id"]),
                                                            reply_markup=kb.to_cart()), "sbp cancel notice")

    async def on_platega_callback(self, transaction_id: str) -> None:
        order = await self.db.order_by_external(transaction_id)
        if order:
            await self.check_sbp(order)
        else:
            log.warning("Platega callback for unknown transaction %s", transaction_id)

    # ---- demo ----------------------------------------------------------------
    async def demo_pay(self, oid: int, user_id: int) -> str | None:
        if not self.cfg.demo_payments:
            return texts.DEMO_OFF
        order = await self.db.get_order(oid)
        if not order or order["user_id"] != user_id:
            return texts.ORDER_NOT_FOUND
        if order["status"] not in ("pending", "expired"):
            return texts.PRECHECK_CLOSED
        await self._apply_payment(oid, order["method"], f"demo-{secrets.token_hex(6)}")
        return None

    # ---- after payment -------------------------------------------------------
    async def _apply_payment(self, oid: int, method: str, charge_id: str) -> None:
        res = await self.db.mark_paid(oid, method, charge_id)
        order = await self.db.get_order(oid)
        if res == "duplicate":
            log.info("Duplicate payment notification for order %s ignored", oid)
            return
        if res == "missing":
            return
        log.info("Order %s paid via %s (%s)", oid, method, res)
        items = await self.db.order_items(oid)
        await self.notify_admins(texts.admin_sale(order, items, res == "no_stock"))
        if res == "no_stock":
            await tg_call(lambda: self.bot.send_message(order["user_id"], texts.paid_no_stock(order)),
                          "no-stock notice")
            return
        await self.deliver(oid)

    async def deliver(self, oid: int) -> bool:
        order = await self.db.get_order(oid)
        content = await self.db.delivered_content(oid)
        sent = await tg_call(lambda: self.bot.send_message(
            order["user_id"], texts.delivery(order, content), reply_markup=kb.after_purchase(),
            disable_web_page_preview=True), f"delivery of order {oid}")
        if sent:
            await self.db.mark_delivered(oid)
        return sent is not None

    async def refund_stars(self, oid: int) -> str:
        order = await self.db.get_order(oid)
        if not order or order["method"] != "stars" or order["status"] not in ("paid", "delivered", "paid_no_stock"):
            return texts.REFUND_NA
        if order["charge_id"].startswith("demo-"):
            ok = True
        else:
            ok = await tg_call(lambda: self.bot.refund_star_payment(order["user_id"], order["charge_id"]),
                               f"refund order {oid}")
        if not ok:
            return texts.REFUND_FAIL
        await self.db.mark_refunded(oid)
        await tg_call(lambda: self.bot.send_message(order["user_id"], texts.refunded(order)), "refund notice")
        return texts.REFUND_OK

    async def notify_admins(self, html: str) -> None:
        for aid in self.cfg.admin_ids:
            await tg_call(lambda aid=aid: self.bot.send_message(aid, html, disable_web_page_preview=True),
                          f"admin notice {aid}")

    # ---- background ----------------------------------------------------------
    async def run_jobs(self) -> None:
        tick = 0
        while True:
            try:
                for oid in await self.db.expire_orders():
                    log.info("Order %s expired, stock released", oid)
            except Exception:
                log.exception("Order expiry failed")
            if self.platega and tick % max(1, self.cfg.platega_poll_sec // 5) == 0:
                try:
                    for order in await self.db.sbp_to_check():
                        await self.check_sbp(order)
                except Exception:
                    log.exception("SBP polling failed")
            tick += 1
            await asyncio.sleep(5)
