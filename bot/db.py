"""SQLite storage.

One aiosqlite connection is shared by all coroutines, so every access goes
through one asyncio.Lock: a multi-statement transaction (reserve stock, mark an
order paid) can never interleave with statements of another coroutine.
Money-related state changes are conditional UPDATEs (`WHERE status = ...`),
so a duplicated payment notification can't be applied twice.
"""
from __future__ import annotations

import asyncio
import contextlib
import secrets
import time
from typing import Any, AsyncIterator

import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id     INTEGER PRIMARY KEY,
    username    TEXT,
    first_name  TEXT,
    promo       TEXT,                 -- promo code applied to the cart
    created_at  INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS categories (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    title   TEXT NOT NULL,
    emoji   TEXT NOT NULL DEFAULT '🛍',
    sort    INTEGER NOT NULL DEFAULT 0,
    active  INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS products (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    category_id     INTEGER NOT NULL REFERENCES categories(id),
    title           TEXT NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    photo           TEXT,                       -- Telegram file_id or URL
    price_stars     INTEGER NOT NULL CHECK (price_stars >= 1),
    price_rub       INTEGER NOT NULL CHECK (price_rub >= 1),
    kind            TEXT NOT NULL DEFAULT 'stock',  -- stock: unique items | static: same content for everyone
    static_content  TEXT,
    active          INTEGER NOT NULL DEFAULT 1,
    created_at      INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS stock (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id      INTEGER NOT NULL REFERENCES products(id),
    content         TEXT NOT NULL,
    status          TEXT NOT NULL DEFAULT 'free',  -- free | reserved | sold
    order_id        INTEGER,
    reserved_until  INTEGER
);
CREATE INDEX IF NOT EXISTS stock_free ON stock(product_id, status);
CREATE INDEX IF NOT EXISTS stock_order ON stock(order_id);
CREATE TABLE IF NOT EXISTS cart (
    user_id     INTEGER NOT NULL,
    product_id  INTEGER NOT NULL,
    qty         INTEGER NOT NULL CHECK (qty > 0),
    PRIMARY KEY (user_id, product_id)
);
CREATE TABLE IF NOT EXISTS promos (
    code        TEXT PRIMARY KEY COLLATE NOCASE,
    percent     INTEGER NOT NULL CHECK (percent BETWEEN 1 AND 90),
    max_uses    INTEGER NOT NULL DEFAULT 0,      -- 0 = unlimited
    used        INTEGER NOT NULL DEFAULT 0,
    active      INTEGER NOT NULL DEFAULT 1,
    created_at  INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending',
        -- pending | paid | delivered | expired | cancelled | refunded | paid_no_stock
    method       TEXT NOT NULL,                  -- stars | sbp
    token        TEXT NOT NULL,                  -- secret part of the invoice payload
    total_stars  INTEGER NOT NULL,
    total_rub    INTEGER NOT NULL,
    discount     INTEGER NOT NULL DEFAULT 0,
    promo        TEXT,
    external_id  TEXT,                           -- Platega transaction id
    pay_url      TEXT,
    charge_id    TEXT,                           -- telegram_payment_charge_id / Platega id / demo id
    created_at   INTEGER NOT NULL,
    expires_at   INTEGER NOT NULL,
    paid_at      INTEGER,
    delivered_at INTEGER
);
CREATE UNIQUE INDEX IF NOT EXISTS orders_charge ON orders(method, charge_id) WHERE charge_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS orders_external ON orders(external_id) WHERE external_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS orders_user ON orders(user_id, status);
CREATE TABLE IF NOT EXISTS order_items (
    order_id     INTEGER NOT NULL REFERENCES orders(id),
    product_id   INTEGER NOT NULL,
    title        TEXT NOT NULL,
    qty          INTEGER NOT NULL,
    price_stars  INTEGER NOT NULL,
    price_rub    INTEGER NOT NULL,
    kind         TEXT NOT NULL
);
"""

FINAL_PAID = ("paid", "delivered", "refunded", "paid_no_stock")


def now() -> int:
    return int(time.time())


class Database:
    def __init__(self, path: str) -> None:
        self.path = path
        self.conn: aiosqlite.Connection | None = None
        self.lock = asyncio.Lock()

    async def connect(self) -> None:
        self.conn = await aiosqlite.connect(self.path, isolation_level=None)
        self.conn.row_factory = aiosqlite.Row
        await self.conn.execute("PRAGMA journal_mode=WAL")
        await self.conn.execute("PRAGMA foreign_keys=ON")
        await self.conn.executescript(SCHEMA)

    async def close(self) -> None:
        if self.conn:
            await self.conn.close()
            self.conn = None

    # ---- low level -----------------------------------------------------------
    async def _exec(self, sql: str, args: tuple = ()) -> aiosqlite.Cursor:
        async with self.lock:
            return await self.conn.execute(sql, args)

    async def _all(self, sql: str, args: tuple = ()) -> list[aiosqlite.Row]:
        async with self.lock:
            cur = await self.conn.execute(sql, args)
            return list(await cur.fetchall())

    async def _one(self, sql: str, args: tuple = ()) -> aiosqlite.Row | None:
        async with self.lock:
            cur = await self.conn.execute(sql, args)
            return await cur.fetchone()

    @contextlib.asynccontextmanager
    async def tx(self) -> AsyncIterator[aiosqlite.Connection]:
        """Exclusive write transaction. Inside, use the yielded connection
        directly (not the helpers above: they would wait for the same lock)."""
        async with self.lock:
            await self.conn.execute("BEGIN IMMEDIATE")
            try:
                yield self.conn
            except BaseException:
                await self.conn.execute("ROLLBACK")
                raise
            else:
                await self.conn.execute("COMMIT")

    # ---- users ---------------------------------------------------------------
    async def upsert_user(self, user_id: int, username: str | None, first_name: str | None) -> None:
        await self._exec(
            "INSERT INTO users (user_id, username, first_name, created_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET username = excluded.username, first_name = excluded.first_name",
            (user_id, username, first_name, now()),
        )

    async def get_user(self, user_id: int):
        return await self._one("SELECT * FROM users WHERE user_id = ?", (user_id,))

    async def set_cart_promo(self, user_id: int, code: str | None) -> None:
        await self._exec("UPDATE users SET promo = ? WHERE user_id = ?", (code, user_id))

    # ---- catalog -------------------------------------------------------------
    async def categories(self, only_active: bool = True):
        where = "WHERE c.active = 1" if only_active else ""
        return await self._all(
            f"""SELECT c.*, (SELECT COUNT(*) FROM products p WHERE p.category_id = c.id AND p.active = 1) AS n
                FROM categories c {where} ORDER BY c.sort, c.id"""
        )

    async def get_category(self, cid: int):
        return await self._one("SELECT * FROM categories WHERE id = ?", (cid,))

    async def add_category(self, title: str, emoji: str) -> int:
        cur = await self._exec("INSERT INTO categories (title, emoji) VALUES (?, ?)", (title, emoji))
        return cur.lastrowid

    async def toggle_category(self, cid: int) -> None:
        await self._exec("UPDATE categories SET active = 1 - active WHERE id = ?", (cid,))

    _P = """SELECT p.*, c.title AS category, c.emoji AS cat_emoji,
                   (SELECT COUNT(*) FROM stock s WHERE s.product_id = p.id AND s.status = 'free') AS free,
                   (SELECT COUNT(*) FROM stock s WHERE s.product_id = p.id AND s.status = 'sold') AS sold
            FROM products p JOIN categories c ON c.id = p.category_id"""

    async def products(self, category_id: int | None = None, only_active: bool = True):
        cond, args = [], []
        if category_id is not None:
            cond.append("p.category_id = ?")
            args.append(category_id)
        if only_active:
            cond.append("p.active = 1")
        where = ("WHERE " + " AND ".join(cond)) if cond else ""
        return await self._all(f"{self._P} {where} ORDER BY p.id", tuple(args))

    async def get_product(self, pid: int):
        return await self._one(f"{self._P} WHERE p.id = ?", (pid,))

    async def add_product(self, category_id: int, title: str, description: str, price_stars: int,
                          price_rub: int, kind: str, static_content: str | None, photo: str | None) -> int:
        cur = await self._exec(
            "INSERT INTO products (category_id, title, description, price_stars, price_rub, kind, static_content,"
            " photo, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (category_id, title, description, price_stars, price_rub, kind, static_content, photo, now()),
        )
        return cur.lastrowid

    async def update_product(self, pid: int, **fields: Any) -> None:
        allowed = {"title", "description", "photo", "price_stars", "price_rub", "static_content", "active"}
        keys = [k for k in fields if k in allowed]
        if not keys:
            return
        sets = ", ".join(f"{k} = ?" for k in keys)
        await self._exec(f"UPDATE products SET {sets} WHERE id = ?", (*[fields[k] for k in keys], pid))

    async def add_stock(self, pid: int, items: list[str]) -> int:
        async with self.tx() as c:
            await c.executemany("INSERT INTO stock (product_id, content) VALUES (?, ?)", [(pid, i) for i in items])
        return len(items)

    # ---- cart ----------------------------------------------------------------
    async def cart(self, user_id: int):
        return await self._all(
            f"""SELECT ct.qty, p.id, p.title, p.price_stars, p.price_rub, p.kind, p.active,
                       (SELECT COUNT(*) FROM stock s WHERE s.product_id = p.id AND s.status = 'free') AS free
                FROM cart ct JOIN products p ON p.id = ct.product_id
                WHERE ct.user_id = ? ORDER BY p.id""",
            (user_id,),
        )

    async def cart_qty(self, user_id: int, pid: int) -> int:
        row = await self._one("SELECT qty FROM cart WHERE user_id = ? AND product_id = ?", (user_id, pid))
        return row["qty"] if row else 0

    async def cart_set(self, user_id: int, pid: int, qty: int) -> None:
        if qty <= 0:
            await self._exec("DELETE FROM cart WHERE user_id = ? AND product_id = ?", (user_id, pid))
        else:
            await self._exec(
                "INSERT INTO cart (user_id, product_id, qty) VALUES (?, ?, ?) "
                "ON CONFLICT(user_id, product_id) DO UPDATE SET qty = excluded.qty",
                (user_id, pid, qty),
            )

    async def cart_clear(self, user_id: int) -> None:
        await self._exec("DELETE FROM cart WHERE user_id = ?", (user_id,))

    async def cart_count(self, user_id: int) -> int:
        row = await self._one("SELECT COALESCE(SUM(qty), 0) AS n FROM cart WHERE user_id = ?", (user_id,))
        return row["n"]

    # ---- promos --------------------------------------------------------------
    async def get_promo(self, code: str):
        return await self._one("SELECT * FROM promos WHERE code = ?", (code,))

    async def valid_promo(self, code: str | None):
        if not code:
            return None
        return await self._one(
            "SELECT * FROM promos WHERE code = ? AND active = 1 AND (max_uses = 0 OR used < max_uses)", (code,)
        )

    async def add_promo(self, code: str, percent: int, max_uses: int) -> bool:
        try:
            await self._exec(
                "INSERT INTO promos (code, percent, max_uses, created_at) VALUES (?, ?, ?, ?)",
                (code, percent, max_uses, now()),
            )
            return True
        except aiosqlite.IntegrityError:
            return False

    async def promos(self):
        return await self._all("SELECT * FROM promos ORDER BY created_at DESC")

    async def toggle_promo(self, code: str) -> None:
        await self._exec("UPDATE promos SET active = 1 - active WHERE code = ?", (code,))

    # ---- orders --------------------------------------------------------------
    async def create_order(self, user_id: int, method: str, lines: list[dict], total_stars: int, total_rub: int,
                           discount: int, promo: str | None, ttl: int) -> tuple[int, str]:
        """Create an order and reserve its stock atomically.
        Returns (order_id, token); raises OutOfStock(title) and rolls back."""
        token = secrets.token_hex(8)
        ts = now()
        async with self.tx() as c:
            # One open order per user: a new checkout releases the previous one.
            await self._release_pending(c, user_id)
            cur = await c.execute(
                "INSERT INTO orders (user_id, method, token, total_stars, total_rub, discount, promo, created_at,"
                " expires_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (user_id, method, token, total_stars, total_rub, discount, promo, ts, ts + ttl),
            )
            oid = cur.lastrowid
            for ln in lines:
                await c.execute(
                    "INSERT INTO order_items VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (oid, ln["id"], ln["title"], ln["qty"], ln["price_stars"], ln["price_rub"], ln["kind"]),
                )
                if ln["kind"] == "stock" and not await self._reserve(c, oid, ln["id"], ln["qty"], ts + ttl):
                    raise _OutOfStock(ln["title"])
        return oid, token

    async def _reserve(self, c: aiosqlite.Connection, oid: int, pid: int, qty: int, until: int) -> bool:
        cur = await c.execute(
            "UPDATE stock SET status = 'reserved', order_id = ?, reserved_until = ? WHERE id IN ("
            " SELECT id FROM stock WHERE product_id = ? AND status = 'free' ORDER BY id LIMIT ?)",
            (oid, until, pid, qty),
        )
        return cur.rowcount == qty

    async def _release_pending(self, c: aiosqlite.Connection, user_id: int) -> None:
        cur = await c.execute("SELECT id FROM orders WHERE user_id = ? AND status = 'pending'", (user_id,))
        for row in await cur.fetchall():
            await c.execute("UPDATE orders SET status = 'cancelled' WHERE id = ? AND status = 'pending'", (row["id"],))
            await c.execute(
                "UPDATE stock SET status = 'free', order_id = NULL, reserved_until = NULL "
                "WHERE order_id = ? AND status = 'reserved'",
                (row["id"],),
            )

    async def get_order(self, oid: int):
        return await self._one("SELECT * FROM orders WHERE id = ?", (oid,))

    async def order_by_external(self, external_id: str):
        return await self._one("SELECT * FROM orders WHERE external_id = ?", (external_id,))

    async def order_items(self, oid: int):
        return await self._all("SELECT * FROM order_items WHERE order_id = ?", (oid,))

    async def set_payment_link(self, oid: int, external_id: str, url: str) -> None:
        await self._exec("UPDATE orders SET external_id = ?, pay_url = ? WHERE id = ?", (external_id, url, oid))

    async def cancel_order(self, oid: int, status: str = "cancelled") -> bool:
        async with self.tx() as c:
            cur = await c.execute("UPDATE orders SET status = ? WHERE id = ? AND status = 'pending'", (status, oid))
            if cur.rowcount:
                await c.execute(
                    "UPDATE stock SET status = 'free', order_id = NULL, reserved_until = NULL "
                    "WHERE order_id = ? AND status = 'reserved'",
                    (oid,),
                )
            return bool(cur.rowcount)

    async def ensure_reserved(self, oid: int, ttl: int) -> str | None:
        """Before charging (Stars pre-checkout): make sure the order still
        holds its stock, re-reserving it if the order had expired.
        Raises OutOfStock(title); returns an error string if the order can't be paid."""
        ts = now()
        async with self.tx() as c:
            order = await (await c.execute("SELECT * FROM orders WHERE id = ?", (oid,))).fetchone()
            if order is None or order["status"] not in ("pending", "expired"):
                return "?"
            items = await (await c.execute("SELECT * FROM order_items WHERE order_id = ?", (oid,))).fetchall()
            for it in items:
                if it["kind"] != "stock":
                    continue
                held = (await (await c.execute(
                    "SELECT COUNT(*) FROM stock WHERE order_id = ? AND product_id = ? AND status = 'reserved'",
                    (oid, it["product_id"]),
                )).fetchone())[0]
                if held < it["qty"] and not await self._reserve(c, oid, it["product_id"], it["qty"] - held, ts + ttl):
                    raise _OutOfStock(it["title"])
            await c.execute("UPDATE stock SET reserved_until = ? WHERE order_id = ? AND status = 'reserved'",
                            (ts + ttl, oid))
            await c.execute("UPDATE orders SET status = 'pending', expires_at = ? WHERE id = ?", (ts + ttl, oid))
        return None

    async def mark_paid(self, oid: int, method: str, charge_id: str) -> str:
        """Apply a confirmed payment exactly once.
        Returns 'ok' | 'duplicate' | 'no_stock' | 'missing'."""
        ts = now()
        async with self.tx() as c:
            order = await (await c.execute("SELECT * FROM orders WHERE id = ?", (oid,))).fetchone()
            if order is None:
                return "missing"
            if order["status"] in FINAL_PAID:
                return "duplicate"
            # Late payment for an expired/cancelled order: try to take the stock again.
            items = await (await c.execute("SELECT * FROM order_items WHERE order_id = ?", (oid,))).fetchall()
            short = False
            for it in items:
                if it["kind"] != "stock":
                    continue
                held = (await (await c.execute(
                    "SELECT COUNT(*) FROM stock WHERE order_id = ? AND product_id = ? AND status = 'reserved'",
                    (oid, it["product_id"]),
                )).fetchone())[0]
                if held < it["qty"] and not await self._reserve(c, oid, it["product_id"], it["qty"] - held, ts):
                    short = True
            status = "paid_no_stock" if short else "paid"
            if short:  # keep nothing half-reserved: the admin resolves it manually
                await c.execute(
                    "UPDATE stock SET status = 'free', order_id = NULL, reserved_until = NULL "
                    "WHERE order_id = ? AND status = 'reserved'", (oid,))
            else:
                await c.execute("UPDATE stock SET status = 'sold', reserved_until = NULL "
                                "WHERE order_id = ? AND status = 'reserved'", (oid,))
            await c.execute(
                "UPDATE orders SET status = ?, method = ?, charge_id = ?, paid_at = ? WHERE id = ?",
                (status, method, charge_id, ts, oid),
            )
            if order["promo"]:
                await c.execute("UPDATE promos SET used = used + 1 WHERE code = ?", (order["promo"],))
            await c.execute("DELETE FROM cart WHERE user_id = ?", (order["user_id"],))
            await c.execute("UPDATE users SET promo = NULL WHERE user_id = ?", (order["user_id"],))  # one order
        return "no_stock" if short else "ok"

    async def mark_delivered(self, oid: int) -> None:
        await self._exec("UPDATE orders SET status = 'delivered', delivered_at = ? WHERE id = ? AND status = 'paid'",
                         (now(), oid))

    async def mark_refunded(self, oid: int) -> bool:
        cur = await self._exec(
            "UPDATE orders SET status = 'refunded' WHERE id = ? AND status IN ('paid', 'delivered', 'paid_no_stock')",
            (oid,))
        return bool(cur.rowcount)

    async def delivered_content(self, oid: int):
        """[(title, [contents])] for a paid order."""
        out = []
        for it in await self.order_items(oid):
            if it["kind"] == "stock":
                rows = await self._all(
                    "SELECT content FROM stock WHERE order_id = ? AND product_id = ? AND status = 'sold' ORDER BY id",
                    (oid, it["product_id"]))
                out.append((it["title"], [r["content"] for r in rows]))
            else:
                p = await self._one("SELECT static_content FROM products WHERE id = ?", (it["product_id"],))
                out.append((it["title"], [p["static_content"] if p else "—"]))
        return out

    async def user_orders(self, user_id: int, limit: int = 10):
        return await self._all(
            "SELECT * FROM orders WHERE user_id = ? AND status IN ('paid', 'delivered', 'refunded', 'paid_no_stock')"
            " ORDER BY id DESC LIMIT ?", (user_id, limit))

    async def recent_orders(self, limit: int = 15):
        return await self._all(
            "SELECT o.*, u.username, u.first_name FROM orders o LEFT JOIN users u ON u.user_id = o.user_id "
            "WHERE o.status != 'cancelled' ORDER BY o.id DESC LIMIT ?", (limit,))

    async def expire_orders(self) -> list[int]:
        """Release stock of unpaid orders past their deadline."""
        ts = now()
        rows = await self._all("SELECT id FROM orders WHERE status = 'pending' AND expires_at < ?", (ts,))
        done = []
        for r in rows:
            if await self.cancel_order(r["id"], status="expired"):
                done.append(r["id"])
        return done

    async def sbp_to_check(self, horizon: int = 6 * 3600):
        """SBP orders whose final status we don't know yet (incl. recently expired:
        the bank may still confirm them)."""
        return await self._all(
            "SELECT * FROM orders WHERE method = 'sbp' AND external_id IS NOT NULL "
            "AND status IN ('pending', 'expired') AND created_at > ?", (now() - horizon,))

    async def stats(self) -> dict[str, Any]:
        paid = "status IN ('paid', 'delivered')"
        day = now() - 86400
        q = lambda extra="", args=(): self._one(  # noqa: E731
            f"SELECT COUNT(*) AS n, COALESCE(SUM(CASE WHEN method='stars' THEN total_stars END),0) AS stars,"
            f" COALESCE(SUM(CASE WHEN method='sbp' THEN total_rub END),0) AS rub FROM orders WHERE {paid} {extra}",
            args)
        total, today = await q(), await q("AND paid_at > ?", (day,))
        users = await self._one("SELECT COUNT(*) AS n FROM users")
        top = await self._all(
            "SELECT oi.title, SUM(oi.qty) AS n FROM order_items oi JOIN orders o ON o.id = oi.order_id "
            "WHERE o.status IN ('paid', 'delivered') GROUP BY oi.product_id ORDER BY n DESC LIMIT 5")
        problems = await self._one("SELECT COUNT(*) AS n FROM orders WHERE status = 'paid_no_stock'")
        return {"total": total, "today": today, "users": users["n"], "top": top, "problems": problems["n"]}


class _OutOfStock(Exception):
    def __init__(self, title: str) -> None:
        super().__init__(title)
        self.title = title


OutOfStock = _OutOfStock
