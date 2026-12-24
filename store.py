"""ฐานข้อมูลของแอปเอง (SQLite) — ผู้ใช้ และผลประเมิน 3 ข้อ

ไม่เขียนอะไรลง HOSxP เลย · ไฟล์อยู่ที่ MH_DATA_DIR (default: ./data/mh.sqlite)
ผลประเมินเก็บเป็นประวัติ (ไม่ทับของเดิม) เพื่อดูการเปลี่ยนสีย้อนหลังได้
"""

import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta

from werkzeug.security import check_password_hash, generate_password_hash

_HERE = os.path.dirname(os.path.abspath(__file__))

try:
    from dotenv import load_dotenv     # store ถูก import ก่อน db — ต้องโหลด .env เองให้ MH_DATA_DIR มีผล

    load_dotenv(os.path.join(_HERE, ".env"))
except ImportError:
    pass

DATA_DIR = os.getenv("MH_DATA_DIR") or os.path.join(_HERE, "data")
DB_PATH = os.path.join(DATA_DIR, "mh.sqlite")

_init_lock = threading.Lock()
_ready = False

SCHEMA = """
create table if not exists users (
  id integer primary key,
  username text unique not null,
  pw_hash text not null,
  display text not null,
  hospcode text not null default 'all',   -- 'all' = เห็นทุก รพ.สต. · ไม่งั้นรหัส รพ.สต.
  is_admin integer not null default 0,
  active integer not null default 1,
  created_at text not null
);
create table if not exists assessments (
  id integer primary key,
  hn text not null,
  assess_date text not null,     -- วันที่ประเมิน (YYYY-MM-DD)
  med integer,                   -- การกินยา       1 = ดี, 0 = ไม่ดี, null = ไม่ได้ประเมิน
  care integer,                  -- ญาติดูแล
  sub integer,                   -- ไม่ใช้สารเสพติด
  note text,
  username text not null,
  created_at text not null
);
create index if not exists ix_assess_hn on assessments(hn, assess_date);
create table if not exists audit_log (
  id integer primary key,
  at text not null,
  username text not null,
  action text not null,          -- view_list / view_patient / assess / login / login_fail / logout
  hn text,
  detail text,
  ip text
);
create index if not exists ix_audit_at on audit_log(at);
create index if not exists ix_audit_hn on audit_log(hn);
"""


@contextmanager
def conn():
    global _ready
    if not _ready:
        with _init_lock:
            if not _ready:
                os.makedirs(DATA_DIR, exist_ok=True)
                c = sqlite3.connect(DB_PATH)
                c.executescript(SCHEMA)
                c.close()
                _ready = True
    c = sqlite3.connect(DB_PATH, timeout=10)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def _now():
    return datetime.now().isoformat(timespec="seconds")


# ---------------------------------------------------------------- users

def add_user(username, password, display, hospcode="all", is_admin=False):
    # pbkdf2:sha256 — scrypt ค่า default verify ไม่ผ่านบน AlmaLinux/OpenSSL ของเซิร์ฟเวอร์ รพ.
    with conn() as c:
        c.execute("insert into users(username, pw_hash, display, hospcode, is_admin, created_at) "
                  "values (?, ?, ?, ?, ?, ?)",
                  (username, generate_password_hash(password, method="pbkdf2:sha256"),
                   display, hospcode, int(is_admin), _now()))


def set_password(username, password):
    with conn() as c:
        c.execute("update users set pw_hash = ? where username = ?",
                  (generate_password_hash(password, method="pbkdf2:sha256"), username))


def set_active(username, active):
    with conn() as c:
        return c.execute("update users set active = ? where username = ?", (int(active), username)).rowcount


def check_login(username, password):
    with conn() as c:
        u = c.execute("select * from users where username = ? and active = 1", (username,)).fetchone()
    if u and check_password_hash(u["pw_hash"], password):
        return dict(u)
    return None


def find_user(username):
    """แถวผู้ใช้ตามชื่อ ทั้งที่เปิดและปิดใช้ (None = ยังไม่มี) — ใช้ตอน login ด้วยรหัส HOSxP"""
    with conn() as c:
        u = c.execute("select * from users where username = ?", (username,)).fetchone()
    return dict(u) if u else None


def create_hosxp_user(username):
    """ผู้ใช้ HOSxP ที่ยังไม่มีในแอป: สร้างบัญชีทั่วไป (ไม่ใช่ admin) รหัสแอปสุ่มที่ไม่มีใครรู้
    → เข้าได้ด้วยรหัส HOSxP จากใน รพ. เท่านั้น · admin ปิด/ตั้งรหัสให้ภายหลังได้ตามปกติ"""
    import secrets
    import sqlite3
    try:
        add_user(username, secrets.token_urlsafe(32), username)
    except sqlite3.IntegrityError:   # อีก worker สร้างไปพร้อมกัน
        pass
    u = find_user(username)
    return u if u and u["active"] else None


def hosxp_account(typed, name):
    """(ผู้ใช้, via) ของชื่อ HOSxP ที่ตรวจรหัสผ่านแล้ว · ยังไม่มี = สร้างบัญชีทั่วไป · ปิดไว้ = (None, None)
    พิมพ์ตัวพิมพ์ไม่ตรงกับ HOSxP แล้วในแอปมีบัญชีอื่นที่ต่างกันแค่ตัวพิมพ์ (เช่น admin กับ ADMIN) = ไม่ให้เข้า กันสับคน"""
    if typed != name:
        with conn() as c:
            if c.execute("select 1 from users where lower(username) = lower(?) and username <> ?", (name, name)).fetchone():
                return None, None
    row = find_user(name)
    if row:
        return (row, "hosxp") if row["active"] else (None, None)
    return create_hosxp_user(name), "hosxp_new"


def get_user(user_id):
    with conn() as c:
        u = c.execute("select * from users where id = ? and active = 1", (user_id,)).fetchone()
    return dict(u) if u else None


def list_users():
    with conn() as c:
        return [dict(r) for r in c.execute("select id, username, display, hospcode, is_admin, active "
                                           "from users order by username")]


# ---------------------------------------------------------------- assessments

def add_assessment(hn, assess_date, med, care, sub, note, username):
    with conn() as c:
        c.execute("insert into assessments(hn, assess_date, med, care, sub, note, username, created_at) "
                  "values (?, ?, ?, ?, ?, ?, ?, ?)",
                  (hn, assess_date, med, care, sub, (note or "").strip()[:500], username, _now()))


def latest_assessments():
    """{hn: ผลประเมินล่าสุด} — ล่าสุดตามวันที่ประเมิน แล้วตามเวลาบันทึก"""
    with conn() as c:
        rows = c.execute("""
            select a.* from assessments a
            where a.id = (select b.id from assessments b where b.hn = a.hn
                          order by b.assess_date desc, b.id desc limit 1)""").fetchall()
    return {r["hn"]: dict(r) for r in rows}


def history(hn):
    with conn() as c:
        return [dict(r) for r in c.execute(
            "select a.*, u.display from assessments a left join users u on u.username = a.username "
            "where a.hn = ? order by a.assess_date desc, a.id desc", (hn,))]


# ---------------------------------------------------------------- audit log (PDPA: ใครเปิดดูใคร เมื่อไร)

def log(username, action, hn=None, detail=None, ip=None):
    with conn() as c:
        c.execute("insert into audit_log(at, username, action, hn, detail, ip) values (?, ?, ?, ?, ?, ?)",
                  (_now(), username or "", action, hn, (detail or "")[:200] or None, ip))


def audit(hn=None, username=None, limit=100):
    sql, args = "select * from audit_log where 1 = 1", []
    if hn:
        sql += " and hn = ?"
        args.append(hn)
    if username:
        sql += " and username = ?"
        args.append(username)
    with conn() as c:
        return [dict(r) for r in c.execute(sql + " order by id desc limit ?", (*args, limit))]


def recent_failures(username, ip, minutes):
    """จำนวนครั้งที่ login ผิดใน N นาทีล่าสุด (ตามชื่อผู้ใช้, ตาม IP) — นับจาก audit_log
    ใช้ SQLite แทนตัวแปรในหน่วยความจำ เพราะ gunicorn มีหลาย worker"""
    since = (datetime.now() - timedelta(minutes=minutes)).isoformat(timespec="seconds")
    with conn() as c:
        q = "select count(*) from audit_log where action = 'login_fail' and at >= ? and {} = ?"
        by_user = c.execute(q.format("lower(username)"), (since, username.lower())).fetchone()[0]   # สลับตัวพิมพ์ = ชื่อเดียวกัน
        by_ip = c.execute(q.format("ip"), (since, ip)).fetchone()[0] if ip else 0
    return by_user, by_ip
