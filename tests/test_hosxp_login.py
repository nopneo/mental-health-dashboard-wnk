"""ใน รพ. ใช้รหัส HOSxP ของชื่อเดียวกันได้ (เฉพาะบัญชีที่มีในแอป) · เปลี่ยนรหัสใน HOSxP มีผลทันที"""
import hashlib
import re

import pytest

import app as appmod
import db
import hosxp_auth
import store

HPW = "hos1234"


def _md5(s):
    return hashlib.md5(s.encode("tis-620")).hexdigest()


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(store, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(store, "DB_PATH", str(tmp_path / "t.sqlite"))
    monkeypatch.setattr(store, "_ready", False)
    monkeypatch.setattr(appmod.app, "secret_key", "test-secret")
    monkeypatch.delenv("MH_LIST_LAN_ONLY", raising=False)
    pass
    appmod.app.config["TESTING"] = True
    store.add_user("nurse1", "secret-pass-1", "พยาบาล 1")
    return appmod.app.test_client()


@pytest.fixture
def hosxp(monkeypatch):
    accounts = {"nurse1": (_md5(HPW), "N")}
    calls = []

    def fetch_one(sql, args=None):
        calls.append(args)
        assert "opduser" in sql and args and len(args) == 1
        k = next((k for k in accounts if k.lower() == args[0].lower()), None)   # MariaDB เทียบไม่สนตัวพิมพ์
        h, d = accounts.get(k, (None, None))
        return {"u": k, "h": h, "d": d} if h else {}
    monkeypatch.setattr(db, "fetch_one", fetch_one)
    return accounts, calls


def login(client, username="nurse1", password="secret-pass-1"):
    html = client.get("/login").get_data(as_text=True)
    tok = re.search(r'name="csrf" value="([^"]+)"', html).group(1)
    return client.post("/login", data={"csrf": tok, "username": username, "password": password})


@pytest.mark.parametrize("stored, disabled, pw, ok", [
    (_md5(HPW), "N", HPW, True), (_md5(HPW).upper(), "", HPW, True), (_md5(HPW), "N", "wrong", False),
    (_md5(HPW), "Y", HPW, False), ("", "N", "", False), (_md5("ทดสอบ12"), None, "ทดสอบ12", True)])
def test_check(stored, disabled, pw, ok):
    assert bool(hosxp_auth.check("u", pw, lambda sql, args: {"u": "u", "h": stored, "d": disabled})) is ok


def test_check_db_error_is_false():
    def boom(sql, args):
        raise ConnectionError("down")
    assert hosxp_auth.check("u", HPW, boom) is None


def test_lan_login_with_hosxp_password(client, hosxp):
    assert login(client, password=HPW).status_code == 302
    assert any(a["action"] == "login" and a["detail"] == "hosxp" for a in store.audit(username="nurse1"))


def test_app_password_does_not_ask_hosxp(client, hosxp):
    assert login(client).status_code == 302 and hosxp[1] == []


def test_hosxp_password_change_takes_effect(client, hosxp):
    hosxp[0]["nurse1"] = (_md5("new-pass-9"), "N")
    assert login(client, password=HPW).status_code == 200
    assert login(client, password="new-pass-9").status_code == 302


def test_name_not_in_hosxp_is_refused(client, hosxp):
    assert login(client, "stranger", HPW).status_code == 200 and store.find_user("stranger") is None


def test_inactive_account_is_refused(client, hosxp):
    store.set_active("nurse1", False)
    assert login(client, password=HPW).status_code == 200 and hosxp[1] == []


def test_not_from_lan_never_asks_hosxp(client, hosxp, monkeypatch):
    monkeypatch.setattr(appmod, "from_lan", lambda: False)
    monkeypatch.setenv("MH_LIST_LAN_ONLY", "0")
    assert login(client, password=HPW).status_code == 200 and hosxp[1] == []


def test_can_be_turned_off(client, hosxp, monkeypatch):
    monkeypatch.setattr(appmod, "HOSXP_LOGIN", False)
    assert login(client, password=HPW).status_code == 200


def test_login_page_hint(client, hosxp):
    assert "รหัสเดียวกับโปรแกรม HOSxP" in client.get("/login").get_data(as_text=True)


def test_hosxp_user_without_account_gets_regular_account(client, hosxp):
    hosxp[0]["midwife7"] = (_md5(HPW), "N")
    assert login(client, "midwife7", HPW).status_code == 302
    u = store.find_user("midwife7")
    assert u and u["active"] == 1 and u["is_admin"] == 0
    assert any(a["action"] == "login" and a["detail"] == "hosxp_new" for a in store.audit(username="midwife7"))
    assert store.check_login("midwife7", HPW) is None            # ไม่ได้เก็บรหัส HOSxP ไว้ในแอป


def test_wrong_hosxp_password_creates_nothing(client, hosxp):
    hosxp[0]["midwife7"] = (_md5(HPW), "N")
    assert login(client, "midwife7", "nope").status_code == 200
    assert store.find_user("midwife7") is None


def test_case_must_match_hosxp_loginname(client, hosxp):
    hosxp[0]["ADMIN"] = (_md5(HPW), "N")                         # ฐาน HOSxP เทียบไม่สนตัวพิมพ์
    store.add_user("admin", "admin-pass-123", "ผู้ดูแล", is_admin=True)
    assert login(client, "admin", HPW).status_code == 200
    assert login(client, "Admin", HPW).status_code == 200
    assert store.find_user("Admin") is None


def test_disabled_hosxp_account_creates_nothing(client, hosxp):
    hosxp[0]["old1"] = (_md5(HPW), "Y")
    assert login(client, "old1", HPW).status_code == 200
    assert store.find_user("old1") is None


def test_login_events_reach_login_notify(client, hosxp, monkeypatch, tmp_path):
    import login_notify
    sent = []
    monkeypatch.setitem(login_notify._cfg, "path", str(tmp_path / "ln.sqlite"))
    monkeypatch.setattr(login_notify, "_send_async", lambda text, s: sent.append(text))
    monkeypatch.setattr(login_notify, "_start_ticker", lambda: None)
    login_notify._set({"enabled": "1", "client_key": "ck", "secret_key": "sk", "fail_n": "3"})
    for _ in range(3):
        login(client, password="wrong-pass")
    hosxp[0]["midwife7"] = (_md5(HPW), "N")
    login(client, "midwife7", HPW)
    assert "ใส่รหัสผิด 3 ครั้ง" in sent[0] and "nurse1" in sent[0]
    assert "เข้าครั้งแรก" in sent[1] and "midwife7" in sent[1]


def test_any_letter_case_uses_hosxp_name(client, hosxp):
    hosxp[0]["midwife7"] = (_md5(HPW), "N")
    assert login(client, "Midwife7", HPW).status_code == 302                  # ครั้งแรก: สร้างตามชื่อใน HOSxP
    assert store.find_user("Midwife7") is None and store.find_user("midwife7")["is_admin"] == 0
    client.post("/logout")
    n = len(store.list_users())
    with client.session_transaction() as s:
        s.clear()
    assert login(client, "MIDWIFE7", HPW).status_code == 302                  # ครั้งต่อไป: บัญชีเดิม
    assert len(store.list_users()) == n


def test_any_letter_case_keeps_deactivated_account_out(client, hosxp):
    hosxp[0]["midwife7"] = (_md5(HPW), "N")
    store.create_hosxp_user("midwife7")
    store.set_active("midwife7", False)
    assert login(client, "Midwife7", HPW).status_code == 200


def test_letter_case_does_not_split_failure_count(client):
    for u in ("nurse1", "Nurse1", "NURSE1"):
        store.log(u, "login_fail", ip="192.168.1.9")
    assert store.recent_failures("nURSE1", "", 15)[0] == 3
