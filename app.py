"""Hotel Reservation System - Flask web app (SQLite version, ready for online hosting)."""
import hmac
import os
import secrets
import sqlite3
from datetime import date, datetime, timedelta
from functools import wraps

from flask import Flask, flash, redirect, render_template, request, session, url_for

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("HOTEL_DB_PATH", os.path.join(BASE, "hotel.db"))

# Password staff type to get in. CHANGE IT with the HOTEL_PASSWORD setting.
PASSWORD = os.environ.get("HOTEL_PASSWORD", "hotel123")

# Time zone used for "today" (the hosting server usually runs on UTC).
TZ_NAME = os.environ.get("HOTEL_TZ", "Asia/Baghdad")


def _secret_key():
    """Use HOTEL_SECRET if set, otherwise create one and keep it in a file so logins survive restarts."""
    if os.environ.get("HOTEL_SECRET"):
        return os.environ["HOTEL_SECRET"]
    path = os.path.join(BASE, ".secret_key")
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(secrets.token_hex(32))
    with open(path) as f:
        return f.read().strip()


app = Flask(__name__)
app.secret_key = _secret_key()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  PERMANENT_SESSION_LIFETIME=timedelta(days=14))

ACTIVE = "('booked','checked_in')"  # reservation statuses that block a room
ROOM_TYPES = ["single", "double", "suite"]


def today():
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo(TZ_NAME)).date()
    except Exception:
        return date.today()


# ---------------------------------------------------------------- db helpers
sqlite3.register_adapter(date, lambda d: d.isoformat())
sqlite3.register_adapter(datetime, lambda d: d.isoformat(" ", "seconds"))
sqlite3.register_converter("DATE", lambda b: date.fromisoformat(b.decode()))
sqlite3.register_converter("TIMESTAMP", lambda b: datetime.fromisoformat(b.decode()))


def db():
    conn = sqlite3.connect(DB_PATH, detect_types=sqlite3.PARSE_DECLTYPES, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def rows(sql, *params):
    conn = db()
    try:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def one(sql, *params):
    r = rows(sql, *params)
    return r[0] if r else None


def run(sql, *params):
    conn = db()
    try:
        conn.execute(sql, params)
        conn.commit()
    finally:
        conn.close()


def init_db():
    """Create the database with sample data the first time the app starts."""
    if os.path.exists(DB_PATH):
        return
    conn = db()
    try:
        with open(os.path.join(BASE, "schema.sql"), encoding="utf-8") as f:
            conn.executescript(f.read())
        t, now = today(), datetime.now().replace(microsecond=0)
        d = lambda n: t + timedelta(days=n)  # noqa: E731
        sample = [
            (1, 102, d(-1), d(2), 50, 150, "checked_in"),
            (2, 201, d(-2), d(5), 85, 595, "checked_in"),
            (3, 301, d(0), d(5), 210, 1050, "booked"),
            (4, 101, d(3), d(5), 50, 100, "booked"),
            (5, 202, d(-12), d(-2), 180, 1800, "checked_out"),
        ]
        for g, room, ci, co, price, total, status in sample:
            conn.execute("""INSERT INTO reservations(guestid,roomno,checkin,checkout,price,total,
                            finaltotal,status,createdat) VALUES (?,?,?,?,?,?,?,?,?)""",
                         (g, room, ci, co, price, total, final_total(total, (co - ci).days), status, now))
        conn.commit()
    finally:
        conn.close()


def final_total(total, nights):
    # same rule as the original SQL project
    if nights >= 7:
        return total - total * 15 // 100
    if nights >= 4:
        return total - total * 10 // 100
    return total


def parse_date(s):
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


@app.template_filter("money")
def money(v):
    return f"${v:,}" if v is not None else "-"


@app.context_processor
def inject():
    return {"today": today()}


# ---------------------------------------------------------------- login
@app.before_request
def require_login():
    if request.endpoint in ("login", "static") or session.get("ok"):
        return None
    return redirect(url_for("login", next=request.full_path))


def safe_next(target, fallback):
    return target if target and target.startswith("/") and not target.startswith("//") else fallback


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        if hmac.compare_digest(request.form.get("password", ""), PASSWORD):
            session.clear()
            session.permanent = True
            session["ok"] = True
            return redirect(safe_next(request.form.get("next"), url_for("dashboard")))
        flash("Wrong password.", "error")
    return render_template("login.html", next=request.args.get("next", ""))


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------------------------------------------------------------- dashboard
@app.route("/")
def dashboard():
    t = today()
    stats = one("""
        SELECT
          (SELECT COUNT(*) FROM rooms) AS rooms,
          (SELECT COUNT(*) FROM reservations WHERE status='checked_in') AS occupied,
          (SELECT COUNT(*) FROM reservations WHERE status='booked' AND checkin=?) AS arrivals,
          (SELECT COUNT(*) FROM reservations WHERE status='checked_in' AND checkout<=?) AS departures,
          (SELECT COUNT(*) FROM guests) AS guests,
          (SELECT IFNULL(SUM(finaltotal),0) FROM reservations WHERE status<>'cancelled') AS revenue
    """, t, t)
    arrivals = rows("""
        SELECT r.*, g.name FROM reservations r JOIN guests g ON g.id=r.guestid
        WHERE r.status='booked' AND r.checkin<=? ORDER BY r.checkin""", t)
    departures = rows("""
        SELECT r.*, g.name FROM reservations r JOIN guests g ON g.id=r.guestid
        WHERE r.status='checked_in' AND r.checkout<=? ORDER BY r.checkout""", t)
    inhouse = rows("""
        SELECT r.*, g.name FROM reservations r JOIN guests g ON g.id=r.guestid
        WHERE r.status='checked_in' ORDER BY r.roomno""")
    return render_template("dashboard.html", s=stats, arrivals=arrivals,
                           departures=departures, inhouse=inhouse)


# ---------------------------------------------------------------- rooms
@app.route("/rooms")
def rooms():
    data = rows(f"""
        SELECT rm.*,
          (SELECT g.name FROM reservations r JOIN guests g ON g.id=r.guestid
           WHERE r.roomno=rm.roomno AND r.status='checked_in' LIMIT 1) AS guest,
          (SELECT COUNT(*) FROM reservations r WHERE r.roomno=rm.roomno AND r.status IN {ACTIVE}) AS upcoming
        FROM rooms rm ORDER BY rm.roomno""")
    return render_template("rooms.html", rooms=data, types=ROOM_TYPES)


def room_form():
    f = request.form
    try:
        return {
            "roomno": int(f["roomno"]),
            "roomtype": f["roomtype"],
            "floor": int(f["floor"]),
            "price": int(f["price"]),
            "status": f.get("status", "active"),
        }
    except (KeyError, ValueError):
        return None


def room_ok(r):
    return r and r["price"] > 0 and r["roomtype"] in ROOM_TYPES and r["status"] in ("active", "maintenance")


@app.post("/rooms/add")
def room_add():
    r = room_form()
    if not room_ok(r):
        flash("Please fill in all room fields correctly.", "error")
    elif one("SELECT 1 AS x FROM rooms WHERE roomno=?", r["roomno"]):
        flash(f"Room {r['roomno']} already exists.", "error")
    else:
        run("INSERT INTO rooms(roomno,roomtype,floor,price,status) VALUES (?,?,?,?,?)",
            r["roomno"], r["roomtype"], r["floor"], r["price"], r["status"])
        flash(f"Room {r['roomno']} added.", "ok")
    return redirect(url_for("rooms"))


@app.route("/rooms/<int:no>/edit", methods=["GET", "POST"])
def room_edit(no):
    room = one("SELECT * FROM rooms WHERE roomno=?", no)
    if not room:
        flash("Room not found.", "error")
        return redirect(url_for("rooms"))
    if request.method == "POST":
        r = room_form()
        if not room_ok(r):
            flash("Please fill in all room fields correctly.", "error")
        else:
            run("UPDATE rooms SET roomtype=?, floor=?, price=?, status=? WHERE roomno=?",
                r["roomtype"], r["floor"], r["price"], r["status"], no)
            flash(f"Room {no} updated.", "ok")
            return redirect(url_for("rooms"))
    return render_template("room_edit.html", room=room, types=ROOM_TYPES)


@app.post("/rooms/<int:no>/delete")
def room_delete(no):
    if one("SELECT 1 AS x FROM reservations WHERE roomno=?", no):
        flash(f"Room {no} has reservation history and can't be deleted. Set it to maintenance instead.", "error")
    else:
        run("DELETE FROM rooms WHERE roomno=?", no)
        flash(f"Room {no} deleted.", "ok")
    return redirect(url_for("rooms"))


# ---------------------------------------------------------------- guests
@app.route("/guests")
def guests():
    q = request.args.get("q", "").strip()
    sql = """SELECT g.*, COUNT(r.id) AS stays,
                    IFNULL(SUM(CASE WHEN r.status<>'cancelled' THEN r.finaltotal END),0) AS spent
             FROM guests g LEFT JOIN reservations r ON r.guestid=g.id"""
    if q:
        like = f"%{q}%"
        data = rows(sql + " WHERE g.name LIKE ? OR g.city LIKE ? OR g.phone LIKE ? "
                    "GROUP BY g.id ORDER BY g.name", like, like, like)
    else:
        data = rows(sql + " GROUP BY g.id ORDER BY g.name")
    return render_template("guests.html", guests=data, q=q)


def guest_form():
    f = request.form
    name = f.get("name", "").strip()[:50]
    return {"name": name, "city": f.get("city", "").strip()[:30] or None,
            "phone": f.get("phone", "").strip()[:15] or None} if name else None


@app.post("/guests/add")
def guest_add():
    g = guest_form()
    if not g:
        flash("Guest name is required.", "error")
    else:
        run("INSERT INTO guests(name,city,phone) VALUES (?,?,?)", g["name"], g["city"], g["phone"])
        flash(f"Guest {g['name']} added.", "ok")
    return redirect(url_for("guests"))


@app.route("/guests/<int:gid>", methods=["GET", "POST"])
def guest_detail(gid):
    guest = one("SELECT * FROM guests WHERE id=?", gid)
    if not guest:
        flash("Guest not found.", "error")
        return redirect(url_for("guests"))
    if request.method == "POST":
        g = guest_form()
        if not g:
            flash("Guest name is required.", "error")
        else:
            run("UPDATE guests SET name=?, city=?, phone=? WHERE id=?", g["name"], g["city"], g["phone"], gid)
            flash("Guest updated.", "ok")
            return redirect(url_for("guest_detail", gid=gid))
    history = rows("SELECT * FROM reservations WHERE guestid=? ORDER BY checkin DESC", gid)
    return render_template("guest_detail.html", guest=guest, history=history)


@app.post("/guests/<int:gid>/delete")
def guest_delete(gid):
    if one("SELECT 1 AS x FROM reservations WHERE guestid=?", gid):
        flash("This guest has reservations and can't be deleted.", "error")
        return redirect(url_for("guest_detail", gid=gid))
    run("DELETE FROM guests WHERE id=?", gid)
    flash("Guest deleted.", "ok")
    return redirect(url_for("guests"))


# ---------------------------------------------------------------- reservations
@app.route("/reservations")
def reservations():
    status = request.args.get("status", "")
    sql = """SELECT r.*, g.name, rm.roomtype FROM reservations r
             JOIN guests g ON g.id=r.guestid JOIN rooms rm ON rm.roomno=r.roomno"""
    if status:
        data = rows(sql + " WHERE r.status=? ORDER BY r.checkin DESC", status)
    else:
        data = rows(sql + " ORDER BY r.checkin DESC")
    return render_template("reservations.html", res=data, status=status)


def available_rooms(checkin, checkout, roomtype=""):
    sql = f"""SELECT * FROM rooms rm
              WHERE rm.status='active'
                AND NOT EXISTS (SELECT 1 FROM reservations r
                                WHERE r.roomno=rm.roomno AND r.status IN {ACTIVE}
                                  AND r.checkin < ? AND r.checkout > ?)"""
    params = [checkout, checkin]
    if roomtype:
        sql += " AND rm.roomtype=?"
        params.append(roomtype)
    return rows(sql + " ORDER BY rm.price, rm.roomno", *params)


@app.route("/reservations/new", methods=["GET", "POST"])
def reservation_new():
    checkin = parse_date(request.values.get("checkin"))
    checkout = parse_date(request.values.get("checkout"))
    roomtype = request.values.get("roomtype", "")
    guest_list = rows("SELECT id, name, phone FROM guests ORDER BY name")

    if request.method == "POST":
        return create_reservation(checkin, checkout)

    found, nights = None, 0
    if checkin and checkout:
        if checkin < today():
            flash("Check-in can't be in the past.", "error")
        elif checkout <= checkin:
            flash("Check-out must be after check-in.", "error")
        else:
            nights = (checkout - checkin).days
            found = available_rooms(checkin, checkout, roomtype)
            for r in found:
                r["total"] = r["price"] * nights
                r["final"] = final_total(r["total"], nights)
    return render_template("reservation_new.html", checkin=checkin, checkout=checkout,
                           roomtype=roomtype, types=ROOM_TYPES, found=found,
                           nights=nights, guests=guest_list,
                           preselect=request.args.get("guest", type=int))


def create_reservation(checkin, checkout):
    f = request.form
    back = redirect(url_for("reservation_new", checkin=f.get("checkin"),
                            checkout=f.get("checkout"), roomtype=f.get("roomtype", "")))
    try:
        roomno = int(f["roomno"])
    except (KeyError, ValueError):
        flash("Choose a room.", "error")
        return back
    if not checkin or not checkout or checkout <= checkin or checkin < today():
        flash("Invalid dates.", "error")
        return back

    conn = db()
    try:
        # BEGIN IMMEDIATE locks the database for writing, so two people can't book the same room at once
        conn.execute("BEGIN IMMEDIATE")
        if f.get("guestid"):
            guestid = int(f["guestid"])
            if not conn.execute("SELECT 1 FROM guests WHERE id=?", (guestid,)).fetchone():
                conn.rollback()
                flash("Guest not found.", "error")
                return back
        else:
            g = guest_form()
            if not g:
                conn.rollback()
                flash("Select an existing guest or enter a new guest's name.", "error")
                return back
            guestid = conn.execute("INSERT INTO guests(name,city,phone) VALUES (?,?,?)",
                                   (g["name"], g["city"], g["phone"])).lastrowid

        clash = conn.execute(f"""SELECT COUNT(*) FROM reservations
                                 WHERE roomno=? AND status IN {ACTIVE} AND checkin < ? AND checkout > ?""",
                             (roomno, checkout, checkin)).fetchone()[0]
        if clash:
            conn.rollback()
            flash(f"Room {roomno} was just booked by someone else. Pick another room.", "error")
            return back
        row = conn.execute("SELECT price FROM rooms WHERE roomno=? AND status='active'", (roomno,)).fetchone()
        if not row:
            conn.rollback()
            flash("That room is not available.", "error")
            return back
        price = row[0]
        nights = (checkout - checkin).days
        total = price * nights
        rid = conn.execute("""INSERT INTO reservations(guestid,roomno,checkin,checkout,price,total,finaltotal,createdat)
                              VALUES (?,?,?,?,?,?,?,?)""",
                           (guestid, roomno, checkin, checkout, price, total, final_total(total, nights),
                            datetime.now().replace(microsecond=0))).lastrowid
        conn.commit()
    finally:
        conn.close()
    flash(f"Reservation #{rid} created for room {roomno}.", "ok")
    return redirect(url_for("reservation_detail", rid=rid))


@app.route("/reservations/<int:rid>")
def reservation_detail(rid):
    r = one("""SELECT r.*, g.name, g.city, g.phone, rm.roomtype, rm.floor
               FROM reservations r JOIN guests g ON g.id=r.guestid
               JOIN rooms rm ON rm.roomno=r.roomno WHERE r.id=?""", rid)
    if not r:
        flash("Reservation not found.", "error")
        return redirect(url_for("reservations"))
    return render_template("reservation_detail.html", r=r)


TRANSITIONS = {
    "checkin": ("booked", "checked_in", "Guest checked in."),
    "checkout": ("checked_in", "checked_out", "Guest checked out."),
    "cancel": ("booked", "cancelled", "Reservation cancelled."),
}


@app.post("/reservations/<int:rid>/<action>")
def reservation_action(rid, action):
    if action not in TRANSITIONS:
        return redirect(url_for("reservation_detail", rid=rid))
    frm, to, msg = TRANSITIONS[action]
    r = one("SELECT status, checkin FROM reservations WHERE id=?", rid)
    if not r or r["status"] != frm:
        flash("That action isn't allowed for this reservation's current status.", "error")
    elif action == "checkin" and r["checkin"] > today():
        flash("Can't check in before the check-in date.", "error")
    else:
        run("UPDATE reservations SET status=? WHERE id=? AND status=?", to, rid, frm)
        flash(msg, "ok")
    return redirect(safe_next(request.form.get("next"), url_for("reservation_detail", rid=rid)))


# ---------------------------------------------------------------- reports
@app.route("/reports")
def reports():
    by_type = rows("""
        SELECT rm.roomtype, COUNT(r.id) AS bookings, IFNULL(SUM(r.nights),0) AS nights,
               IFNULL(SUM(r.finaltotal),0) AS revenue
        FROM rooms rm LEFT JOIN reservations r ON r.roomno=rm.roomno AND r.status<>'cancelled'
        GROUP BY rm.roomtype ORDER BY revenue DESC""")
    top_guests = rows("""
        SELECT g.id, g.name, g.city, COUNT(*) AS stays, SUM(r.finaltotal) AS spent
        FROM guests g JOIN reservations r ON r.guestid=g.id AND r.status<>'cancelled'
        GROUP BY g.id, g.name, g.city ORDER BY spent DESC LIMIT 5""")
    by_city = rows("""
        SELECT IFNULL(city,'(unknown)') AS city, COUNT(*) AS guests
        FROM guests GROUP BY city ORDER BY guests DESC""")
    by_status = rows("SELECT status, COUNT(*) AS cnt FROM reservations GROUP BY status")
    return render_template("reports.html", by_type=by_type, top_guests=top_guests,
                           by_city=by_city, by_status=by_status)


init_db()

if __name__ == "__main__":
    app.run(debug=True, port=5000)
