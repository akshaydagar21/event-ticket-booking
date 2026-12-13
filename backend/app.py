import hashlib
import hmac
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated

import jwt
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import AwareDatetime, BaseModel, Field, StrictInt


class Credentials(BaseModel):
    email: str = Field(pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(min_length=1, max_length=128)


MoneyQuery = Annotated[Decimal, Query(ge=0, max_digits=10, decimal_places=2)]


class Event(BaseModel):
    code: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1)
    venue: str = Field(min_length=1)
    category: str = Field(min_length=1)
    date: AwareDatetime
    price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    seats: StrictInt = Field(ge=0)


class Quantity(BaseModel):
    tickets: StrictInt = Field(ge=1)


class Seats(BaseModel):
    seats: StrictInt = Field(ge=1)


def now():
    return datetime.now(UTC).isoformat()


def stamp(d):
    return d.astimezone(UTC).isoformat()


def fail(status, message):
    raise HTTPException(status, message)


def password_hash(password, salt):
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt), 200000
    ).hex()


def create_app(path, secret, admin_email=None, admin_password=None):
    app = FastAPI(title="Event Ticket Booking")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @contextmanager
    def db(write=False):
        con = sqlite3.connect(path, timeout=15)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        try:
            if write:
                con.execute("BEGIN IMMEDIATE")
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    with db() as c:
        c.executescript("""CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,email TEXT UNIQUE NOT NULL,salt TEXT NOT NULL,hash TEXT NOT NULL,role TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,code TEXT UNIQUE NOT NULL,name TEXT NOT NULL,venue TEXT NOT NULL,category TEXT NOT NULL,date TEXT NOT NULL,price INTEGER NOT NULL,seats INTEGER NOT NULL CHECK(seats>=0),deleted INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS bookings(id INTEGER PRIMARY KEY,user_id INTEGER REFERENCES users(id),event_id INTEGER REFERENCES events(id),tickets INTEGER NOT NULL,total INTEGER NOT NULL,booked_at TEXT NOT NULL,status TEXT NOT NULL);""")
        if admin_email and admin_password:
            salt = secrets.token_hex(16)
            c.execute(
                "INSERT OR IGNORE INTO users(email,salt,hash,role) VALUES(?,?,?,?)",
                (
                    admin_email.lower(),
                    salt,
                    password_hash(admin_password, salt),
                    "admin",
                ),
            )

    def user(authorization: str | None = Header(default=None)):
        try:
            if not authorization or not authorization.startswith("Bearer "):
                raise ValueError()
            uid = int(
                jwt.decode(authorization[7:], secret, algorithms=["HS256"])["sub"]
            )
        except (jwt.PyJWTError, ValueError, KeyError):
            fail(401, "Invalid or missing token")
        with db() as c:
            row = c.execute(
                "SELECT id,email,role FROM users WHERE id=?", (uid,)
            ).fetchone()
        if not row:
            fail(401, "Unknown user")
        return dict(row)

    def admin(u=Depends(user)):
        if u["role"] != "admin":
            fail(403, "Admin access required")
        return u

    def token(u):
        return {
            "token": jwt.encode(
                {
                    "sub": str(u["id"]),
                    "exp": datetime.now(UTC) + timedelta(hours=8),
                },
                secret,
                algorithm="HS256",
            ),
            "role": u["role"],
            "email": u["email"],
        }

    @app.post("/api/auth/register", status_code=201)
    def register(data: Credentials):
        if len(data.password) < 8:
            fail(422, "Password must contain at least 8 characters")
        salt = secrets.token_hex(16)
        try:
            with db(True) as c:
                i = c.execute(
                    "INSERT INTO users(email,salt,hash,role) VALUES(?,?,?,?)",
                    (
                        data.email.lower(),
                        salt,
                        password_hash(data.password, salt),
                        "user",
                    ),
                ).lastrowid
        except sqlite3.IntegrityError:
            fail(409, "Email already registered")
        return token(dict(id=i, role="user", email=data.email.lower()))

    @app.post("/api/auth/login")
    def login(data: Credentials):
        with db() as c:
            u = c.execute(
                "SELECT * FROM users WHERE email=?", (data.email.lower(),)
            ).fetchone()
        if not u or not hmac.compare_digest(
            u["hash"], password_hash(data.password, u["salt"])
        ):
            fail(401, "Invalid credentials")
        return token(u)

    def get_event(c, i):
        e = c.execute("SELECT * FROM events WHERE id=? AND deleted=0", (i,)).fetchone()
        if not e:
            fail(404, "Event not found")
        return e

    def event_json(e):
        d = dict(e)
        d.pop("deleted", None)
        d["price"] /= 100
        return d

    def values(e):
        return (
            e.code,
            e.name,
            e.venue,
            e.category,
            stamp(e.date),
            int(e.price * 100),
            e.seats,
        )

    @app.post("/api/events", status_code=201)
    def create(e: Event, u=Depends(admin)):
        try:
            with db(True) as c:
                i = c.execute(
                    "INSERT INTO events(code,name,venue,category,date,price,seats) VALUES(?,?,?,?,?,?,?)",
                    values(e),
                ).lastrowid
                return event_json(get_event(c, i))
        except sqlite3.IntegrityError:
            fail(409, "Event code already exists")

    @app.get("/api/events")
    @app.get("/api/events/search")
    def search(
        name: str = "",
        venue: str = "",
        category: str = "",
        startDate: AwareDatetime | None = None,
        endDate: AwareDatetime | None = None,
        minPrice: MoneyQuery | None = None,
        maxPrice: MoneyQuery | None = None,
        u=Depends(user),
    ):
        if startDate is not None and endDate is not None and startDate > endDate:
            fail(422, "Start date must not be after end date")
        if minPrice is not None and maxPrice is not None and minPrice > maxPrice:
            fail(422, "Minimum price must not exceed maximum price")
        sql = "SELECT * FROM events WHERE deleted=0 AND date>?"
        args = [now()]
        for col, val in [("name", name), ("venue", venue), ("category", category)]:
            if val:
                sql += f" AND instr(lower({col}),lower(?))>0"
                args.append(val)
        for col, op, val in [
            ("date", ">=", stamp(startDate) if startDate else None),
            ("date", "<=", stamp(endDate) if endDate else None),
            ("price", ">=", int(minPrice * 100) if minPrice is not None else None),
            ("price", "<=", int(maxPrice * 100) if maxPrice is not None else None),
        ]:
            if val is not None:
                sql += f" AND {col}{op}?"
                args.append(val)
        with db() as c:
            return [event_json(e) for e in c.execute(sql + " ORDER BY date", args)]

    @app.put("/api/events/{i}")
    def update(i: int, changes: dict, u=Depends(admin)):
        from pydantic import ValidationError

        try:
            with db(True) as c:
                old = event_json(get_event(c, i))
                old.pop("id")
                old.update(changes)
                e = Event.model_validate(old)
                c.execute(
                    "UPDATE events SET code=?,name=?,venue=?,category=?,date=?,price=?,seats=? WHERE id=?",
                    (*values(e), i),
                )
                return event_json(get_event(c, i))
        except ValidationError:
            fail(422, "Invalid event details")
        except sqlite3.IntegrityError:
            fail(409, "Event code already exists")

    @app.delete("/api/events/{i}", status_code=204)
    def delete(i: int, u=Depends(admin)):
        with db(True) as c:
            get_event(c, i)
            if c.execute(
                "SELECT 1 FROM bookings WHERE event_id=? AND status='confirmed'", (i,)
            ).fetchone():
                fail(409, "Event has confirmed bookings")
            c.execute("UPDATE events SET deleted=1 WHERE id=?", (i,))
        return Response(status_code=204)

    @app.post("/api/events/{i}/add-seats")
    def add(i: int, data: Seats, u=Depends(admin)):
        with db(True) as c:
            get_event(c, i)
            c.execute("UPDATE events SET seats=seats+? WHERE id=?", (data.seats, i))
            return event_json(get_event(c, i))

    def booking_json(b):
        d = dict(b)
        d["totalPrice"] = d.pop("total") / 100
        return d

    @app.post("/api/events/{i}/book", status_code=201)
    def book(i: int, data: Quantity, u=Depends(user)):
        with db(True) as c:
            e = get_event(c, i)
            if e["date"] <= now():
                fail(400, "Event has already started")
            if e["seats"] < data.tickets:
                fail(400, "Not enough seats available")
            c.execute("UPDATE events SET seats=seats-? WHERE id=?", (data.tickets, i))
            j = c.execute(
                "INSERT INTO bookings(user_id,event_id,tickets,total,booked_at,status) VALUES(?,?,?,?,?,?)",
                (
                    u["id"],
                    i,
                    data.tickets,
                    e["price"] * data.tickets,
                    now(),
                    "confirmed",
                ),
            ).lastrowid
            return booking_json(
                c.execute("SELECT * FROM bookings WHERE id=?", (j,)).fetchone()
            )

    @app.get("/api/bookings/me")
    def mine(u=Depends(user)):
        with db() as c:
            return [
                booking_json(b)
                for b in c.execute(
                    "SELECT b.*,e.name,e.date,e.venue FROM bookings b JOIN events e ON e.id=b.event_id WHERE user_id=? ORDER BY booked_at DESC",
                    (u["id"],),
                )
            ]

    @app.post("/api/bookings/{i}/cancel")
    def cancel(i: int, u=Depends(user)):
        with db(True) as c:
            b = c.execute("SELECT * FROM bookings WHERE id=?", (i,)).fetchone()
            if not b:
                fail(404, "Booking not found")
            if b["user_id"] != u["id"]:
                fail(403, "Not your booking")
            if b["status"] == "cancelled":
                fail(409, "Already cancelled")
            e = get_event(c, b["event_id"])
            if e["date"] <= now():
                fail(400, "Event has already started")
            c.execute("UPDATE bookings SET status='cancelled' WHERE id=?", (i,))
            c.execute(
                "UPDATE events SET seats=seats+? WHERE id=?",
                (b["tickets"], b["event_id"]),
            )
            return booking_json(
                c.execute("SELECT * FROM bookings WHERE id=?", (i,)).fetchone()
            )

    return app


def production_app():
    return create_app(
        os.getenv("DB_PATH", "events.sqlite3"),
        os.environ["JWT_SECRET"],
        os.getenv("ADMIN_EMAIL"),
        os.getenv("ADMIN_PASSWORD"),
    )
