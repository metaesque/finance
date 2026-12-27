"""Deterministic merchant/regex + LLM fallback categorizer with human overrides."""

import json
import pathlib
import re
import sys
import typing

_COMMON_LIB = (
    pathlib.Path(__file__).resolve().parents[5] / "core" / "lib" / "python"
)
if str(_COMMON_LIB) not in sys.path:
    sys.path.insert(0, str(_COMMON_LIB))

from mxy.core import workspace  # AtomicFileWriter
from .Paths import Paths

_STRIP_TAIL_DIGITS_RE = re.compile(r"(?:\s+#?\d{3,}|\s+\*[A-Z0-9]+)+$", re.I)
_WS_RE = re.compile(r"\s+")

_CATEGORY_TAXONOMY: typing.Dict[str, typing.Dict[str, typing.Any]] = {
    "business_revenue": {
        "account": "Income:Business:Revenue",
        "kind": "income",
        "entity": "smb",
        "cra_line": "8000",
        "gifi_code": "8000",
        "irs_line": "1",
        "deductible_bps": 10000,
    },
    "salary_income": {
        "account": "Income:Personal:Salary",
        "kind": "income",
        "entity": "personal",
        "cra_line": "",
        "gifi_code": "",
        "irs_line": "",
        "deductible_bps": 10000,
    },
    "investment_income": {
        "account": "Income:Personal:Investment",
        "kind": "income",
        "entity": "personal",
        "cra_line": "",
        "gifi_code": "",
        "irs_line": "",
        "deductible_bps": 10000,
    },
    "advertising": {
        "account": "Expenses:Business:Advertising",
        "kind": "expense",
        "entity": "smb",
        "cra_line": "8521",
        "gifi_code": "8520",
        "irs_line": "8",
        "deductible_bps": 10000,
    },
    "meals_entertainment": {
        "account": "Expenses:Business:Meals",
        "kind": "expense",
        "entity": "smb",
        "cra_line": "8523",
        "gifi_code": "8523",
        "irs_line": "24b",
        "deductible_bps": 5000,
    },
    "insurance": {
        "account": "Expenses:Business:Insurance",
        "kind": "expense",
        "entity": "smb",
        "cra_line": "8690",
        "gifi_code": "8690",
        "irs_line": "15",
        "deductible_bps": 10000,
    },
    "bank_charges": {
        "account": "Expenses:Business:BankCharges",
        "kind": "expense",
        "entity": "smb",
        "cra_line": "8710",
        "gifi_code": "8710",
        "irs_line": "16b",
        "deductible_bps": 10000,
    },
    "licenses_taxes": {
        "account": "Expenses:Business:Licenses",
        "kind": "expense",
        "entity": "smb",
        "cra_line": "8760",
        "gifi_code": "8760",
        "irs_line": "23",
        "deductible_bps": 10000,
    },
    "office_supplies": {
        "account": "Expenses:Business:Office",
        "kind": "expense",
        "entity": "smb",
        "cra_line": "8810",
        "gifi_code": "8810",
        "irs_line": "18",
        "deductible_bps": 10000,
    },
    "software_cloud": {
        "account": "Expenses:Business:Software",
        "kind": "expense",
        "entity": "smb",
        "cra_line": "8810",
        "gifi_code": "8811",
        "irs_line": "27a",
        "deductible_bps": 10000,
    },
    "professional_fees": {
        "account": "Expenses:Business:ProfessionalFees",
        "kind": "expense",
        "entity": "smb",
        "cra_line": "8860",
        "gifi_code": "8860",
        "irs_line": "17",
        "deductible_bps": 10000,
    },
    "rent": {
        "account": "Expenses:Business:Rent",
        "kind": "expense",
        "entity": "smb",
        "cra_line": "8910",
        "gifi_code": "8911",
        "irs_line": "20b",
        "deductible_bps": 10000,
    },
    "travel": {
        "account": "Expenses:Business:Travel",
        "kind": "expense",
        "entity": "smb",
        "cra_line": "9200",
        "gifi_code": "9200",
        "irs_line": "24a",
        "deductible_bps": 10000,
    },
    "utilities": {
        "account": "Expenses:Business:Utilities",
        "kind": "expense",
        "entity": "smb",
        "cra_line": "9220",
        "gifi_code": "9220",
        "irs_line": "25",
        "deductible_bps": 10000,
    },
    "telecom_internet": {
        "account": "Expenses:Business:Telecom",
        "kind": "expense",
        "entity": "smb",
        "cra_line": "9225",
        "gifi_code": "9225",
        "irs_line": "25",
        "deductible_bps": 10000,
    },
    "motor_vehicle": {
        "account": "Expenses:Business:Vehicle",
        "kind": "expense",
        "entity": "smb",
        "cra_line": "9281",
        "gifi_code": "9281",
        "irs_line": "9",
        "deductible_bps": 10000,
    },
    "personal_living": {
        "account": "Expenses:Personal:Living",
        "kind": "expense",
        "entity": "personal",
        "cra_line": "",
        "gifi_code": "",
        "irs_line": "",
        "deductible_bps": 0,
    },
    "owner_transfer": {
        "account": "Transfers:InterAccount",
        "kind": "transfer",
        "entity": "personal",
        "cra_line": "",
        "gifi_code": "",
        "irs_line": "",
        "deductible_bps": 0,
    },
    "uncategorized_income": {
        "account": "Income:Uncategorized",
        "kind": "income",
        "entity": "smb",
        "cra_line": "8000",
        "gifi_code": "8000",
        "irs_line": "1",
        "deductible_bps": 10000,
    },
    "uncategorized_expense": {
        "account": "Expenses:Uncategorized",
        "kind": "expense",
        "entity": "smb",
        "cra_line": "9270",
        "gifi_code": "9270",
        "irs_line": "27a",
        "deductible_bps": 10000,
    },
}

_DEFAULT_RULES: typing.Tuple[typing.Dict[str, typing.Any], ...] = (
    {"id": "transfer_cc", "priority": 10, "direction": "any", "pattern": r"\b(E-TRANSFER SELF|CREDIT CARD PAYMENT|AUTOPAY PAYMENT|INTER-ACCOUNT TRANSFER)\b", "category": "owner_transfer", "confidence": 0.98},
    {"id": "rev_client", "priority": 20, "direction": "inflow", "pattern": r"\b(RETAINER|CONSULTING|ADVISORY|STRIPE PAYOUT|INVOICE)\b", "category": "business_revenue", "confidence": 0.95},
    {"id": "rev_payroll", "priority": 25, "direction": "inflow", "pattern": r"\b(PAYROLL|SALARY|DIRECT DEPOSIT)\b", "category": "salary_income", "confidence": 0.94},
    {"id": "rev_div", "priority": 28, "direction": "inflow", "pattern": r"\b(DIVIDEND|INTEREST PAID|DISTRIBUTION)\b", "category": "investment_income", "confidence": 0.92},
    {"id": "prof_legal_acct", "priority": 30, "direction": "outflow", "pattern": r"\b(STRINGAM|MNP LLP|DELOITTE|LAW FIRM|CPA|LEGAL|ACCOUNTING)\b", "category": "professional_fees", "confidence": 0.96},
    {"id": "telecom_isp", "priority": 35, "direction": "outflow", "pattern": r"\b(STARLINK|TELUS|ROGERS|BELL CANADA|SHAW|VERIZON|AT&T|GOOGLE FI)\b", "category": "telecom_internet", "confidence": 0.95},
    {"id": "cloud_saas", "priority": 40, "direction": "outflow", "pattern": r"\b(AWS|AMAZON WEB SERVICES|GOOGLE CLOUD|GCP|GITHUB|OPENAI|ANTHROPIC|CLOUDFLARE|COURSERA)\b", "category": "software_cloud", "confidence": 0.95},
    {"id": "advertising_pr", "priority": 45, "direction": "outflow", "pattern": r"\b(BROOKLINE PR|ADFARM|GOOGLE ADS|LINKEDIN ADS|META ADS)\b", "category": "advertising", "confidence": 0.93},
    {"id": "utilities_gas", "priority": 50, "direction": "outflow", "pattern": r"\b(BOW RIVER GAS|ENMAX|EPCOR|DIRECT ENERGY|FORTIS|ATCO)\b", "category": "utilities", "confidence": 0.94},
    {"id": "vehicle_fuel", "priority": 55, "direction": "outflow", "pattern": r"\b(PETRO-CANADA|SHELL|ESSO|CHEVRON|CO-OP GAS|FORD SERVICE|KAL TIRE)\b", "category": "motor_vehicle", "confidence": 0.91},
    {"id": "travel_air_hotel", "priority": 60, "direction": "outflow", "pattern": r"\b(WESTJET|AIR CANADA|UNITED AIRLINES|DELTA AIR|MARRIOTT|HILTON|AIRBNB|STATE PARK)\b", "category": "travel", "confidence": 0.92},
    {"id": "meals_bistro", "priority": 65, "direction": "outflow", "pattern": r"\b(BISTRO|RESTAURANT|CAFE|GRILL|STEAKHOUSE|DINER|SUSHI)\b", "category": "meals_entertainment", "confidence": 0.88},
    {"id": "bank_fees", "priority": 70, "direction": "outflow", "pattern": r"\b(MONTHLY ACCOUNT FEE|WIRE FEE|SERVICE CHARGE|FX FEE|OVERDRAFT INTEREST)\b", "category": "bank_charges", "confidence": 0.95},
    {"id": "gov_licenses", "priority": 75, "direction": "outflow", "pattern": r"\b(ALBERTA REGISTRY|CORPORATE REGISTRY|BUSINESS LICENCE|ANNUAL RETURN)\b", "category": "licenses_taxes", "confidence": 0.93},
    {"id": "ins_policy", "priority": 80, "direction": "outflow", "pattern": r"\b(INTACT INSURANCE|WAWANESA|STATE FARM|COMMERCIAL INSURANCE)\b", "category": "insurance", "confidence": 0.93},
    {"id": "office_store", "priority": 85, "direction": "outflow", "pattern": r"\b(STAPLES|OFFICE DEPOT|ULINE|FEDEX|UPS STORE|CANADA POST)\b", "category": "office_supplies", "confidence": 0.90},
    {"id": "rent_lease", "priority": 90, "direction": "outflow", "pattern": r"\b(COMMERCIAL RENT|OFFICE LEASE|COWORKING|STORAGE RENT)\b", "category": "rent", "confidence": 0.92},
    {"id": "personal_grocery", "priority": 95, "direction": "outflow", "pattern": r"\b(SAFEWAY|SAVE-ON-FOODS|SUPERSTORE|TRADER JOE|WHOLE FOODS|PHARMACY)\b", "category": "personal_living", "confidence": 0.90},
)


class CategoryEngine:
    """Classifies statement transactions via human locks, regex rules, and LLM seam."""

    def __init__(
        self,
        paths: typing.Optional[Paths] = None,
        overrides_path: typing.Optional[str | pathlib.Path] = None,
        extra_rules: typing.Optional[typing.Sequence[typing.Mapping[str, typing.Any]]] = None,
        llm_classifier: typing.Optional[
            typing.Callable[[typing.Mapping[str, typing.Any]], typing.Optional[typing.Mapping[str, typing.Any]]]
        ] = None,
        min_confidence: float = 0.75,
    ) -> None:
        """Bind Paths, override store, compiled regex rules, and optional LLM seam."""
        self.paths: Paths = paths or Paths()
        self.overrides_path: pathlib.Path = (
            pathlib.Path(overrides_path).expanduser().resolve()
            if overrides_path is not None
            else self.paths.overridesPath()
        )
        self._llm_classifier = llm_classifier
        self.min_confidence: float = float(min_confidence)
        self._rules: typing.List[typing.Dict[str, typing.Any]] = []
        for spec in list(_DEFAULT_RULES) + list(extra_rules or ()):
            self.addRule(spec)

    @staticmethod
    def normalizeMerchant(raw: str) -> str:
        """Canonicalize merchant text for stable merchant-level human overrides."""
        cleaned = _WS_RE.sub(" ", str(raw or "").strip()).upper()
        cleaned = _STRIP_TAIL_DIGITS_RE.sub("", cleaned).strip()
        return cleaned

    @staticmethod
    def categorySpec(category: str) -> typing.Dict[str, typing.Any]:
        """Return canonical account and tax-line metadata for a category slug."""
        slug = str(category or "").strip().lower()
        if slug not in _CATEGORY_TAXONOMY:
            raise ValueError(f"Unknown metafin category slug: {category!r}")
        return dict(_CATEGORY_TAXONOMY[slug], category=slug)

    @staticmethod
    def listCategories() -> typing.List[str]:
        """Return sorted canonical category slugs supported by CategoryEngine."""
        return sorted(_CATEGORY_TAXONOMY.keys())

    def addRule(self, spec: typing.Mapping[str, typing.Any]) -> None:
        """Compile and insert a priority-ordered deterministic regex rule."""
        cat = str(spec.get("category") or "").strip().lower()
        self.categorySpec(cat)
        direction = str(spec.get("direction") or "any").strip().lower()
        if direction not in ("any", "inflow", "outflow"):
            raise ValueError(f"Invalid rule direction {direction!r}")
        compiled = {
            "id": str(spec.get("id") or f"rule_{len(self._rules) + 1}").strip(),
            "priority": int(spec.get("priority", 100)),
            "direction": direction,
            "pattern": str(spec["pattern"]),
            "regex": re.compile(str(spec["pattern"]), re.I),
            "category": cat,
            "entity": str(spec.get("entity") or "").strip(),
            "confidence": float(spec.get("confidence", 0.90)),
        }
        self._rules.append(compiled)
        self._rules.sort(key=lambda r: (r["priority"], r["id"]))

    def loadOverrides(self) -> typing.Dict[str, typing.Dict[str, typing.Dict[str, typing.Any]]]:
        """Load human-locked tx_id and normalized-merchant override dictionaries."""
        if not self.overrides_path.is_file():
            return {"tx": {}, "merchant": {}}
        raw = json.loads(self.overrides_path.read_text(encoding="utf-8"))
        return {
            "tx": {str(k): dict(v) for k, v in (raw.get("tx") or {}).items()},
            "merchant": {str(k): dict(v) for k, v in (raw.get("merchant") or {}).items()},
        }

    def _saveOverrides(self, data: typing.Mapping[str, typing.Any]) -> None:
        """Atomically persist human category override locks to overrides_path."""
        workspace.AtomicFileWriter.write_json_atomic(
            self.overrides_path, data, indent=2, sort_keys=True
        )

    def setTxOverride(
        self,
        tx_id: str,
        category: str,
        entity: str = "",
        note: str = "",
    ) -> typing.Dict[str, typing.Any]:
        """Lock a specific transaction SHA-256 ID to a human-verified category."""
        key = str(tx_id or "").strip()
        if not key:
            raise ValueError("tx_id is required for transaction override.")
        spec = self.categorySpec(category)
        data = self.loadOverrides()
        rec = {
            "category": spec["category"],
            "entity": str(entity or spec["entity"]).strip(),
            "note": str(note or "").strip(),
            "locked": True,
        }
        data["tx"][key] = rec
        self._saveOverrides(data)
        return self._formatDecision(spec, source="human", confidence=1.0, rule_id=f"tx:{key}", entity=rec["entity"], locked=True)

    def setMerchantOverride(
        self,
        merchant: str,
        category: str,
        entity: str = "",
        note: str = "",
    ) -> typing.Dict[str, typing.Any]:
        """Lock a normalized merchant string to a human-verified category."""
        norm_m = self.normalizeMerchant(merchant)
        if not norm_m:
            raise ValueError("Merchant name is required for merchant override.")
        spec = self.categorySpec(category)
        data = self.loadOverrides()
        rec = {
            "category": spec["category"],
            "entity": str(entity or spec["entity"]).strip(),
            "note": str(note or "").strip(),
            "locked": True,
        }
        data["merchant"][norm_m] = rec
        self._saveOverrides(data)
        return self._formatDecision(spec, source="human", confidence=1.0, rule_id=f"merchant:{norm_m}", entity=rec["entity"], locked=True)

    def clearOverride(self, tx_id: str = "", merchant: str = "") -> bool:
        """Remove a human lock by tx_id or merchant; return True if mutated."""
        data = self.loadOverrides()
        changed = False
        if tx_id and tx_id in data["tx"]:
            del data["tx"][tx_id]
            changed = True
        norm_m = self.normalizeMerchant(merchant) if merchant else ""
        if norm_m and norm_m in data["merchant"]:
            del data["merchant"][norm_m]
            changed = True
        if changed:
            self._saveOverrides(data)
        return changed

    @staticmethod
    def _formatDecision(
        spec: typing.Mapping[str, typing.Any],
        source: str,
        confidence: float,
        rule_id: str,
        entity: str = "",
        locked: bool = False,
    ) -> typing.Dict[str, typing.Any]:
        """Assemble normalized classification decision with statutory tax metadata."""
        return {
            "category": spec["category"],
            "account": spec["account"],
            "kind": spec["kind"],
            "entity": entity or spec["entity"],
            "cra_line": spec["cra_line"],
            "gifi_code": spec["gifi_code"],
            "irs_line": spec["irs_line"],
            "deductible_bps": int(spec["deductible_bps"]),
            "source": source,
            "confidence": round(float(confidence), 4),
            "rule_id": rule_id,
            "locked": bool(locked),
        }

    def _matchRules(
        self,
        text: str,
        signed_cents: int,
    ) -> typing.Optional[typing.Dict[str, typing.Any]]:
        """Return highest-priority matching deterministic rule decision, if any."""
        tx_dir = "inflow" if signed_cents > 0 else "outflow"
        for rule in self._rules:
            if rule["direction"] not in ("any", tx_dir):
                continue
            if rule["regex"].search(text):
                spec = self.categorySpec(rule["category"])
                return self._formatDecision(
                    spec,
                    source="rule",
                    confidence=rule["confidence"],
                    rule_id=rule["id"],
                    entity=rule["entity"] or spec["entity"],
                    locked=False,
                )
        return None

    def classifyTx(
        self,
        tx: typing.Mapping[str, typing.Any],
        overrides: typing.Optional[typing.Mapping[str, typing.Any]] = None,
    ) -> typing.Dict[str, typing.Any]:
        """Classify one transaction honoring human lock > regex rule > LLM seam."""
        ov = overrides if overrides is not None else self.loadOverrides()
        tx_id = str(tx.get("tx_id") or "").strip()
        if tx_id and tx_id in ov.get("tx", {}):
            hit = ov["tx"][tx_id]
            spec = self.categorySpec(hit["category"])
            return self._formatDecision(spec, "human", 1.0, f"tx:{tx_id}", hit.get("entity", ""), True)

        merch_raw = str(tx.get("merchant") or tx.get("description") or "")
        norm_m = self.normalizeMerchant(merch_raw)
        if norm_m and norm_m in ov.get("merchant", {}):
            hit = ov["merchant"][norm_m]
            spec = self.categorySpec(hit["category"])
            return self._formatDecision(spec, "human", 1.0, f"merchant:{norm_m}", hit.get("entity", ""), True)

        signed_cents = int(tx.get("amount_cents") or 0)
        haystack = f"{tx.get('description', '')} {merch_raw}".strip()
        rule_hit = self._matchRules(haystack, signed_cents)
        if rule_hit is not None and rule_hit["confidence"] >= self.min_confidence:
            return rule_hit

        if self._llm_classifier is not None:
            llm_out = self._llm_classifier(tx)
            if llm_out and llm_out.get("category") in _CATEGORY_TAXONOMY:
                spec = self.categorySpec(str(llm_out["category"]))
                llm_conf = float(llm_out.get("confidence", 0.70))
                if rule_hit is None or llm_conf >= rule_hit["confidence"]:
                    return self._formatDecision(
                        spec,
                        source="llm",
                        confidence=llm_conf,
                        rule_id=str(llm_out.get("rule_id") or "llm_fallback"),
                        entity=str(llm_out.get("entity") or spec["entity"]),
                        locked=False,
                    )

        if rule_hit is not None:
            return rule_hit
        fallback_cat = "uncategorized_income" if signed_cents > 0 else "uncategorized_expense"
        spec = self.categorySpec(fallback_cat)
        return self._formatDecision(spec, source="fallback", confidence=0.0, rule_id="none", locked=False)

    def classifyBatch(
        self,
        txs: typing.Sequence[typing.Mapping[str, typing.Any]],
    ) -> typing.List[typing.Dict[str, typing.Any]]:
        """Classify a batch of transactions while loading overrides.json only once."""
        ov = self.loadOverrides()
        return [self.classifyTx(tx, overrides=ov) for tx in txs]
