import re

import pytest

from app.core.extractor import extract, mask_pii

@pytest.mark.parametrize("text,field,expected", [
    ("SEBI Reg INA999999001", "reg_nos", ["INA999999001"]),
    ("reg no: inh 999 999 001", "reg_nos", ["INH999999001"]),
    ("INA999999001 9999900001", "phones", ["9999900001"]),
    ("INA12345 registered", "malformed_reg_nos", ["INA12345"]),
    ("call +91 99999-00001", "phones", ["9999900001"]),
    ("call 099999 00001", "phones", ["9999900001"]),
    ("wa.me/919999900001", "phones", ["9999900001"]),
    ("pay demo.ia@validhdfc", "upi_ids", ["demo.ia@validhdfc"]),
    ("pay 9999900001@ybl", "upi_ids", ["9999900001@ybl"]),
    ("mail a@firm.example", "emails", ["a@firm.example"]),
    ("mail a@firm.example", "upi_ids", []),
    ("join https://t.me/demo_tips", "handles", ["telegram:demo_tips"]),
    ("instagram.com/demo.trader", "handles", ["instagram:demo.trader"]),
    ("telegram pe @demo_tips", "handles", ["telegram:demo_tips"]),
    ("visit WWW.Demo-Trade.com/join now", "domains", ["demo-trade.com"]),
    ("https://alpari.com@evil.example/x", "domains", ["evil.example"]),
    ("https://t.me/demo_tips", "domains", []),
    ("५ lakh, call ९९९९९००००१", "phones", ["9999900001"]),
    ("𝗜𝗡𝗔𝟵𝟵𝟵𝟵𝟵𝟵𝟬𝟬𝟭", "reg_nos", ["INA999999001"]),
    ("INA9999\u200b99001", "reg_nos", ["INA999999001"]),
    ("Rs 9999900001234 crore", "phones", []),
])
def test_extract(text, field, expected):
    assert getattr(extract(text), field) == expected

@pytest.mark.parametrize("text,percent,multiplier,period", [
    ("5% daily profit", 5, None, "day"),
    ("har mahine 20% return", 20, None, "month"),
    ("roz ka 3 percent", 3, None, "day"),
    ("12% p.a.", 12, None, "year"),
    ("paisa double in 1 month", None, 2, "month"),
    ("10x returns", None, 10, None),
])
def test_return_claims(text, percent, multiplier, period):
    c = extract(text).return_claims[0]
    assert (c.percent, c.multiplier, c.period) == (percent, multiplier, period)

def test_mask_pii():
    out = mask_pii("Call +91 99999 00001, a@firm.example, 9999900001@ybl, wa.me/919999900001")
    assert not re.search(r"\d{5}", out) and "@" not in out


@pytest.mark.parametrize("text,field,expected", [
    ("alpari.com.evil.com", "domains", ["alpari.com.evil.com"]),
    ("alpari.com.evil.example", "domains", []),        # never the decoy prefix
    ("form bharo: demo-trade.in.", "domains", ["demo-trade.in"]),
    ("022-99990000 par call", "phones", ["2299990000"]),
    ("9999900001 9999977777", "phones", ["9999900001", "9999977777"]),
    ("double check kar lena", "return_claims", []),
])
def test_extract_edges(text, field, expected):
    assert getattr(extract(text), field) == expected


def test_reg_no_is_not_also_a_phone_or_malformed():
    ex = extract("SEBI INA999999001")
    assert (ex.phones, ex.malformed_reg_nos) == ([], [])


@pytest.mark.parametrize("number", ["+44 7700 900123", "022 9999 0000", "9999 0000"])
def test_mask_pii_other_number_shapes(number):
    assert not re.search(r"\d{3}", mask_pii(f"call {number} abhi"))


def test_mask_pii_keeps_public_reg_no():
    assert "INA999999001" in mask_pii("SEBI INA999999001 call 9999900001")
