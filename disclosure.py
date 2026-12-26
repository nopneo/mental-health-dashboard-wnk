"""ซ่อนยอดน้อย (1..m-1) บนหน้าสาธารณะ รวมถึงยอดที่ "ลบย้อน" จากยอดรวมได้

หลักการ
- ยอด 1..m-1 แสดงเป็น "<m"
- ถ้าเหลือช่องที่ซ่อนน้อยเกินไปจนเอายอดรวมลบช่องที่เห็นแล้วรู้ค่า → ซ่อนช่องอื่นเพิ่ม แสดงเป็น "*"
- รายการที่แบ่งคนละกลุ่มเดียว (ช่วงอายุ สถานะยาฉีด ชนิดโรค SMI-V …) ใช้วิธี "รวมกลุ่ม" แทน — ได้ตัวเลขจริงที่ไม่เปิดเผยยอดน้อย

ทำที่ข้อมูลก่อนส่งเข้า template: ตัวเลขที่ต้องซ่อนจึงไม่มีทางหลุดไปในหน้าเว็บ (title, ความยาวแท่ง, ข้อความ alert)
m = 0 → ไม่ซ่อนอะไร (ใช้กับคนที่ login แล้ว) แต่ได้โครงข้อมูลเดียวกัน
"""
from copy import deepcopy

STAR = "*"
PCU_COLS = ("red", "yellow", "green", "psy", "missed", "lai", "lai_overdue")
COLOR_COLS = ("red", "yellow", "green")


def small(v, m):
    return bool(m) and isinstance(v, int) and 0 < v < m


def show(v, m):
    return f"<{m}" if small(v, m) else v


def _stuck(hid, val, m, free, blank=()):
    """ช่องยอดน้อยที่คนนอกคำนวณค่าได้แน่นอน — hid = {(แถว, คอลัมน์)} ที่ซ่อน · free(คอลัมน์) = ไม่รู้ยอดรวมคอลัมน์นั้น

    ช่องหนึ่งเดาไม่ได้ ก็ต่อเมื่อเปลี่ยนค่ามัน ±1 แล้วชดเชยด้วยช่องซ่อนอื่นจนผลรวมทุกแถวทุกคอลัมน์เท่าเดิมได้
    (หาเส้นทางชดเชยแบบ BFS) · คนนอกรู้ว่า "<m" คือ 1..m-1 และ "*" คือ ≥ m · blank = ช่องที่แสดง "*" แทน "<m" (เลขใดก็ได้)
    """
    col = lambda c: "free" if free(c) else c

    def ok(cell, step):
        v = val(cell)
        if cell in blank:
            return v + step >= 0
        return 1 <= v + step <= m - 1 if small(v, m) else v + step >= m

    def moves(start, step):
        if not ok(start, step):
            return False
        goal, seen, todo = col(start[1]), {start[0]}, [start[0]]
        cols = set()
        while todo:
            r = todo.pop()
            for x in hid:
                if x[0] != r or x == start or not ok(x, -step):
                    continue
                c = col(x[1])
                if c == goal:
                    return True
                if c in cols:
                    continue
                cols.add(c)
                for y in hid:
                    if col(y[1]) == c and y[0] not in seen and y != start and ok(y, step):
                        seen.add(y[0])
                        todo.append(y[0])
        return False

    return sorted((x for x in hid if small(val(x), m) and not moves(x, 1) and not moves(x, -1)), key=str)


def _next(vals, i, hid):
    """ช่องที่จะซ่อนเพิ่ม: ช่องถัดไปที่ไม่ใช่ 0 (ลำดับคงที่ — เลือกตามขนาดจะบอกใบ้ตัวเลข)"""
    order = [(i + d) % len(vals) for d in range(1, len(vals))]
    return next((j for j in order if j not in hid and vals[j]), None)


def mask_line(vals, m, forced=()):
    """แถวที่ผลรวมเปิดเผย → ค่าที่แสดงได้: "<m" ช่องยอดน้อย · "*" ช่องที่ซ่อนเพิ่มเท่าที่จำเป็นไม่ให้ลบย้อนได้"""
    hid = {i for i, v in enumerate(vals) if small(v, m)} | set(forced)
    blank = set()
    while m > 2 and not small(sum(vals), m):       # ยอดรวมเองก็แสดงเป็น "<m" = ไม่มีอะไรให้ลบ
        bad = _stuck({(0, i) for i in hid}, lambda x: vals[x[1]], m, lambda c: True, blank)
        if not bad:
            break
        j = _next(vals, bad[0][1], hid)
        if j is not None:
            hid.add(j)
        elif not blank:                            # ซ่อนครบทุกช่องแล้วยังเดาได้ (ยอดรวมน้อยมาก) → ไม่บอกว่าช่องไหนน้อย
            blank = {(0, i) for i in hid}
        else:
            break
    return [v if i not in hid else STAR if (0, i) in blank else _mark(v, m) for i, v in enumerate(vals)]


def _mark(v, m):
    return show(v, m) if small(v, m) else STAR


def merge_small(items, m, key="value", name="label", join=" + "):
    """รวมกลุ่มที่ยอดน้อยกับกลุ่มถัดไปที่ไม่ใช่ 0 (ไม่มีก็กลุ่มก่อนหน้า) จนทุกกลุ่ม ≥ m"""
    items = [dict(it) for it in items]
    while True:
        i = next((x for x, it in enumerate(items) if small(it[key], m)), None)
        live = [x for x, it in enumerate(items) if it[key] and x != i]
        if i is None or not live:
            break
        a, b = sorted((i, next((x for x in live if x > i), live[-1])))
        it, other = items[a], items.pop(b)
        it.update({key: it[key] + other[key], name: it[name] + join + other[name], "merged": True})
        if "pct" in it:
            it["pct"] = round(it["pct"] + other["pct"], 1)
        if "keys" in it:
            it["keys"] = it["keys"] + other["keys"]
    for it in items:
        if small(it[key], m):              # เหลือกลุ่มเดียวแต่ยังน้อย
            it[key] = show(it[key], m)
            if "pct" in it:
                it["pct"] = None
    return items


def _pcu(rows, m, secret=()):
    """ตาราง รพ.สต.: กันลบย้อนทั้งแนวแถว (แดง+เหลือง+เขียว = ผู้ป่วย) และแนวคอลัมน์ (ผลรวม = แถวรวม)
    secret = คอลัมน์ที่ยอดรวมถูกซ่อนที่อื่น → ต้องมีช่องซ่อนในคอลัมน์ ไม่งั้นบวกเองได้"""
    rows = [dict(r) for r in rows if r["n"]]
    while len(rows) > 1 and any(small(r["n"], m) for r in rows):
        r = min((x for x in rows if small(x["n"], m)), key=lambda x: x["n"])
        rest = [x for x in rows if x is not r]
        pair = {"unk": "out", "out": "unk"}.get(r["code"])
        to = next((x for x in rest if x["code"] == pair), None) or min(rest, key=lambda x: x["n"])
        for c in ("n",) + PCU_COLS:
            to[c] += r[c]
        to["name"] = to["name"] + " + " + r["name"]
        to["merged"] = True
        rows = rest
    total = {c: sum(r[c] for r in rows) for c in ("n",) + PCU_COLS}
    out = {}
    for c in PCU_COLS[len(COLOR_COLS):]:
        vals = [r[c] for r in rows]
        # ยอดรวมถูกซ่อนที่อื่น → ซ่อนทั้งคอลัมน์ ไม่งั้นบวกเองได้
        shown = [STAR if v and m else v for v in vals] if c in secret else mask_line(vals, m)
        out.update({(i, c): v for i, v in enumerate(shown)})
    val = lambda x: rows[x[0]][x[1]]
    free = lambda c: c in secret or small(total[c], m)
    col, blank = {(i, c) for i in range(len(rows)) for c in COLOR_COLS if small(rows[i][c], m)}, set()
    while m > 2:
        bad = _stuck(col, val, m, free, blank)
        if not bad:
            break
        i, c = bad[0]
        in_row = [k for k, x in enumerate(COLOR_COLS) if (i, x) in col]
        j = _next([rows[i][x] for x in COLOR_COLS], COLOR_COLS.index(c), in_row)
        k = _next([r[c] for r in rows], i, [a for a in range(len(rows)) if (a, c) in col])
        spare = [(a, b) for a in range(len(rows)) for b in COLOR_COLS if (a, b) not in col and rows[a][b]]
        if j is not None and (len(in_row) < 2 or k is None):
            col.add((i, COLOR_COLS[j]))
        elif k is not None:
            col.add((k, c))
        elif spare:
            col.add(spare[0])
        elif not blank:
            blank = set(col)
        else:
            break
    out.update({x: STAR if x in blank else _mark(val(x), m) for x in col})
    for i, r in enumerate(rows):
        r["bar"] = not any((i, c) in col for c in COLOR_COLS)
        r.update({c: out[(i, c)] for c in PCU_COLS if (i, c) in out})
        r["n"] = show(r["n"], m)
    return rows, total


def _smiv(sm, m):
    """ชนิดโรคแบ่งเป็นสองฝั่งที่รู้ผลรวมอยู่แล้ว (ยอด "ร่วมกับสารเสพติด" และส่วนที่เหลือ) → รวมกลุ่มในฝั่งเดียวกันก่อน"""
    total, sub = sm["total"], sm["sub"]
    dx = [d for d in sm["dx"] if d["n"] or d["key"] != "none"]
    n_before = len(dx)
    side_s = merge_small([d for d in dx if d["key"] in ("psy_sub", "sub")], m, key="n", join=" หรือ ") if not small(sub, m) else None
    side_n = merge_small([d for d in dx if d["key"] not in ("psy_sub", "sub")], m, key="n", join=" หรือ ") \
        if not small(total - sub, m) else None
    cross = side_s is None or side_n is None       # ฝั่งหนึ่งน้อยทั้งฝั่ง → ต้องรวมข้ามฝั่ง และไม่บอกยอดฝั่ง
    dx = merge_small(dx, m, key="n", join=" หรือ ") if cross else side_n + side_s
    for d in dx:
        if len(dx) != n_before and d.get("merged"):
            d["flag"] = "smiv_sub" if not cross and d["key"] in ("psy_sub", "sub") else "smiv"
            d["hint"] = "รวมกลุ่มเพราะบางกลุ่มมีน้อยราย"
        d["pct"] = round(d["n"] * 100 / total, 1) if isinstance(d["n"], int) and total and d["n"] else None
    sm["dx"] = dx
    for lv in sm["levels"]:
        lv["n"], lv["sub"] = show(lv["n"], m), _part(lv["sub"], lv["n"], m)
    # รวมข้ามฝั่งแล้วต้องไม่บอกแม้แต่ว่ายอดฝั่งน้อยหรือไม่น้อย
    sm["total"], sm["sub"] = show(total, m), STAR if cross and sub and not small(total, m) else show(sub, m)


def _part(v, whole, m):
    """ยอดย่อยที่แสดงคู่กับยอดเต็ม: ส่วนต่างน้อยก็ต้องซ่อน"""
    return STAR if v and not small(v, m) and small(whole - v, m) else show(v, m)


def _lai(s, k, m):
    """สถานะยาฉีด · ยอด due+late และ overdue เปิดเผยใน Alert / แถวรวม รพ.สต. ด้วย จึงต้องซ่อนให้ตรงกัน"""
    st = [dict(x, keys=[x["key"]]) for x in s["lai_status"]]
    by = {x["key"]: x for x in st}
    if any(small(x["value"], m) for x in st):
        d, l = by["due"], by["late"]
        d.update(value=d["value"] + l["value"], pct=round(d["pct"] + l["pct"], 1), keys=["due", "late"],
                 label="ครบกำหนด ±7 วัน", merged=True)
        st.remove(l)
        s["lai_ontime_pct"] = None         # ฉีดตามรอบ % = ok + due → ใช้ลบหาค่า late ได้
    alone = {tuple(x["keys"]) for x in st}
    s["lai_status"] = merge_small(st, m)
    for it in s["lai_status"]:
        if tuple(it["keys"]) in alone:
            continue
        s["lai_ontime_pct"] = None
        for key, f in (("due", "lai_due"), ("overdue", "lai_overdue")):
            if key in it["keys"] and k[f]:
                k[f] = STAR


def mask(s, m):
    s = deepcopy(s)
    k = s["kpi"]
    m = m or 0

    # ---- สีเฝ้าระวัง
    colors = s["colors_items"]
    for c, v in zip(colors, mask_line([c["value"] for c in colors], m)):
        if isinstance(v, str):
            c["value"], c["pct"] = v, None
    total_colors = {c["key"]: c["value"] for c in colors}
    hid = any(isinstance(v, str) for v in total_colors.values())
    s["colors_bar"] = not hid

    # ---- เกณฑ์ 3 ข้อ (ผลรวม "ไม่ดี" ของแต่ละข้อใช้คำนวณหาจำนวนสีแดงได้ → สีถูกซ่อนต้องซ่อนเกณฑ์ด้วย)
    for c in s["crit_counts"]:
        vals = [c["good"], c["bad"], c["na"]]
        forced = [i for i in (0, 1) if vals[i]] if hid and c["bad"] else []
        c["good"], c["bad"], c["na"] = mask_line(vals, m, forced)
        if isinstance(c["na"], str) and s["incomplete"]:
            s["incomplete"] = STAR
    if isinstance(s["incomplete"], int):
        s["incomplete"] = _part(s["incomplete"], k["total"], m)

    # ---- กลุ่มโรค / ซึมเศร้าตามอายุ / SMI-V
    for d, v in zip(s["dep_age"], mask_line([d["n"] for d in s["dep_age"]], m)):
        d["n"] = v
    for g in s["groups"]:
        g["n"] = show(g["n"], m)
        g.pop("main", None)
    _smiv(s["smiv"], m)

    # ---- ยาฉีด
    _lai(s, k, m)
    s["lai_drugs"] = merge_small(s["lai_drugs"], m, name="name")

    # ---- อายุ เพศ
    s["age"] = merge_small(s["age"], m, join=", ")
    s["sex"] = merge_small(s["sex"], m)

    # ---- ส่งต่อ: รายการมีแค่ 5 อันดับแรก ส่วนที่เหลือคำนวณจากยอดรวมได้ → นับเป็นอีกกลุ่ม
    if m:
        rest = k["refer_12m"] - sum(d["value"] for d in s["refer_dests"])
        parts = [dict(d) for d in s["refer_dests"]] + ([{"name": "", "value": rest, "rest": True}] if rest > 0 else [])
        if any(small(d["value"], m) for d in parts):
            parts = merge_small(parts, m, name="name")
            for d in parts:
                if d.get("merged") or d.get("rest"):
                    d["name"], d["rest"] = "โรงพยาบาลอื่น ๆ รวมกัน", True
            s["refer_dests"] = sorted(parts, key=lambda d: bool(d.get("rest")))

    # ---- Admit / D/C: มาแล้ว + ยังไม่มา = D/C ทั้งหมด → ซ่อนยอดทั้งหมด เก็บยอด "ยังไม่ติดตาม" ไว้ใช้งาน
    ipd = s["ipd"]
    if small(ipd["dc_done"], m) or small(ipd["dc_pending"], m):
        ipd["dc30"] = _mark(ipd["dc30"], m)
    for f in ("episodes", "pts", "dc30", "dc_done", "dc_pending"):
        ipd[f] = show(ipd[f], m)

    # ---- ตาราง รพ.สต.
    secret = [c for c, v in total_colors.items() if not isinstance(v, int)]
    if not isinstance(k["lai_overdue"], int):
        secret.append("lai_overdue")
    s["by_pcu"], tot = _pcu(s["by_pcu"], m, secret)
    tot = {c: show(v, m) for c, v in tot.items()}
    if hid:                                  # แถวรวมต้องตรงกับบล็อก 2
        tot.update(total_colors)
    if not isinstance(k["lai_overdue"], int):
        tot["lai_overdue"] = k["lai_overdue"]
    s["pcu_total"] = tot

    # ---- KPI, คัดกรอง, Alert (ข้อความต้องใช้ยอดที่ซ่อนแล้ว)
    k["missed_30"] = _part(k["missed_30"], k["missed"], m)
    k["refer_month"] = _part(k["refer_month"], k["refer_12m"], m)
    for f in k:
        if f != "fy":
            k[f] = show(k[f], m)
    s["screen"] = {f: show(v, m) for f, v in (s["screen"] or {}).items()}
    counts = {"lai_overdue": k["lai_overdue"], "dc": k["dc_pending"], "q8": k["q8"], "missed": k["missed_30"],
              "lai_due": k["lai_due"], "incomplete": s["incomplete"]}
    for a in s["alerts"]:
        n = counts[a["flag"]]
        a["issue"] = a.pop("fmt").format(f"{n:,}" if isinstance(n, int) else n)
        a.pop("n", None)
    for f in ("colors", "missed_pct"):         # ยอดดิบที่หน้าเว็บไม่ได้ใช้ — ไม่ส่งต่อ
        s.pop(f, None)
    return s


def mask_years(rows, m):
    """กราฟรายปี: ร้อยละขาดนัด × จำนวนนัด = ยอดขาดนัด → ถ้ายอดขาดนัดน้อย ไม่แสดงร้อยละ"""
    return [dict(r, missed_pct=None) if small(r.get("missed"), m) else r for r in rows]
