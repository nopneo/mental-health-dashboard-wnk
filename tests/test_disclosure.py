"""ยอดน้อย (1–4) ต้องคำนวณย้อนไม่ได้จากตัวเลขอื่นในหน้าเดียวกัน

จำลองคนนอก: ไล่ทุกชุดตัวเลขที่ "เข้ากันได้กับสิ่งที่หน้าเว็บแสดง" (เลขที่เห็นตรง ผลรวมตรง "<5" = 1–4 "*" = ซ่อน)
ถ้าช่องยอดน้อยช่องไหนเหลือค่าที่เป็นไปได้ค่าเดียว = คนนอกรู้ค่านั้นแน่นอน → ไม่ผ่าน
"""
import random
from collections import defaultdict
from itertools import product

import pytest

import disclosure as dc

M = 5


def _by_sum(n, top):
    out = defaultdict(list)
    for c in product(range(top + 1), repeat=n):
        if sum(c) <= top:
            out[sum(c)].append(c)
    return out


def _fits(shown, v, all_star=False):
    if shown == "<5":
        return 0 < v < M
    if shown == "*":
        return v >= (0 if all_star else M)
    return shown == v


def _leaks(cases, publish, fits):
    """fits(display, candidate) → candidate อธิบายสิ่งที่หน้าเว็บแสดงได้หรือไม่"""
    out = []
    for total, cs in cases.items():
        if total < M:                       # ยอดรวมเองแสดงเป็น "<5"
            continue
        for c in cs:
            if not any(0 < v < M for v in c):
                continue
            d = publish(c)
            ok = [x for x in cs if fits(d, x)]
            assert c in ok
            out += [(c, i, d) for i, v in enumerate(c) if 0 < v < M and len({x[i] for x in ok}) == 1]
    return out


def test_mask_line_not_reversible():
    def fits(d, x):
        return all(_fits(s, v, "<5" not in d) for s, v in zip(d, x))
    assert not _leaks(_by_sum(3, 24), lambda c: dc.mask_line(list(c), M), fits)


def _items_fit(items, names, x):
    val = dict(zip(names, x))
    return all(sum(val[k] for k in label.split(" + ")) == n for label, n in items)


def test_merge_small_not_reversible():
    names = "abcd"

    def pub(c):
        return [(x["label"], x["value"]) for x in dc.merge_small([{"label": k, "value": v} for k, v in zip(names, c)], M)]
    assert not _leaks(_by_sum(4, 16), pub, lambda d, x: _items_fit(d, names, x))


def _smiv_view(c):
    psy, mdd, both, sub = c
    sm = {"total": sum(c), "sub": both + sub, "levels": [],
          "dx": [{"key": k, "label": k, "hint": "", "flag": k, "n": v}
                 for k, v in (("psy", psy), ("mdd", mdd), ("psy_sub", both), ("sub", sub), ("none", 0))]}
    dc._smiv(sm, M)
    return sm["total"], sm["sub"], [(d["label"], d["n"], d["pct"]) for d in sm["dx"]]


def test_smiv_not_reversible():
    def fits(d, x):
        items = [(label.replace(" หรือ ", " + "), n) for label, n, _ in d[2]]
        return _fits(d[1], x[2] + x[3], True) and _items_fit(items, ("psy", "mdd", "psy_sub", "sub"), x)
    assert not _leaks(_by_sum(4, 15), _smiv_view, fits)


def test_smiv_real_case():
    """32 + 8 + 13 + 3 = 56 และยอดร่วมสารเสพติด 16 แสดงอยู่ → ต้องไม่เหลือทางรู้ว่า "สารเสพติดอย่างเดียว" = 3"""
    total, sub, dx = _smiv_view((32, 8, 13, 3))
    assert (total, sub) == (56, 16)
    assert [n for _, n, _ in dx] == [32, 8, 16]


def _lai_view(c):
    ok, due, late, over = c
    n = sum(c)
    k = {"lai_due": due + late, "lai_overdue": over}
    s = {"lai_ontime_pct": round((ok + due) * 100 / n, 1) if n else 0,
         "lai_status": [{"key": key, "label": key, "value": v, "pct": round(v * 100 / n, 1) if n else 0}
                        for key, v in (("ok", ok), ("due", due), ("late", late), ("overdue", over))]}
    dc._lai(s, k, M)
    return (dc.show(n, M), dc.show(k["lai_due"], M), dc.show(k["lai_overdue"], M), s["lai_ontime_pct"],
            [(x["label"], x["value"]) for x in s["lai_status"]])


def test_lai_not_reversible():
    def fits(d, x):
        ok, due, late, over = x
        n = sum(x)
        val = {"ok": ok, "due": due, "late": late, "overdue": over, "ครบกำหนด ±7 วัน": due + late}
        return (_fits(d[1], due + late, True) and _fits(d[2], over, True)
                and (d[3] is None or d[3] == round((ok + due) * 100 / n, 1))
                and all(sum(val[k] for k in label.split(" + ")) == v for label, v in d[4]))
    assert not _leaks(_by_sum(4, 16), _lai_view, fits)


def _pcu_rows(rng, n):
    rows = []
    for i in range(n):
        r, y, g = rng.choice([0, 0, 1, 2, 3, 4, 7] if n > 5 else [0, 0, 0, 0, 1]), rng.randint(0, 40), rng.randint(0, 90)
        rows.append({"code": str(i), "name": str(i), "n": r + y + g, "red": r, "yellow": y, "green": g,
                     "psy": rng.randint(0, 30), "missed": rng.choice([0, 1, 3, 6, 12]),
                     "lai": rng.choice([0, 2, 5, 9]), "lai_overdue": rng.choice([0, 0, 0, 1, 2])})
    return rows


@pytest.mark.parametrize("seed", [7, 8, 9])
def test_pcu_table_not_reversible(seed):
    """สมการจริงของตาราง (ผลรวมแถว + แถวรวม) แก้ด้วย linear programming: ทุกช่อง "<5" ต้องเหลือค่าที่เป็นไปได้ > 1 ค่า"""
    opt = pytest.importorskip("scipy.optimize")
    rng = random.Random(seed)
    for _ in range(40):
        raw = _pcu_rows(rng, rng.randint(4, 14))
        # เหมือน mask(): ยอดรวมสีถูกซ่อนในบล็อก 2 ก่อน แล้วแถวรวมของตารางซ่อนตาม
        sums = dc.mask_line([sum(r[c] for r in raw) for c in dc.COLOR_COLS], M)
        secret = [c for c, v in zip(dc.COLOR_COLS, sums) if isinstance(v, str)]
        rows, total = dc._pcu(raw, M, secret)
        true = [{c: r[c] for c in dc.PCU_COLS} for r in raw if r["n"]]
        if len(true) != len(rows):          # มีหน่วยที่ถูกรวม — ไม่มีค่าจริงรายแถวให้เทียบ
            continue
        cells = [(i, c) for i, r in enumerate(rows) for c in dc.PCU_COLS if isinstance(r[c], str)]
        idx = {x: j for j, x in enumerate(cells)}
        A, b = [], []
        lines = [([(i, c) for c in dc.COLOR_COLS], r["n"]) for i, r in enumerate(rows)]
        lines += [([(i, c) for i in range(len(rows))], total[c]) for c in dc.PCU_COLS if c not in secret and not dc.small(total[c], M)]
        for line, tot in lines:
            hid = [x for x in line if x in idx]
            if hid:
                row = [0] * len(cells)
                for x in hid:
                    row[idx[x]] = 1
                A.append(row)
                b.append(tot - sum(rows[i][c] for i, c in line if (i, c) not in idx))
        # ถ้ามี "<5" ในกลุ่มเดียวกัน คนนอกเดาได้ว่า "*" ≥ 5 · ถ้าทั้งกลุ่มเป็น "*" ไม่รู้อะไรเลย
        group = lambda c: dc.COLOR_COLS if c in dc.COLOR_COLS else (c,)
        told = {c: any(r[x] == "<5" for r in rows for x in group(c)) for c in dc.PCU_COLS}
        bounds = [(1, M - 1) if rows[i][c] == "<5" else (M if told[c] else 0, None) for i, c in cells]
        targets = [[x] for x in cells if 0 < true[x[0]][x[1]] < M]
        targets += [[x for x in cells if x[1] == c] for c in dc.COLOR_COLS if dc.small(total[c], M)]    # ยอดรวมสีที่น้อย
        for target in targets:
            obj = [0] * len(cells)
            for x in target:
                obj[idx[x]] = 1
            lo = opt.linprog(obj, A_eq=A or None, b_eq=b or None, bounds=bounds).fun
            hi = -opt.linprog([-v for v in obj], A_eq=A or None, b_eq=b or None, bounds=bounds).fun
            assert hi - lo > 0.99, (rows, target, lo, hi)


def test_logged_in_sees_everything():
    rows = [{"code": "1", "name": "ก", "n": 3, "red": 1, "yellow": 1, "green": 1, "psy": 1, "missed": 0, "lai": 0,
             "lai_overdue": 0}]
    got, total = dc._pcu(rows, 0)
    assert got[0]["red"] == 1 and got[0]["bar"] and total["n"] == 3
    assert dc.merge_small([{"label": "a", "value": 1}, {"label": "b", "value": 9}], 0) == [
        {"label": "a", "value": 1}, {"label": "b", "value": 9}]


def test_missed_rate_hidden_when_count_small():
    rows = [{"fy": 2570, "apps": 40, "missed": 2, "missed_pct": 5.0}, {"fy": 2569, "apps": 400, "missed": 40, "missed_pct": 10.0}]
    assert [r["missed_pct"] for r in dc.mask_years(rows, M)] == [None, 10.0]
    assert [r["missed_pct"] for r in dc.mask_years(rows, 0)] == [5.0, 10.0]


def _summary():
    """ยอดจำลองครบทุกช่องที่ public_summary() ส่งมา โดยมียอดน้อยกระจายอยู่ทุกบล็อก"""
    pcu = [dict(code=c, name=c, n=r + y + g, red=r, yellow=y, green=g, psy=p, missed=m, lai=l, lai_overdue=o)
           for c, r, y, g, p, m, l, o in (("01", 3, 20, 40, 9, 2, 6, 1), ("02", 0, 9, 30, 4, 8, 2, 0),
                                          ("03", 11, 30, 60, 20, 12, 9, 6), ("unk", 0, 1, 2, 0, 0, 0, 0), ("out", 0, 10, 30, 8, 7, 7, 0))]
    total = sum(r["n"] for r in pcu)
    items = lambda key, pairs: [{"key": k, "label": k, "name": k, "color": "#000", key: v,
                                 "pct": round(v * 100 / max(1, sum(x for _, x in pairs)), 1)} for k, v in pairs]
    return {
        "kpi": dict(total=total, slp_only=2, new_fy=3, missed=29, missed_30=26, lai=24, lai_due=5, lai_overdue=7, admit=1,
                    dc30=11, dc_pending=8, refer_month=2, refer_12m=31, q8=4, selfharm=2, fy=2570),
        "colors": {}, "colors_items": items("value", [("red", 14), ("yellow", 70), ("green", 162)]),
        "crit_counts": [dict(key="med", label="m", good=total - 30, bad=30, na=0), dict(key="care", label="c", good=3, bad=0, na=total - 3),
                        dict(key="sub", label="s", good=total - 60, bad=60, na=0)],
        "incomplete": total - 3, "groups": items("n", [("psy", 60), ("oth", 4)]),
        "dep_age": [dict(key="adult", flag="dep_adult", label="a", n=50), dict(key="child", flag="dep_child", label="b", n=3)],
        "smiv": {"total": 56, "sub": 16, "levels": [dict(lv=1, flag="smiv1", label="v1", n=10, sub=3)],
                 "dx": [dict(key=k, flag=k, label=k, hint="", n=n) for k, n in (("psy", 32), ("mdd", 8), ("psy_sub", 13), ("sub", 3), ("none", 0))]},
        "age": items("value", [("< 15", 4), ("15–24", 40), ("60+", total - 44)]),
        "sex": items("value", [("ชาย", total - 100), ("หญิง", 100)]),
        "lai_status": items("value", [("ok", 12), ("due", 3), ("late", 2), ("overdue", 7)]), "lai_ontime_pct": 62.5,
        "lai_drugs": items("value", [("A", 20), ("B", 4)]), "refer_dests": items("value", [("R1", 13), ("R2", 9), ("R3", 7), ("R4", 1), ("R5", 1)]),
        "ipd": dict(episodes=47, pts=41, dc30=11, dc_pending=8, dc_done=3), "missed_pct": 9.9, "by_pcu": pcu,
        "screen": dict(screens=259, pts=212, q2_pos=101, q9_mild=42, q9_mod=23, q9_sev=3, q8_low=32, q8_mid=11, q8_high=2),
        "alerts": [dict(level="high", fmt="8Q {} ราย", where="", status="", action="", flag="q8")],
    }


def _numbers(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            yield from _numbers(v, f"{path}.{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from _numbers(v, f"{path}[{i}]")
    elif isinstance(o, int) and not isinstance(o, bool):
        yield path, o


def test_masked_page_has_no_small_number_left():
    raw = _summary()
    out = dc.mask(raw, M)
    assert [x for x in _numbers(out) if 0 < x[1] < M and not x[0].endswith(".lv")] == []
    assert out["alerts"][0]["issue"] == "8Q <5 ราย"
    assert out["kpi"]["missed_30"] == "*"               # 29 − 26 = 3
    assert out["ipd"]["dc30"] == "*"                     # 11 − 8 = 3
    assert out["incomplete"] == "*"
    assert out["lai_ontime_pct"] is None                 # ok + due → หา late ได้
    assert sum(d["value"] for d in out["refer_dests"]) == 31
    assert raw == _summary()                             # ไม่แก้ข้อมูลต้นทาง


@pytest.mark.parametrize("user", [None, {"id": 1, "username": "u", "name": "u"}])
def test_page_renders(user, monkeypatch):
    import datetime
    import app as appmod
    import queries
    win = queries.period(None)
    monkeypatch.setattr(queries, "registry", lambda force=False, fy=None: {"pts": {}, "at": datetime.datetime.now(), "secs": 0, "win": win})
    monkeypatch.setattr(queries, "public_summary", lambda pts, w=None: _summary())
    monkeypatch.setattr(queries, "yearly", lambda: [
        {"fy": 2568, "partial": False, "total": 90, "new_pts": 3, "lai_pts": 2}, {"fy": 2569, "partial": False, "total": 80, "new_pts": 9, "lai_pts": 7}])
    monkeypatch.setattr(appmod, "_load_user", lambda: setattr(appmod.g, "user", user))
    html = appmod.app.test_client().get("/").get_data(as_text=True)
    assert "รายใหม่ &lt;5 ราย</title>" in html if not user else "รายใหม่ 3 ราย</title>" in html
    assert ("8Q &lt;5 ราย" in html) == (user is None) and ("8Q 4 ราย" in html) == (user is not None)
    assert ("“*” = ซ่อนเพิ่ม" in html) == (user is None)
