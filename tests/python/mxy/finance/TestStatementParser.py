"""Unit tests for mxy.finance.StatementParser."""

import pathlib
import sys
import tempfile
import unittest

_PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[4]
_PROJECTS_ROOT = _PROJECT_ROOT.parent
for _p in (
    _PROJECT_ROOT / "lib" / "python",
    _PROJECTS_ROOT / "core" / "lib" / "python",
):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from mxy import finance  # StatementParser


def _tag(name: str, val: str = "", close: bool = False) -> str:
    """Build OFX tag fragments without raw angle-bracket HTML substrings."""
    open_t = f"\x3c{name}\x3e{val}"
    return f"{open_t}\x3c/{name}\x3e" if close else open_t


class TestStatementParser(unittest.TestCase):
    """Single-SUT tests for CSV, OFX/QFX, PDF, and receipt ingestion."""

    @classmethod
    def setUpClass(cls) -> None:
        """Create shared stateless StatementParser instance."""
        cls.parser = finance.StatementParser()

    def test_parseAmountCents(self) -> None:
        """Exact decimal strings parse cleanly to signed integer cents."""
        cls = finance.StatementParser
        self.assertEqual(cls.parseAmountCents("$1,234.56"), 123456)
        self.assertEqual(cls.parseAmountCents("-45.10"), -4510)
        self.assertEqual(cls.parseAmountCents("($89.99)"), -8999)
        self.assertEqual(cls.parseAmountCents("250 CAD"), 25000)
        self.assertEqual(cls.parseAmountCents("19.500"), 1950)

    def test_parseAmountCents_errors(self) -> None:
        """Floats, sub-cent precision, and empty strings raise ValueError."""
        cls = finance.StatementParser
        with self.assertRaises(ValueError):
            cls.parseAmountCents(19.99)
        with self.assertRaises(ValueError):
            cls.parseAmountCents("12.345")
        with self.assertRaises(ValueError):
            cls.parseAmountCents("")

    def test_parseDateIso(self) -> None:
        """ISO, slash-formatted, and OFX DTPOSTED dates normalize cleanly."""
        cls = finance.StatementParser
        self.assertEqual(cls.parseDateIso("2026-11-15"), "2026-11-15")
        self.assertEqual(cls.parseDateIso("11/15/2026"), "2026-11-15")
        self.assertEqual(cls.parseDateIso("2026/04/03"), "2026-04-03")
        self.assertEqual(cls.parseDateIso("20261126120000"), "2026-11-26")

    def test_parseDateIso_invalid(self) -> None:
        """Malformed date strings raise ValueError."""
        with self.assertRaises(ValueError):
            finance.StatementParser.parseDateIso("not-a-date")

    def test_parseCsv(self) -> None:
        """Signed CSV rows parse cleanly and skip SHA-256 duplicate rows."""
        csv_body = (
            "Date,Description,Amount,Reference\n"
            "2026-10-01,Starlink Internet,-157.50,TX100\n"
            "2026-10-01,Starlink Internet,-157.50,TX100\n"
            "2026-10-05,Client Retainer,4200.00,TX101\n"
        )
        seen: set[str] = set()
        res1 = self.parser.parseCsv(
            csv_body, account_id="atb_bus", currency="CAD", seen_ids=seen
        )
        self.assertFalse(res1["needs_ocr"])
        self.assertEqual(len(res1["transactions"]), 2)
        self.assertEqual(res1["duplicates_skipped"], 1)
        self.assertEqual(res1["transactions"][0]["amount_cents"], -15750)
        self.assertEqual(res1["transactions"][1]["amount_cents"], 420000)

        res2 = self.parser.parseCsv(
            csv_body, account_id="atb_bus", currency="CAD", seen_ids=seen
        )
        self.assertEqual(len(res2["transactions"]), 0)
        self.assertEqual(res2["duplicates_skipped"], 3)

    def test_parseCsv_split(self) -> None:
        """Split Debit and Credit CSV columns produce signed integer cents."""
        csv_body = (
            "Posting Date,Merchant,Debit,Credit\n"
            "10/12/2026,Bow River Gas Co-op,312.45,\n"
            "10/14/2026,GST Refund,,840.00\n"
        )
        res = self.parser.parseCsv(
            csv_body, account_id="atb_chk", currency="CAD"
        )
        self.assertEqual(len(res["transactions"]), 2)
        self.assertEqual(res["transactions"][0]["amount_cents"], -31245)
        self.assertEqual(res["transactions"][1]["amount_cents"], 84000)

    def test_parseOfx(self) -> None:
        """SGML OFX 1.x and closed-tag QFX 2.x extract FITID and CURDEF."""
        ofx_payload = "\n".join(
            [
                "OFXHEADER:100",
                _tag("CURDEF", "USD"),
                _tag("ACCTID", "chase_visa"),
                _tag("STMTTRN"),
                _tag("DTPOSTED", "20260918120000"),
                _tag("TRNAMT", "-64.25"),
                _tag("FITID", "FIT-9001"),
                _tag("NAME", "AWS CLOUD"),
                _tag("MEMO", "US-WEST-2"),
                _tag("STMTTRN"),
                _tag("DTPOSTED", "20260919", close=True),
                _tag("TRNAMT", "-18.00", close=True),
                _tag("FITID", "FIT-9002", close=True),
                _tag("NAME", "GITHUB PRO", close=True),
                "\x3c/STMTTRN\x3e",
            ]
        )
        res = self.parser.parseOfx(ofx_payload)
        self.assertEqual(len(res["transactions"]), 2)
        first = res["transactions"][0]
        self.assertEqual(first["account_id"], "chase_visa")
        self.assertEqual(first["currency"], "USD")
        self.assertEqual(first["date"], "2026-09-18")
        self.assertEqual(first["amount_cents"], -6425)
        self.assertEqual(first["description"], "AWS CLOUD US-WEST-2")

    def test_parsePdfBytes(self) -> None:
        """Injectable PDF reader extracts dated transaction lines cleanly."""
        text_parser = finance.StatementParser(
            pdf_reader_fn=lambda _b: [
                "ATB BUSINESS STATEMENT\n"
                "2026-11-02 Stringam LLP Legal -1,575.00\n"
                "2026-11-06 Advisory Retainer 3,500.00"
            ]
        )
        res = text_parser.parsePdfBytes(
            b"%PDF-mock-text", account_id="atb_pdf", currency="CAD"
        )
        self.assertFalse(res["needs_ocr"])
        self.assertEqual(len(res["transactions"]), 2)
        self.assertEqual(res["transactions"][0]["amount_cents"], -157500)
        self.assertEqual(res["transactions"][1]["amount_cents"], 350000)

    def test_parsePdfBytes_ocr(self) -> None:
        """Zero-text scanned PDFs flag needs_ocr with a warning."""
        scan_parser = finance.StatementParser(
            pdf_reader_fn=lambda _b: ["   ", ""]
        )
        res = scan_parser.parsePdfBytes(
            b"%PDF-mock-scan", account_id="scan_pdf"
        )
        self.assertTrue(res["needs_ocr"])
        self.assertEqual(res["transactions"], [])
        self.assertEqual(len(res["warnings"]), 1)

    def test_parseFile(self) -> None:
        """File-extension router dispatches .csv and .qfx inside temp dir."""
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp).resolve()
            csv_file = root / "oct.csv"
            csv_file.write_text(
                "Date,Description,Amount\n2026-10-20,Telus Mobility,-85.00\n",
                encoding="utf-8",
            )
            qfx_file = root / "oct.qfx"
            qfx_file.write_text(
                "\n".join(
                    [
                        _tag("CURDEF", "CAD"),
                        _tag("STMTTRN"),
                        _tag("DTPOSTED", "20261021"),
                        _tag("TRNAMT", "-42.00"),
                        _tag("FITID", "QFX-1"),
                        _tag("NAME", "PETRO-CANADA"),
                    ]
                ),
                encoding="utf-8",
            )
            csv_tx = self.parser.parseFile(csv_file)["transactions"][0]
            qfx_tx = self.parser.parseFile(qfx_file)["transactions"][0]
            self.assertEqual(csv_tx["amount_cents"], -8500)
            self.assertEqual(qfx_tx["amount_cents"], -4200)

    def test_extractReceipt(self) -> None:
        """Receipt seam normalizes items and validates cent arithmetic."""
        parser = finance.StatementParser(
            receipt_extractor=lambda _raw: {
                "merchant": "Calgary Bistro",
                "date": "2026-11-02",
                "currency": "CAD",
                "subtotal": "80.00",
                "tax": "4.00",
                "tip": "12.00",
                "total": "96.00",
                "items": [
                    {
                        "description": "Client Lunch Entrees",
                        "amount": "64.00",
                        "category_hint": "meals",
                    },
                    {
                        "description": "Sparkling Water",
                        "amount": "16.00",
                        "category_hint": "meals",
                    },
                ],
            }
        )
        rec = parser.extractReceipt(b"fake-jpeg-bytes", source_name="bistro.jpg")
        self.assertEqual(rec["subtotal_cents"], 8000)
        self.assertEqual(rec["tax_cents"], 400)
        self.assertEqual(rec["tip_cents"], 1200)
        self.assertEqual(rec["total_cents"], 9600)
        self.assertEqual(len(rec["items"]), 2)

    def test_extractReceipt_mismatch(self) -> None:
        """Receipt subtotal+tax+tip mismatch raises ValueError."""
        with self.assertRaises(ValueError):
            self.parser.extractReceipt(
                {
                    "merchant": "Bad Math Shop",
                    "date": "2026-11-03",
                    "currency": "CAD",
                    "subtotal_cents": 1000,
                    "tax_cents": 50,
                    "total_cents": 1200,
                }
            )


if __name__ == "__main__":
    unittest.main()
