"""Offline tests of the money logic (no Telegram, no network).

    python -m unittest -v tests.test_shop
"""
from __future__ import annotations

import asyncio
import os
import tempfile
import unittest
import uuid
from dataclasses import replace
from types import SimpleNamespace

os.environ.setdefault("BOT_TOKEN", "1:test")

from bot.config import load_config  # noqa: E402
from bot.db import Database, OutOfStock  # noqa: E402
from bot.services.platega import Payment, Platega  # noqa: E402
from bot.services.shop import ShopService, apply_discount, parse_payload  # noqa: E402

BUYER, OTHER, ADMIN = 111, 222, 999


class FakeBot:
    def __init__(self) -> None:
        self.sent: list[tuple[int, str]] = []
        self.invoices: list[dict] = []
        self.refunds: list[tuple[int, str]] = []

    async def send_message(self, chat_id, text, **kw):
        self.sent.append((chat_id, text))
        return SimpleNamespace(message_id=len(self.sent))

    async def send_invoice(self, **kw):
        self.invoices.append(kw)
        return SimpleNamespace(message_id=1)

    async def refund_star_payment(self, user_id, charge_id):
        self.refunds.append((user_id, charge_id))
        return True

    async def me(self):
        return SimpleNamespace(username="test_bot")


class FakePlatega(Platega):
    def __init__(self) -> None:
        super().__init__("https://x", "merchant", "secret")
        self.reply = {"status": "PENDING", "amount": None, "currency": "RUB", "payload": ""}

    async def status(self, transaction_id):
        return self.reply

    async def create_sbp(self, **kw):
        self.created = kw
        return Payment(str(uuid.uuid4()), "https://pay.example/form", "PENDING")


class Base(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.tmp = tempfile.mkdtemp()
        self.db = Database(os.path.join(self.tmp, "t.db"))
        await self.db.connect()
        self.cfg = replace(load_config(), admin_ids=frozenset({ADMIN}), demo_payments=True, max_qty=10,
                           order_ttl_min=20)
        self.bot = FakeBot()
        self.platega = FakePlatega()
        self.svc = ShopService(self.bot, self.db, self.cfg, self.platega)
        for uid in (BUYER, OTHER):
            await self.db.upsert_user(uid, f"user{uid}", "Test")
        cid = await self.db.add_category("Игры", "🎮")
        self.key = await self.db.add_product(cid, "Ключ", "", 50, 200, "stock", None, None)
        self.guide = await self.db.add_product(cid, "Гайд", "", 30, 100, "static", "https://example.com/g", None)
        await self.db.add_stock(self.key, ["K1", "K2", "K3"])

    async def asyncTearDown(self) -> None:
        await self.db.close()

    async def free(self, pid=None) -> int:
        return (await self.db.get_product(pid or self.key))["free"]

    async def order(self, user=BUYER, qty=2, method="stars") -> int:
        await self.db.cart_set(user, self.key, qty)
        await self.db.cart_set(user, self.guide, 1)
        html, _, err = await self.svc.checkout(user, "u", method)
        self.assertIsNone(err, err)
        rows = await self.db._all("SELECT id FROM orders WHERE user_id = ? ORDER BY id DESC LIMIT 1", (user,))
        return rows[0]["id"]

    def precheck(self, oid_token: str, user=BUYER, amount=130, currency="XTR"):
        return SimpleNamespace(invoice_payload=oid_token, from_user=SimpleNamespace(id=user),
                               currency=currency, total_amount=amount)

    def paid_msg(self, payload: str, charge: str, user=BUYER, amount=130):
        sp = SimpleNamespace(invoice_payload=payload, currency="XTR", total_amount=amount,
                             telegram_payment_charge_id=charge)

        async def answer(text, **kw):
            self.bot.sent.append((user, text))
        return SimpleNamespace(successful_payment=sp, from_user=SimpleNamespace(id=user), answer=answer)


class PricingTest(unittest.TestCase):
    def test_discount_rounds_up_and_never_zero(self):
        self.assertEqual(apply_discount(100, 10), 90)
        self.assertEqual(apply_discount(99, 10), 90)  # 89.1 -> 90
        self.assertEqual(apply_discount(1, 90), 1)
        self.assertEqual(apply_discount(50, 0), 50)

    def test_payload(self):
        self.assertEqual(parse_payload("o:12:abc"), (12, "abc"))
        for bad in ("", "o:x:abc", "x:1:a", "o:1", "o:1:a:b"):
            self.assertIsNone(parse_payload(bad))


class ReservationTest(Base):
    async def test_checkout_reserves_and_sends_invoice(self):
        oid = await self.order(qty=2)
        self.assertEqual(await self.free(), 1)
        inv = self.bot.invoices[-1]
        self.assertEqual(inv["currency"], "XTR")
        self.assertEqual(inv["prices"][0].amount, 2 * 50 + 30)
        self.assertTrue(inv["payload"].startswith(f"o:{oid}:"))

    async def test_out_of_stock_rolls_back(self):
        await self.order(user=OTHER, qty=2)  # 1 left
        with self.assertRaises(OutOfStock):
            await self.db.create_order(BUYER, "stars", [dict(id=self.key, title="Ключ", qty=2, price_stars=50,
                                                             price_rub=200, kind="stock")], 100, 400, 0, None, 60)
        self.assertEqual(await self.free(), 1)
        n = await self.db._one("SELECT COUNT(*) AS n FROM orders WHERE user_id = ?", (BUYER,))
        self.assertEqual(n["n"], 0)  # the failed order left nothing behind

    async def test_new_checkout_releases_previous_pending(self):
        first = await self.order(qty=2)
        second = await self.order(qty=1)
        self.assertEqual((await self.db.get_order(first))["status"], "cancelled")
        self.assertEqual(await self.free(), 2)
        self.assertEqual((await self.db.get_order(second))["status"], "pending")

    async def test_cart_cannot_exceed_stock(self):
        for _ in range(3):
            await self.svc.add_to_cart(BUYER, self.key, 1)
        qty, toast = await self.svc.add_to_cart(BUYER, self.key, 1)
        self.assertEqual(qty, 3)
        self.assertIn("нельзя", toast)

    async def test_expired_order_releases_stock(self):
        oid = await self.order(qty=3)
        await self.db._exec("UPDATE orders SET expires_at = 0 WHERE id = ?", (oid,))
        self.assertEqual(await self.db.expire_orders(), [oid])
        self.assertEqual(await self.free(), 3)


class StarsPaymentTest(Base):
    async def test_precheck_validates_everything(self):
        oid = await self.order(qty=2)
        o = await self.db.get_order(oid)
        good = f"o:{oid}:{o['token']}"
        self.assertIsNone(await self.svc.pre_checkout(self.precheck(good)))
        self.assertIsNotNone(await self.svc.pre_checkout(self.precheck(f"o:{oid}:forged")))
        self.assertIsNotNone(await self.svc.pre_checkout(self.precheck(good, user=OTHER)))
        self.assertIsNotNone(await self.svc.pre_checkout(self.precheck(good, amount=1)))
        self.assertIsNotNone(await self.svc.pre_checkout(self.precheck(good, currency="USD")))

    async def test_precheck_rejects_if_stock_gone_after_expiry(self):
        oid = await self.order(qty=2)
        token = (await self.db.get_order(oid))["token"]
        await self.db._exec("UPDATE orders SET expires_at = 0 WHERE id = ?", (oid,))
        await self.db.expire_orders()
        await self.order(user=OTHER, qty=3)  # someone else took everything
        err = await self.svc.pre_checkout(self.precheck(f"o:{oid}:{token}"))
        self.assertIn("закончился", err)  # Telegram won't charge

    async def test_precheck_rereserves_expired_order(self):
        oid = await self.order(qty=2)
        token = (await self.db.get_order(oid))["token"]
        await self.db._exec("UPDATE orders SET expires_at = 0 WHERE id = ?", (oid,))
        await self.db.expire_orders()
        self.assertIsNone(await self.svc.pre_checkout(self.precheck(f"o:{oid}:{token}")))
        self.assertEqual(await self.free(), 1)

    async def test_payment_delivers_exactly_once(self):
        oid = await self.order(qty=2)
        token = (await self.db.get_order(oid))["token"]
        msg = self.paid_msg(f"o:{oid}:{token}", "charge-1")
        await self.svc.on_stars_paid(msg)
        await self.svc.on_stars_paid(msg)  # duplicated update
        o = await self.db.get_order(oid)
        self.assertEqual(o["status"], "delivered")
        deliveries = [t for uid, t in self.bot.sent if uid == BUYER and "Оплата получена" in t]
        self.assertEqual(len(deliveries), 1)
        self.assertIn("K1", deliveries[0])
        self.assertIn("K2", deliveries[0])
        self.assertIn("https://example.com/g", deliveries[0])
        self.assertEqual(await self.free(), 1)
        self.assertEqual(await self.db.cart_count(BUYER), 0)
        self.assertTrue(any(uid == ADMIN for uid, _ in self.bot.sent))

    async def test_mismatched_payment_alerts_admin(self):
        oid = await self.order(qty=1)
        await self.svc.on_stars_paid(self.paid_msg(f"o:{oid}:forged", "charge-x", amount=80))
        self.assertEqual((await self.db.get_order(oid))["status"], "pending")
        self.assertTrue(any(uid == ADMIN and "без заказа" in t for uid, t in self.bot.sent))

    async def test_refund(self):
        oid = await self.order(qty=1)
        token = (await self.db.get_order(oid))["token"]
        await self.svc.on_stars_paid(self.paid_msg(f"o:{oid}:{token}", "charge-r", amount=80))
        self.assertEqual(await self.svc.refund_stars(oid), "Возврат оформлен")
        self.assertEqual(self.bot.refunds, [(BUYER, "charge-r")])
        self.assertEqual((await self.db.get_order(oid))["status"], "refunded")
        self.assertNotEqual(await self.svc.refund_stars(oid), "Возврат оформлен")  # not twice


class PromoTest(Base):
    async def test_promo_applies_and_counts_on_payment(self):
        await self.db.add_promo("NOVA10", 10, 1)
        await self.db.set_cart_promo(BUYER, "nova10")  # case-insensitive
        await self.db.cart_set(BUYER, self.guide, 1)
        v = await self.svc.cart_view(BUYER)
        self.assertEqual((v.total_stars, v.total_rub), (27, 90))
        _, _, err = await self.svc.checkout(BUYER, "u", "stars")
        self.assertIsNone(err)
        oid = (await self.db._one("SELECT id FROM orders WHERE user_id = ?", (BUYER,)))["id"]
        self.assertIsNone(await self.svc.demo_pay(oid, BUYER))
        self.assertEqual((await self.db.get_promo("NOVA10"))["used"], 1)
        self.assertIsNone(await self.db.valid_promo("NOVA10"))  # limit reached
        self.assertIsNone((await self.db.get_user(BUYER))["promo"])  # not carried to the next cart


class SbpTest(Base):
    async def sbp_order(self) -> int:
        oid = await self.order(qty=1, method="sbp")
        o = await self.db.get_order(oid)
        self.assertTrue(o["external_id"])
        self.assertEqual(self.platega.created["amount_rub"], o["total_rub"])
        self.assertEqual(self.platega.created["order_ref"], f"o:{oid}:{o['token']}")
        return oid

    async def test_confirmed_with_wrong_amount_is_not_delivered(self):
        self.svc.platega = self.platega
        oid = await self.sbp_order()
        self.platega.reply = {"status": "CONFIRMED", "amount": 1.0, "currency": "RUB"}
        await self.svc.check_sbp(await self.db.get_order(oid))
        self.assertEqual((await self.db.get_order(oid))["status"], "pending")
        self.assertTrue(any("сумма не совпала" in t for _, t in self.bot.sent))

    async def test_confirmed_delivers_once(self):
        oid = await self.sbp_order()
        o = await self.db.get_order(oid)
        self.platega.reply = {"status": "CONFIRMED", "amount": float(o["total_rub"]), "currency": "RUB"}
        await self.svc.on_platega_callback(o["external_id"])
        await self.svc.on_platega_callback(o["external_id"])
        self.assertEqual((await self.db.get_order(oid))["status"], "delivered")
        self.assertEqual(sum("Оплата получена" in t for _, t in self.bot.sent), 1)

    async def test_late_confirmation_without_stock(self):
        oid = await self.sbp_order()
        await self.db._exec("UPDATE orders SET expires_at = 0 WHERE id = ?", (oid,))
        await self.db.expire_orders()
        await self.order(user=OTHER, qty=3)
        o = await self.db.get_order(oid)
        self.platega.reply = {"status": "CONFIRMED", "amount": float(o["total_rub"]), "currency": "RUB"}
        await self.svc.check_sbp(o)
        self.assertEqual((await self.db.get_order(oid))["status"], "paid_no_stock")
        self.assertTrue(any(uid == ADMIN and "без товара" in t for uid, t in self.bot.sent))

    async def test_canceled_releases(self):
        oid = await self.sbp_order()
        self.platega.reply = {"status": "CANCELED", "amount": None, "currency": "RUB"}
        await self.svc.check_sbp(await self.db.get_order(oid))
        self.assertEqual((await self.db.get_order(oid))["status"], "cancelled")
        self.assertEqual(await self.free(), 3)

    async def test_callback_auth(self):
        self.assertTrue(self.platega.check_callback_auth("merchant", "secret"))
        self.assertFalse(self.platega.check_callback_auth("merchant", "wrong"))
        self.assertFalse(self.platega.check_callback_auth(None, None))


class DemoTest(Base):
    async def test_demo_only_for_owner_and_when_enabled(self):
        oid = await self.order(qty=1)
        self.assertIsNotNone(await self.svc.demo_pay(oid, OTHER))
        self.svc.cfg = replace(self.cfg, demo_payments=False)
        self.assertIsNotNone(await self.svc.demo_pay(oid, BUYER))
        self.assertEqual((await self.db.get_order(oid))["status"], "pending")


class ConcurrencyTest(Base):
    async def test_parallel_checkouts_never_oversell(self):
        users = list(range(1000, 1010))
        for u in users:
            await self.db.upsert_user(u, None, "x")
            await self.db.cart_set(u, self.key, 1)
        results = await asyncio.gather(*(self.svc.checkout(u, None, "stars") for u in users))
        ok = sum(1 for _, _, err in results if err is None)
        self.assertEqual(ok, 3)
        self.assertEqual(await self.free(), 0)


if __name__ == "__main__":
    unittest.main()
