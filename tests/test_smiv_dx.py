"""SMI-V แยกตามชนิดโรค: จิตเวช / ซึมเศร้า / จิตเวช+สารเสพติด / สารเสพติดอย่างเดียว"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("MH_SECRET_KEY", "test")

import queries  # noqa: E402


def _p(groups, smiv=True):
    return {"groups": groups, "smiv": {1: {}} if smiv else {}}


def test_not_smiv_is_none():
    assert queries.smiv_dx(_p(["psy"], smiv=False)) is None


def test_each_class():
    assert queries.smiv_dx(_p(["psy"])) == "psy"
    assert queries.smiv_dx(_p(["bip", "dep"])) == "psy"        # โรคจิต/Bipolar + ซึมเศร้า → จิตเวช
    assert queries.smiv_dx(_p(["dep"])) == "mdd"
    assert queries.smiv_dx(_p(["dep", "harm", "slp"])) == "mdd"  # X60–84 / F51 ไม่นับเป็นโรคจิตเวชอื่น
    assert queries.smiv_dx(_p(["psy", "sub"])) == "psy_sub"
    assert queries.smiv_dx(_p(["dep", "sub"])) == "psy_sub"    # ซึมเศร้า + สารเสพติด → จิตเวช + สารเสพติด
    assert queries.smiv_dx(_p(["sub"])) == "sub"
    assert queries.smiv_dx(_p(["sub", "harm"])) == "sub"
    assert queries.smiv_dx(_p(["harm"])) == "none"


def test_classes_partition_and_flags_exist():
    keys = [k for k, _, _ in queries.SMIV_DX]
    for groups in (["psy"], ["dep"], ["psy", "sub"], ["sub"], ["harm"], ["org", "sub"], ["anx"]):
        assert queries.smiv_dx(_p(groups)) in keys
    for k in keys:
        assert f"smivdx_{k}" in queries.FLAGS
