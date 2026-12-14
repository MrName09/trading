"""F1 + F3 – reguli de extragere (fără rețea)."""

import pytest

from src.ingest import extract as X
from src.ingest.edgar import extract_document_text
from tests.conftest import FIX

META = {"accession": "0000000000-26-000001", "form": "8-K", "filed_date": "2026-12-10", "items": ["1.01"],
        "company_name": "Alpha Corp", "ticker": "ALP", "url_index": "https://www.sec.gov/x-index.htm"}


def draft(text, **meta):
    return X.build_draft(text, {**META, **meta})


def prth_text():
    raw = (FIX / "prth_defm14a.txt").read_text()
    docs = X.select_documents(X.split_documents(raw), "DEFM14A", ["EX-99"])
    return " ".join(extract_document_text(b) for _, b in docs)


def test_prth_defm14a_full_case():
    d = draft(prth_text(), form="DEFM14A", company_name="Priority Technology Holdings, Inc.", ticker="PRTH")
    assert d["offer_price_cash"]["value"] == 8.05 and d["offer_price_cash"]["confidence"] == "mare"
    assert d["consideration_type"]["value"] == "cash"
    assert d["proposed_close_date"]["value"] == "2027-06-30"
    assert d["closing_period"]["value"] == "first half of 2027"
    assert d["announced_date"]["value"] == "2026-09-21"
    assert "Thomas Priore" in d["acquirer_name"]["value"]
    assert "Searchlight Capital" in d["financing"]["value"]
    for f in ("offer_price_cash", "proposed_close_date", "announced_date"):
        assert d[f]["verify"] is True and d[f]["url"] and 0 < len(d[f]["snippet"]) <= 200
    assert "8.05" in d["offer_price_cash"]["snippet"]
    b = d["proposal_block"]
    assert set(b) == {"id", "target_ticker", "target_name", "acquirer_name", "offer_price_cash", "expected_dividends",
                      "downside_price", "announced_date", "expected_close_date", "status", "filing_url", "notes"}
    assert b["offer_price_cash"] == 8.05 and b["expected_close_date"] == "2027-06-30" and b["status"] == "pending"
    assert "DE VERIFICAT" in b["notes"]
    ms = {m["type"]: m for m in d["milestones"]}
    assert ms["shareholder_meeting"]["date"] == "2027-01-13"
    assert ms["outside_date"]["date"] == "2027-12-18"
    # capcanele din document NU sunt luate drept ofertă: intervalul propunerii, prețurile de închidere, taxa
    assert d["offer_price_cash"]["note"] is None


def test_8k_with_press_release_exhibit():
    raw = """<SEC-HEADER>x</SEC-HEADER><DOCUMENT><TYPE>8-K<TEXT><p>Item 1.01 Entry into a Material Definitive
    Agreement. On December 9, 2026, Alpha Corp entered into an Agreement and Plan of Merger.</p></TEXT></DOCUMENT>
    <DOCUMENT><TYPE>EX-2.1<TEXT>long merger agreement $99.00 per share in cash</TEXT></DOCUMENT>
    <DOCUMENT><TYPE>EX-99.1<TEXT><p>NEW YORK, Dec. 10, 2026 /PRNewswire/ -- Alpha Corp (NYSE: ALP) today announced
    it has entered into a definitive agreement to be acquired by Beta Partners for $27.50 per share in cash.
    Alpha stockholders will receive $27.50 per share in cash. The transaction is expected to close in the second
    quarter of 2027.</p></TEXT></DOCUMENT>"""
    docs = X.select_documents(X.split_documents(raw), "8-K", ["EX-99"])
    assert [t for t, _ in docs] == ["8-K", "EX-99.1"]          # Exhibit 2.1 (contractul) nu e citit
    d = draft(" ".join(extract_document_text(b) for _, b in docs))
    assert d["offer_price_cash"]["value"] == 27.5 and d["offer_price_cash"]["confidence"] == "mare"
    assert d["announced_date"]["value"] == "2026-12-10"
    assert d["proposed_close_date"]["value"] == "2027-06-30"
    assert d["acquirer_name"]["value"] == "Beta Partners"


def test_stock_deal_has_no_block():
    d = draft("Each share will be converted into the right to receive 0.5 shares of Parent common stock "
              "for each share (the “Exchange Ratio”).")
    assert d["consideration_type"]["value"] == "stock" and d["proposal_block"] is None
    assert "exclusă" in d["excluded_reason"]


def test_mixed_cash_and_stock():
    d = draft("Each share will be converted into the right to receive $10.00 per share in cash and 0.25 shares of "
              "Parent common stock for each share held, based on the exchange ratio.")
    assert d["consideration_type"]["value"] == "mixed" and d["proposal_block"] is None


def test_election_with_proration():
    d = draft("Stockholders may elect to receive either $20.00 per share in cash or 1.1 shares of Parent common "
              "stock per share, subject to proration.")
    assert d["consideration_type"]["value"] == "mixed" and "election" in d["flags"]


def test_cvr_is_cash_with_warning():
    d = draft("Holders will receive $12.00 per share in cash, without interest, plus one contingent value right "
              "(CVR) per share. Each share will be converted into the right to receive $12.00 per share in cash.")
    assert d["consideration_type"]["value"] == "cash" and "cvr" in d["flags"]
    assert d["proposal_block"]["offer_price_cash"] == 12.0
    assert any("CVR" in v for v in d["verify_list"])


def test_up_to_range_and_foreign_currency_leave_null():
    up = draft("The buyer will pay up to $15.00 per share in cash depending on milestones.")
    assert up["offer_price_cash"]["value"] is None and "up_to" in up["flags"]
    rng = draft("The Board received a non-binding proposal for $6.00 – $6.15 per share in cash.")
    assert rng["offer_price_cash"]["value"] is None
    eur = draft("Shareholders will receive €25.00 per share in cash.")
    assert eur["offer_price_cash"]["value"] is None and "foreign_currency" in eur["flags"]


def test_multiple_classes_flag():
    d = draft("Each share of Class A common stock and Class B common stock will be converted into the right to "
              "receive $30.00 per share in cash. Holders will receive $30.00 per share in cash.")
    assert d["offer_price_cash"]["value"] == 30.0 and "multiple_classes" in d["flags"]


def test_conflicting_values_low_confidence_null():
    d = draft("Holders will receive $10.00 per share in cash. Holders will receive $11.00 per share in cash.")
    assert d["offer_price_cash"]["value"] is None and d["offer_price_cash"]["confidence"] == "mic"
    assert "nesigură" in d["offer_price_cash"]["note"]


def test_nothing_found():
    d = draft("Quarterly report with revenue growth and no transaction.")
    assert d["offer_price_cash"]["value"] is None and d["consideration_type"]["value"] == "unknown"
    assert d["proposal_block"] is None and d["milestones"] == []


@pytest.mark.parametrize("sentence,expected,conf", [
    ("The merger is expected to close in the second half of 2027.", "2027-12-31", "mare"),
    ("The transaction is expected to be completed in the fourth quarter of 2026.", "2026-12-31", "mare"),
    ("We currently expect the deal to close in Q3 2027.", "2027-09-30", "mare"),
    ("The transaction is expected to close in early 2027.", "2027-06-30", "mediu"),
    ("Closing is expected by the end of 2026, subject to approvals.", "2026-12-31", "mediu"),
    ("The parties expect the merger to close in December 2026.", "2026-12-31", "mare"),
    ("The merger is expected to close in the first half of fiscal 2027.", "2027-06-30", "mic"),
    ("The transaction is expected to close in 2027.", "2027-12-31", "mic"),
])
def test_closing_periods_conservative(sentence, expected, conf):
    period, proposed = X.extract_closing(sentence)
    assert proposed["value"] == expected and proposed["confidence"] == conf
    assert period["value"] and period["value"] in sentence


def test_closing_without_period_is_null():
    _, proposed = X.extract_closing("The merger is expected to close as soon as practicable.")
    assert proposed["value"] is None


def test_milestones_hsr_second_request_tender_outside():
    text = ("The waiting period under the HSR Act with respect to the Merger expired at 11:59 p.m. Eastern Time on "
            "November 30, 2026. On October 1, 2026, the Company received a request for additional information "
            "(a “second request”) from the FTC. The Offer will expire at one minute after 11:59 p.m., New York City "
            "time, on January 15, 2027, unless extended. The agreement may be terminated if the Merger has not been "
            "consummated on or before 5:00 p.m., New York City time, on June 30, 2027, which may be extended to "
            "September 30, 2027 if regulatory approvals are pending.")
    ms = {}
    for m in X.extract_milestones(text, "https://x"):
        ms.setdefault(m["type"], []).append(m)
    assert ms["hsr_expiry"][0]["date"] == "2026-11-30" and ms["hsr_expiry"][0]["confidence"] == "mare"
    assert ms["second_request"][0]["date"] == "2026-10-01"
    assert ms["tender_expiry"][0]["date"] == "2027-01-15"
    assert [m["date"] for m in ms["outside_date"]] == ["2027-06-30", "2027-09-30"]
    assert all(m["verify"] and m["url"] == "https://x" and len(m["snippet"]) <= 200 for v in ms.values() for m in v)


def test_second_request_without_date_is_low_confidence():
    ms = X.extract_milestones("The FTC could issue a second request, which would delay closing.")
    assert ms[0]["type"] == "second_request" and ms[0]["date"] is None and ms[0]["confidence"] == "mic"


def test_parse_date_variants():
    assert X.parse_date("Sept. 21, 2026") == "2026-09-21"
    assert X.parse_date("on January 13 2027") == "2027-01-13"
    assert X.parse_date("February 30, 2027") is None
