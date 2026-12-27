"""SHA-256 deduplicated CSV, OFX/QFX, text-PDF, and receipt parser for metafin."""

import csv
import datetime
import decimal
import hashlib
import io
import pathlib
import re
import sys
import typing

_COMMON_LIB = (
    pathlib.Path(__file__).resolve().parents[5] / "core" / "lib" / "python"
)
if str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.core import pdf  # PdfDocumentReader

_DATE_PATTERNS = ("%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%d-%b-%Y", "%m-%d-%Y")
_OFX_BLOCK_RE = re.compile(r"\x3cSTMTTRN\x3e(.*?)(?:\x3c/STMTTRN\x3e|(?=\x3cSTMTTRN\x3e)|\Z)", re.I | re.S)
_OFX_FIELD_RE = re.compile(r"\x3c([A-Z0-9_]+)\x3e([^\x3c\r\n]+)", re.I)
_PDF_LINE_RE = re.compile(
    r"^\s*(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})\s+(.+?)\s+([-(]?\$?\d[\d,]*\.\d{2}\)?)\s*$"
)
_WS_RE = re.compile(r"\s+")


class StatementParser:
    """Parses CSV, OFX/QFX, and text-PDF statements plus OCR receipt payloads."""

    def __init__(
        self,
        pdf_reader_fn: typing.Optional[typing.Callable[[bytes], typing.Sequence[str]]] = None,
        receipt_extractor: typing.Optional[
            typing.Callable[[typing.Any], typing.Mapping[str, typing.Any]]
        ] = None,
    ) -> None:
        """Bind optional PDF text reader and multimodal/OCR receipt extractor seams."""
        self._pdf_reader_fn = pdf_reader_fn or self._defaultPdfTextPages
        self._receipt_extractor = receipt_extractor

    @staticmethod
    def _defaultPdfTextPages(pdf_bytes: bytes) -> typing.List[str]:
        """Extract per-page merged text strings via pdf.PdfDocumentReader."""
        reader = pdf.PdfDocumentReader(pdf_bytes)
        pages: typing.List[str] = []
        for idx in range(1, reader.page_count() + 1):
            layout = reader.extract_page_layout(idx)
            lines = [
                str(item.get("text", "")).strip()
                for item in layout.get("text_lines", [])
                if str(item.get("text", "")).strip()
            ]
            pages.append("\n".join(lines))
        return pages

    @staticmethod
    def computeSha256(data: bytes | str) -> str:
        """Compute lowercase 64-hex SHA-256 digest for raw bytes or UTF-8 text."""
        raw = data.encode("utf-8") if isinstance(data, str) else bytes(data)
        return hashlib.sha256(raw).hexdigest()

    @staticmethod
    def parseAmountCents(raw: typing.Any) -> int:
        """Parse exact decimal currency text or integer string into signed cents."""
        if isinstance(raw, bool) or raw is None:
            raise ValueError(f"Invalid monetary value: {raw!r}")
        if isinstance(raw, float):
            raise ValueError("Binary float amounts are forbidden; pass string or int cents.")
        text = str(raw).strip()
        if not text:
            raise ValueError("Empty monetary string.")
        neg_parens = text.startswith("(") and text.endswith(")")
        if neg_parens:
            text = text[1:-1].strip()
        cleaned = text.replace("$", "").replace(",", "").replace(" ", "")
        if cleaned.upper().endswith(("CAD", "USD")):
            cleaned = cleaned[:-3].strip()
        try:
            dec = decimal.Decimal(cleaned)
        except decimal.InvalidOperation as exc:
            raise ValueError(f"Malformed monetary amount: {raw!r}") from exc
        if not dec.is_finite():
            raise ValueError(f"Non-finite monetary amount: {raw!r}")
        scaled = dec * decimal.Decimal(100)
        if scaled != scaled.to_integral_value():
            raise ValueError(f"Sub-cent precision requires explicit rounding rule: {raw!r}")
        cents = int(scaled)
        return -abs(cents) if neg_parens else cents

    @staticmethod
    def parseDateIso(raw: str) -> str:
        """Normalize ISO, North American, or OFX DTPOSTED date string to YYYY-MM-DD."""
        token = str(raw or "").strip()
        if not token:
            raise ValueError("Empty transaction date.")
        digits_head = re.match(r"^(\d{8})(?:\d|\.|\[|$)", token)
        if digits_head:
            dt = datetime.datetime.strptime(digits_head.group(1), "%Y%m%d").date()
            return dt.isoformat()
        head10 = token[:10].strip()
        for fmt in _DATE_PATTERNS:
            for cand in (token, head10):
                try:
                    return datetime.datetime.strptime(cand, fmt).date().isoformat()
                except ValueError:
                    continue
        raise ValueError(f"Unsupported transaction date format: {raw!r}")

    @classmethod
    def _buildTxRecord(
        cls,
        account_id: str,
        currency: str,
        date_iso: str,
        amount_cents: int,
        description: str,
        ref_id: str,
        source_name: str,
        source_sha256: str,
        parser_kind: str,
    ) -> typing.Dict[str, typing.Any]:
        """Construct a canonical integer-cent transaction record with SHA-256 tx_id."""
        acct = str(account_id or "default").strip()
        curr = str(currency or "CAD").strip().upper()
        if curr not in ("CAD", "USD"):
            raise ValueError(f"Unsupported currency {curr!r}; expected CAD or USD.")
        desc = _WS_RE.sub(" ", str(description or "").strip()) or "UNKNOWN"
        ref = str(ref_id or "").strip()
        key_material = f"{acct}|{curr}|{date_iso}|{amount_cents}|{desc.upper()}|{ref}"
        tx_id = cls.computeSha256(key_material)[:32]
        return {
            "tx_id": tx_id,
            "account_id": acct,
            "currency": curr,
            "date": date_iso,
            "amount_cents": amount_cents,
            "description": desc,
            "merchant": desc,
            "ref_id": ref,
            "source_name": source_name,
            "source_sha256": source_sha256,
            "parser_kind": parser_kind,
        }

    @classmethod
    def _resolveCsvRowCents(cls, norm_row: typing.Mapping[str, str]) -> int:
        """Extract signed integer cents from signed amount or split debit/credit columns."""
        for key in ("amount", "transaction amount", "amt", "value"):
            val = norm_row.get(key, "").strip()
            if val:
                return cls.parseAmountCents(val)
        debit_raw = (
            norm_row.get("debit", "").strip()
            or norm_row.get("withdrawal", "").strip()
            or norm_row.get("outflow", "").strip()
        )
        credit_raw = (
            norm_row.get("credit", "").strip()
            or norm_row.get("deposit", "").strip()
            or norm_row.get("inflow", "").strip()
        )
        if not debit_raw and not credit_raw:
            raise ValueError(f"CSV row missing amount or debit/credit value: {dict(norm_row)!r}")
        debit_cents = abs(cls.parseAmountCents(debit_raw)) if debit_raw else 0
        credit_cents = abs(cls.parseAmountCents(credit_raw)) if credit_raw else 0
        return credit_cents - debit_cents

    def parseCsv(
        self,
        content: str | bytes,
        account_id: str = "checking",
        currency: str = "CAD",
        source_name: str = "statement.csv",
        seen_ids: typing.Optional[typing.Set[str]] = None,
    ) -> typing.Dict[str, typing.Any]:
        """Parse bank or credit-card CSV text into deduplicated integer-cent records."""
        raw_bytes = content.encode("utf-8") if isinstance(content, str) else bytes(content)
        src_sha = self.computeSha256(raw_bytes)
        text = raw_bytes.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        seen = seen_ids if seen_ids is not None else set()
        txs: typing.List[typing.Dict[str, typing.Any]] = []
        dups = 0
        for row in reader:
            norm = {str(k or "").strip().lower(): str(v or "").strip() for k, v in row.items()}
            if not any(norm.values()):
                continue
            date_raw = (
                norm.get("date")
                or norm.get("posting date")
                or norm.get("transaction date")
                or ""
            )
            desc_raw = (
                norm.get("description")
                or norm.get("merchant")
                or norm.get("payee")
                or norm.get("memo")
                or "UNKNOWN"
            )
            ref_raw = norm.get("id") or norm.get("fitid") or norm.get("reference") or ""
            row_curr = norm.get("currency") or currency
            cents = self._resolveCsvRowCents(norm)
            rec = self._buildTxRecord(
                account_id=account_id,
                currency=row_curr,
                date_iso=self.parseDateIso(date_raw),
                amount_cents=cents,
                description=desc_raw,
                ref_id=ref_raw,
                source_name=source_name,
                source_sha256=src_sha,
                parser_kind="csv",
            )
            if rec["tx_id"] in seen:
                dups += 1
                continue
            seen.add(rec["tx_id"])
            txs.append(rec)
        return {
            "format": "csv",
            "source_name": source_name,
            "source_sha256": src_sha,
            "needs_ocr": False,
            "transactions": txs,
            "duplicates_skipped": dups,
            "warnings": [],
        }

    def parseOfx(
        self,
        content: str | bytes,
        account_id: str = "",
        currency: str = "",
        source_name: str = "statement.ofx",
        seen_ids: typing.Optional[typing.Set[str]] = None,
    ) -> typing.Dict[str, typing.Any]:
        """Parse OFX 1.x SGML or OFX/QFX 2.x XML STMTTRN blocks into canonical records."""
        raw_bytes = content.encode("utf-8") if isinstance(content, str) else bytes(content)
        src_sha = self.computeSha256(raw_bytes)
        text = raw_bytes.decode("utf-8-sig", errors="replace")
        header_fields = {k.upper(): v.strip() for k, v in _OFX_FIELD_RE.findall(text[:4096])}
        acct = account_id or header_fields.get("ACCTID") or "ofx_account"
        curr = (currency or header_fields.get("CURDEF") or "CAD").upper()
        seen = seen_ids if seen_ids is not None else set()
        txs: typing.List[typing.Dict[str, typing.Any]] = []
        dups = 0
        for match in _OFX_BLOCK_RE.finditer(text):
            block = match.group(1)
            fields = {k.upper(): v.strip() for k, v in _OFX_FIELD_RE.findall(block)}
            if "TRNAMT" not in fields or "DTPOSTED" not in fields:
                continue
            name_part = fields.get("NAME", "")
            memo_part = fields.get("MEMO", "")
            desc = f"{name_part} {memo_part}".strip() if memo_part and memo_part != name_part else (name_part or memo_part or "OFX TX")
            rec = self._buildTxRecord(
                account_id=acct,
                currency=curr,
                date_iso=self.parseDateIso(fields["DTPOSTED"]),
                amount_cents=self.parseAmountCents(fields["TRNAMT"]),
                description=desc,
                ref_id=fields.get("FITID", ""),
                source_name=source_name,
                source_sha256=src_sha,
                parser_kind="ofx",
            )
            if rec["tx_id"] in seen:
                dups += 1
                continue
            seen.add(rec["tx_id"])
            txs.append(rec)
        return {
            "format": "ofx",
            "source_name": source_name,
            "source_sha256": src_sha,
            "needs_ocr": False,
            "transactions": txs,
            "duplicates_skipped": dups,
            "warnings": [],
        }

    def parsePdfText(
        self,
        pages_text: typing.Sequence[str],
        account_id: str = "statement_pdf",
        currency: str = "CAD",
        source_name: str = "statement.pdf",
        source_sha256: str = "",
        seen_ids: typing.Optional[typing.Set[str]] = None,
    ) -> typing.Dict[str, typing.Any]:
        """Parse extracted PDF page text lines or flag needs_ocr on blank image scans."""
        joined = "\n".join(str(p or "") for p in pages_text)
        eff_sha = source_sha256 or self.computeSha256(joined)
        if not joined.strip():
            return {
                "format": "pdf",
                "source_name": source_name,
                "source_sha256": eff_sha,
                "needs_ocr": True,
                "transactions": [],
                "duplicates_skipped": 0,
                "warnings": ["Zero extractable text in PDF statement; OCR required."],
            }
        seen = seen_ids if seen_ids is not None else set()
        txs: typing.List[typing.Dict[str, typing.Any]] = []
        dups = 0
        for raw_line in joined.splitlines():
            m = _PDF_LINE_RE.match(raw_line)
            if not m:
                continue
            rec = self._buildTxRecord(
                account_id=account_id,
                currency=currency,
                date_iso=self.parseDateIso(m.group(1)),
                amount_cents=self.parseAmountCents(m.group(3)),
                description=m.group(2),
                ref_id="",
                source_name=source_name,
                source_sha256=eff_sha,
                parser_kind="pdf",
            )
            if rec["tx_id"] in seen:
                dups += 1
                continue
            seen.add(rec["tx_id"])
            txs.append(rec)
        return {
            "format": "pdf",
            "source_name": source_name,
            "source_sha256": eff_sha,
            "needs_ocr": False,
            "transactions": txs,
            "duplicates_skipped": dups,
            "warnings": [],
        }

    def parsePdfBytes(
        self,
        pdf_bytes: bytes,
        account_id: str = "statement_pdf",
        currency: str = "CAD",
        source_name: str = "statement.pdf",
        seen_ids: typing.Optional[typing.Set[str]] = None,
    ) -> typing.Dict[str, typing.Any]:
        """Extract PDF pages via reader seam and parse transactions with SHA-256 digest."""
        src_sha = self.computeSha256(pdf_bytes)
        pages = self._pdf_reader_fn(pdf_bytes)
        return self.parsePdfText(
            pages_text=pages,
            account_id=account_id,
            currency=currency,
            source_name=source_name,
            source_sha256=src_sha,
            seen_ids=seen_ids,
        )

    def parseFile(
        self,
        file_path: str | pathlib.Path,
        account_id: str = "default",
        currency: str = "CAD",
        seen_ids: typing.Optional[typing.Set[str]] = None,
    ) -> typing.Dict[str, typing.Any]:
        """Dispatch .csv, .ofx/.qfx, or .pdf statement file into canonical records."""
        path = pathlib.Path(file_path).expanduser().resolve()
        raw = path.read_bytes()
        ext = path.suffix.lower()
        if ext == ".csv":
            return self.parseCsv(raw, account_id=account_id, currency=currency, source_name=path.name, seen_ids=seen_ids)
        if ext in (".ofx", ".qfx"):
            return self.parseOfx(raw, account_id=account_id, currency=currency, source_name=path.name, seen_ids=seen_ids)
        if ext == ".pdf":
            return self.parsePdfBytes(raw, account_id=account_id, currency=currency, source_name=path.name, seen_ids=seen_ids)
        raise ValueError(f"Unsupported statement file extension {ext!r} for {path.name}")

    def extractReceipt(
        self,
        payload: typing.Any,
        default_currency: str = "CAD",
        source_name: str = "receipt",
    ) -> typing.Dict[str, typing.Any]:
        """Normalize a structured or extractor-derived receipt with integer-cent checks."""
        if isinstance(payload, typing.Mapping):
            raw_obj: typing.Mapping[str, typing.Any] = payload
            src_sha = str(raw_obj.get("receipt_sha256") or self.computeSha256(repr(sorted(raw_obj.items()))))
        else:
            if self._receipt_extractor is None:
                raise ValueError("Raw receipt input requires an injected receipt_extractor seam.")
            src_bytes = (
                pathlib.Path(payload).read_bytes()
                if isinstance(payload, pathlib.Path)
                else (payload.encode("utf-8") if isinstance(payload, str) else bytes(payload))
            )
            src_sha = self.computeSha256(src_bytes)
            raw_obj = self._receipt_extractor(payload)
        curr = str(raw_obj.get("currency") or default_currency).strip().upper()
        if curr not in ("CAD", "USD"):
            raise ValueError(f"Unsupported receipt currency: {curr!r}")
        date_iso = self.parseDateIso(str(raw_obj.get("date") or ""))
        merchant = _WS_RE.sub(" ", str(raw_obj.get("merchant") or "").strip()) or "UNKNOWN MERCHANT"
        sub_cents = self._toReceiptCents(raw_obj, "subtotal_cents", "subtotal")
        tax_cents = self._toReceiptCents(raw_obj, "tax_cents", "tax", default=0)
        tip_cents = self._toReceiptCents(raw_obj, "tip_cents", "tip", default=0)
        tot_cents = self._toReceiptCents(raw_obj, "total_cents", "total")
        if sub_cents + tax_cents + tip_cents != tot_cents:
            raise ValueError(
                f"Receipt cent mismatch: subtotal({sub_cents}) + tax({tax_cents}) + tip({tip_cents}) != total({tot_cents})"
            )
        items_out: typing.List[typing.Dict[str, typing.Any]] = []
        items_sum = 0
        for item in raw_obj.get("items") or ():
            item_cents = self._toReceiptCents(item, "amount_cents", "amount")
            items_sum += item_cents
            items_out.append(
                {
                    "description": _WS_RE.sub(" ", str(item.get("description") or "Item").strip()),
                    "amount_cents": item_cents,
                    "category_hint": str(item.get("category_hint") or "").strip(),
                }
            )
        if items_out and items_sum != sub_cents:
            raise ValueError(f"Receipt line items ({items_sum}) do not sum to subtotal ({sub_cents}).")
        return {
            "receipt_sha256": src_sha,
            "source_name": source_name,
            "merchant": merchant,
            "date": date_iso,
            "currency": curr,
            "subtotal_cents": sub_cents,
            "tax_cents": tax_cents,
            "tip_cents": tip_cents,
            "total_cents": tot_cents,
            "items": items_out,
        }

    @classmethod
    def _toReceiptCents(
        cls,
        mapping: typing.Mapping[str, typing.Any],
        cents_key: str,
        dec_key: str,
        default: typing.Optional[int] = None,
    ) -> int:
        """Read integer *_cents key directly or parse decimal string field into cents."""
        if cents_key in mapping and mapping[cents_key] is not None:
            val = mapping[cents_key]
            if isinstance(val, (bool, float)):
                raise ValueError(f"Invalid integer cents in {cents_key}: {val!r}")
            return int(val)
        if dec_key in mapping and mapping[dec_key] is not None:
            return cls.parseAmountCents(mapping[dec_key])
        if default is not None:
            return default
        raise ValueError(f"Missing required receipt amount field {cents_key!r} / {dec_key!r}")
