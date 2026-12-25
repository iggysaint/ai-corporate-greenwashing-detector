"""Evidence Evaluation & Consistency Verification Service.

Responsible for evaluating extracted sustainability claims against retrieved SEC
10-K evidence records using a deterministic, rule-based engine. No paid or external
AI service is used: every evaluation runs locally and is free and reproducible.

All evaluations are objective, analytical research assessments grounded strictly in
supplied filing disclosures. This service does NOT make legal accusations of fraud or
greenwashing.
"""

from datetime import datetime, timezone
import hashlib
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from app.models.claim import Claim, ClaimCategoryGroup, ClaimType
from app.models.company import Company
from app.models.evaluation import (
    AssessmentCategory,
    ClaimEvaluation,
    CompanyEvaluationResponse,
    EvaluationConfidence,
    EvaluationMode,
    EvaluationSummary,
    EvidenceReference,
    SingleClaimEvaluationResponse,
)
from app.models.evidence import ClaimEvidenceResult, Evidence, EvidenceRelationship
from app.models.filing import SECFiling
from app.services.claims_service import ClaimsService, get_claims_service
from app.services.document_service import DocumentService, get_document_service
from app.services.evidence_service import EvidenceService, get_evidence_service
from app.services.sec_service import SECService, get_sec_service, normalize_and_validate_ticker
from app.utils.cache import BoundedCache
from app.utils.config import Settings, get_settings
from app.utils.exceptions import (
    ClaimNotFoundError,
    EvaluationNotFoundError,
    FilingNotFoundError,
)
from app.utils.text import AUDITOR_WORDING, DISCLAIMER, LEGAL_NOTICE, POINTER, is_heading, is_table_or_index

logger = logging.getLogger(__name__)


# Patterns indicating non-sustainability claims (ordinary legal proceedings, dividends, accounting)
NON_SUSTAINABILITY_PATTERNS: List[Tuple[re.Pattern, str]] = [
    # Litigation defense / legal proceedings
    (
        re.compile(
            r"\b(?:substantial\s+defenses|vigorously\s+defend|injunction|legal\s+proceedings|antitrust|district\s+court|lawsuit|litigation|court\s+of\s+appeals)\b",
            re.I,
        ),
        "litigation_defense",
    ),
    # Financial / Capital allocation / Dividends
    (
        re.compile(
            r"\b(?:dividends?|repurchase\s+of\s+shares|share\s+repurchase|capital\s+return|capital\s+allocation)\b",
            re.I,
        ),
        "capital_allocation",
    ),
    # Financial accounting / software capitalization / revenue recognition / tax disputes
    (
        re.compile(
            r"\b(?:asu\s+\d+|capitalization\s+of\s+software|software\s+costs|performance\s+obligation|sales\s+price|revenue\s+allocated|net\s+sales|tax\s+opinions|state\s+aid)\b",
            re.I,
        ),
        "financial_accounting",
    ),
    # Pay plans, share awards and hiring conditions
    (
        re.compile(
            r"\b(?:stock-based|share-based|equity\s+awards?|restricted\s+stock|rsus?|vest(?:s|ed|ing)?|stock\s+options?|"
            r"performance\s+share|bonus(?:es)?|pension|severance|competitive\s+market\s+for)\b",
            re.I,
        ),
        "compensation_or_hiring",
    ),
    # Information security, which is reported in its own section and isn't an ESG claim here
    (re.compile(r"\b(?:cyber\s?-?\s?ecurity|cybersecurity|cyber|malware|ransomware|data\s+breach(?:es)?)\b", re.I), "cybersecurity"),
    # Accounting and trading results that only mention staff, sustainability or inclusion in passing
    (
        re.compile(
            r"\b(?:(?:operating|membership|other)\s+income|operating\s+expenses?|staff\s+costs?|interest\s+(?:earned|income)|(?:as\s+a|to|the)\s+going\s+concern|ifrs\s+\d+|"
            r"(?:personnel|staff|employee)\s+expenses?|termination\s+benefits|staff[-\s]level\s+agreement|global\s+electricity\s+(?:production|generation)|"
            r"(?:reduction|increase|drop|decline)\s+(?:of|in)\s+(?:crops?|yields?|output)|"
            r"customer\s+credit\s+risk|(?:sustainability|sustainable)(?:\s+and\s+\w+)?\s+of\s+(?:the\s+|our\s+|its\s+)?(?:product|growth|earnings|profit|debt|revenue)|"
            r"debt\s+sustainability|value\s+added\s+by|(?:gold|leach)\s+recovery|by\s+20[2-5]\d\s+scenario|/bbl|\b(?:iea|nze)\b|oil\s+demand|\bfvoci\b|segment\s+(?:analysis|reporting)|capital\s+adequacy|"
            r"entitled\s+to\s+purchase\s+shares|minimum\s+of\s+\w+\s+years\s+of\s+service|constructive\s+control\s+environment|"
            r"inclusion\s+(?:into|in\s+the\s+(?:current|mine|resource)))",
            re.I,
        ),
        "accounting_or_trading",
    ),
    (AUDITOR_WORDING, "auditor_wording"),
    (DISCLAIMER, "disclaimer_or_forecast"),
    (LEGAL_NOTICE, "legal_notice"),
    # Thanks, welcomes and descriptions of a person
    (
        re.compile(
            r"\b(?:i|we)\s+(?:would\s+(?:also\s+)?like\s+to\s+|wish\s+to\s+|also\s+)?(?:thank|congratulate|express|extend)\b|"
            r"\bto\s+(?:thank|congratulate)\b|\bit\s+is\s+(?:both\s+)?an?\s+(?:great\s+)?(?:privilege|pleasure|honou?r)\b|"
            r"\b(?:his|her)\s+(?:career|personal|dedication|passion|expertise|leadership)\b|\bhas\s+been\s+the\s+(?:president|chairman|chairperson|director)\s+of\b|"
            r"\b(?:he|she)\b(?!\s+(?:added|said|noted|explained))|\b(?:is|are|was|were)\s+proud\s+of\s+(?:what|the\s+commitment)\b",
            re.I,
        ),
        "thanks_or_biography",
    ),
    # Awards say what someone else thought, not what was done
    (
        re.compile(
            r"\b(?:received|receiving|won|winning|earned|earning|awarded|honou?red|emerged|conferred)\b.{0,120}\b(?:awards?|accolades?|recognitions?|prize)\b|"
            r"\b(?:awards?|accolades?)\b.{0,80}\b(?:received|won|underscore|reflect|recogni[sz]e)",
            re.I,
        ),
        "award",
    ),
    # What a committee's job is, rather than what was done
    (
        re.compile(
            r"^(?:degree\s+of|reviewing|review\s+(?:the|arrangements|of)|monitoring\s+the)\b|\b(?:is|are|was)\s+responsible\s+for\s+(?:monitoring|overseeing|reviewing|assessing)\b",
            re.I,
        ),
        "committee_duties",
    ),
    # Warnings and conditions: "If we fail to...", "may not always comply", "violations occur"
    (
        re.compile(
            r"^(?:if|unless|although|while|however,?\s+if|failure\s+to)\b|\b(?:may|might|could)\s+(?:not|fail|be\s+unable|harm|adversely|result)\b|"
            r"\bability\s+to\b.*\b(?:is|are)\s+(?:dependent|contingent|subject)\s+(?:up)?(?:on|to)\b|"
            r"\bfail(?:s|ed|ure)?\s+to\b|\bviolations?\s+(?:occur|may)\b|\bnot\s+had\s+a\s+material\b",
            re.I,
        ),
        "warning_or_condition",
    ),
]


class LLMService:
    """Service for evaluating claim-evidence consistency with the deterministic rule-based engine."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        sec_service: Optional[SECService] = None,
        doc_service: Optional[DocumentService] = None,
        claims_service: Optional[ClaimsService] = None,
        evidence_service: Optional[EvidenceService] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.sec_service = sec_service or get_sec_service()
        self.doc_service = doc_service or get_document_service()
        self.claims_service = claims_service or get_claims_service()
        self.evidence_service = evidence_service or get_evidence_service()

        # In-memory evaluation cache keyed by filing accession number: accession -> (summary, evaluations)
        self._evaluation_cache: Dict[str, Tuple[EvaluationSummary, List[ClaimEvaluation]]] = BoundedCache(32)

    def close(self) -> None:
        """No-op: kept for context-manager compatibility (this service holds no network client)."""

    def __enter__(self) -> "LLMService":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    def clear_cache(self) -> None:
        """Clear the in-memory evaluation cache."""
        self._evaluation_cache.clear()

    @property
    def active_provider_mode(self) -> str:
        """Return the active provider mode. Always 'rule_based': no paid AI provider is used."""
        return EvaluationMode.RULE_BASED.value

    @staticmethod
    def is_sustainability_claim(claim: Claim) -> Tuple[bool, Optional[str]]:
        """Verify whether an extracted claim is genuinely sustainability/ESG-related.

        Returns (True, None) if valid, or (False, reason) if it represents
        ordinary legal proceedings, dividend policy, routine financial accounting,
        or non-ESG disclosures.
        """
        if is_table_or_index(claim.claim_text):
            return False, "table_or_index"
        if is_heading(claim.claim_text):
            return False, "heading"
        if POINTER.search(re.sub(r"\([^)]*\)", " ", claim.claim_text)):
            return False, "pointer"
        for pattern, reason in NON_SUSTAINABILITY_PATTERNS:
            if pattern.search(claim.claim_text):
                return False, reason

        # Verify category group is a recognized ESG pillar
        if claim.category_group not in (
            ClaimCategoryGroup.ENVIRONMENTAL,
            ClaimCategoryGroup.SOCIAL,
            ClaimCategoryGroup.GOVERNANCE,
            ClaimCategoryGroup.ENVIRONMENTAL.value,
            ClaimCategoryGroup.SOCIAL.value,
            ClaimCategoryGroup.GOVERNANCE.value,
        ):
            return False, "non_esg_category_group"

        return True, None

    # ─────────────────────────────────────────────────────────
    # ID Generation & Citation Validation
    # ─────────────────────────────────────────────────────────

    @staticmethod
    def generate_evaluation_id(claim_id: str, mode: str) -> str:
        """Generate a deterministic, traceable evaluation ID."""
        digest = hashlib.sha256(f"{claim_id}_{mode}".encode("utf-8")).hexdigest()[:12]
        return f"eval_{digest}"

    # ─────────────────────────────────────────────────────────
    # Deterministic Rule-Based Fallback Synthesizer
    # ─────────────────────────────────────────────────────────

    def evaluate_claim_rule_based(
        self,
        claim: Claim,
        evidence_list: List[Evidence],
    ) -> ClaimEvaluation:
        """Perform a conservative, deterministic rule-based evaluation of a claim.

        Explicitly marked with evaluation_mode='rule_based'. Adheres to conservative
        principles:
        - INSUFFICIENT_EVIDENCE when no relevant evidence was found.
        - UNSUBSTANTIATED when context exists but affirmative proof/metrics are absent.
        - PARTIALLY_SUPPORTED when material caveats or conditions exist.
        - INCONSISTENT when conflicting data exists.
        - SUPPORTED only when unhedged corroboration is found.
        """
        eval_id = self.generate_evaluation_id(claim.claim_id, EvaluationMode.RULE_BASED.value)

        # 1. Zero evidence found -> INSUFFICIENT_EVIDENCE
        if not evidence_list:
            return ClaimEvaluation(
                evaluation_id=eval_id,
                claim_id=claim.claim_id,
                company_ticker=claim.company_ticker,
                company_name=claim.company_name,
                claim_text=claim.claim_text,
                claim_type=claim.claim_type,
                category=claim.category,
                category_group=claim.category_group,
                claim_section_id=claim.section_id,
                assessment=AssessmentCategory.INSUFFICIENT_EVIDENCE,
                confidence=EvaluationConfidence.HIGH,
                reasoning=(
                    "[Rule-Based Evaluation] No relevant evidence passages were identified in the document "
                    "to substantiate or evaluate this claim."
                ),
                caveats=["No matching passage found in the document."],
                referenced_evidence=[],
                evaluation_mode=EvaluationMode.RULE_BASED,
                model_name=None,
            )

        evidence_map = {e.evidence_id: e for e in evidence_list}

        # 2. Contradictory evidence detected -> INCONSISTENT
        contradictory_items = [e for e in evidence_list if e.relationship == EvidenceRelationship.CONTRADICTORY.value]
        if contradictory_items:
            top_contra = contradictory_items[0]
            ref = EvidenceReference(
                evidence_id=top_contra.evidence_id,
                section_id=top_contra.section_id,
                relevance_score=top_contra.relevance_score,
                relationship=top_contra.relationship,
                quote=top_contra.evidence_text[:500],
            )
            return ClaimEvaluation(
                evaluation_id=eval_id,
                claim_id=claim.claim_id,
                company_ticker=claim.company_ticker,
                company_name=claim.company_name,
                claim_text=claim.claim_text,
                claim_type=claim.claim_type,
                category=claim.category,
                category_group=claim.category_group,
                claim_section_id=claim.section_id,
                assessment=AssessmentCategory.INCONSISTENT,
                confidence=EvaluationConfidence.HIGH,
                reasoning=(
                    f"[Rule-Based Evaluation] The document reports conflicting data regarding this claim "
                    f"in section {top_contra.section_title}. The figures or statements do not match."
                ),
                caveats=["Conflicting disclosure identified in the document."],
                referenced_evidence=[ref],
                evaluation_mode=EvaluationMode.RULE_BASED,
                model_name=None,
            )

        supporting_items = [e for e in evidence_list if e.relationship == EvidenceRelationship.SUPPORTING.value]
        qualifying_items = [e for e in evidence_list if e.relationship == EvidenceRelationship.QUALIFYING.value]
        contextual_items = [e for e in evidence_list if e.relationship == EvidenceRelationship.CONTEXTUAL.value]

        cat_str = claim.category.replace("_", " ")

        # 3. Claims claiming realization of past achievement or current performance
        if claim.claim_type in (ClaimType.ACHIEVEMENT.value, ClaimType.CURRENT_STATE.value):
            if supporting_items:
                top_sup = supporting_items[0]
                refs = [
                    EvidenceReference(
                        evidence_id=e.evidence_id,
                        section_id=e.section_id,
                        relevance_score=e.relevance_score,
                        relationship=e.relationship,
                        quote=e.evidence_text[:500],
                    )
                    for e in supporting_items[:2]
                ]

                if qualifying_items:
                    caveat_text = qualifying_items[0].evidence_text[:180]
                    return ClaimEvaluation(
                        evaluation_id=eval_id,
                        claim_id=claim.claim_id,
                        company_ticker=claim.company_ticker,
                        company_name=claim.company_name,
                        claim_text=claim.claim_text,
                        claim_type=claim.claim_type,
                        category=claim.category,
                        category_group=claim.category_group,
                        claim_section_id=claim.section_id,
                        assessment=AssessmentCategory.PARTIALLY_SUPPORTED,
                        confidence=EvaluationConfidence.MEDIUM,
                        reasoning=(
                            f"[Rule-Based Evaluation] The document corroborates the reported {cat_str} achievement "
                            f"in {top_sup.section_title}, but accompanying disclosures specify operational qualifications, scope limitations, or caveats."
                        ),
                        caveats=[f"Document specifies scope qualification: {caveat_text}"],
                        referenced_evidence=refs,
                        evaluation_mode=EvaluationMode.RULE_BASED,
                        model_name=None,
                    )
                else:
                    return ClaimEvaluation(
                        evaluation_id=eval_id,
                        claim_id=claim.claim_id,
                        company_ticker=claim.company_ticker,
                        company_name=claim.company_name,
                        claim_text=claim.claim_text,
                        claim_type=claim.claim_type,
                        category=claim.category,
                        category_group=claim.category_group,
                        claim_section_id=claim.section_id,
                        assessment=AssessmentCategory.SUPPORTED,
                        confidence=EvaluationConfidence.HIGH if top_sup.relevance_score >= 0.50 else EvaluationConfidence.MEDIUM,
                        reasoning=(
                            f"[Rule-Based Evaluation] The reported {cat_str} achievement is corroborated by affirmative disclosures "
                            f"and quantitative or performance data in {top_sup.section_title}."
                        ),
                        caveats=[],
                        referenced_evidence=refs,
                        evaluation_mode=EvaluationMode.RULE_BASED,
                        model_name=None,
                    )
            else:
                # No supporting achievement evidence exists, only forward-looking targets or general context
                # Rule: Target language cannot prove an achievement -> UNSUBSTANTIATED
                refs = [
                    EvidenceReference(
                        evidence_id=e.evidence_id,
                        section_id=e.section_id,
                        relevance_score=e.relevance_score,
                        relationship=e.relationship,
                        quote=e.evidence_text[:500],
                    )
                    for e in (contextual_items or qualifying_items)[:1]
                ]
                return ClaimEvaluation(
                    evaluation_id=eval_id,
                    claim_id=claim.claim_id,
                    company_ticker=claim.company_ticker,
                    company_name=claim.company_name,
                    claim_text=claim.claim_text,
                    claim_type=claim.claim_type,
                    category=claim.category,
                    category_group=claim.category_group,
                    claim_section_id=claim.section_id,
                    assessment=AssessmentCategory.UNSUBSTANTIATED,
                    confidence=EvaluationConfidence.HIGH,
                    reasoning=(
                        f"[Rule-Based Evaluation] The document mentions {cat_str} elsewhere, but no other passage was found "
                        f"that confirms this result with a matching figure or a completed milestone."
                    ),
                    caveats=[f"No other passage was found that confirms this {cat_str} result."],
                    referenced_evidence=refs,
                    evaluation_mode=EvaluationMode.RULE_BASED,
                    model_name=None,
                )

        # 4. Target claims (forward-looking commitments)
        if claim.claim_type == ClaimType.TARGET.value:
            if supporting_items:
                top_sup = supporting_items[0]
                refs = [
                    EvidenceReference(
                        evidence_id=e.evidence_id,
                        section_id=e.section_id,
                        relevance_score=e.relevance_score,
                        relationship=e.relationship,
                        quote=e.evidence_text[:500],
                    )
                    for e in supporting_items[:2]
                ]

                if qualifying_items:
                    caveat_text = qualifying_items[0].evidence_text[:180]
                    return ClaimEvaluation(
                        evaluation_id=eval_id,
                        claim_id=claim.claim_id,
                        company_ticker=claim.company_ticker,
                        company_name=claim.company_name,
                        claim_text=claim.claim_text,
                        claim_type=claim.claim_type,
                        category=claim.category,
                        category_group=claim.category_group,
                        claim_section_id=claim.section_id,
                        assessment=AssessmentCategory.PARTIALLY_SUPPORTED,
                        confidence=EvaluationConfidence.MEDIUM,
                        reasoning=(
                            f"[Rule-Based Evaluation] The company's forward-looking {cat_str} commitment is affirmed in {top_sup.section_title}, "
                            f"but disclosures disclose explicit operational contingencies, scope boundaries, or feasibility conditions."
                        ),
                        caveats=[f"Target subject to disclosed condition: {caveat_text}"],
                        referenced_evidence=refs,
                        evaluation_mode=EvaluationMode.RULE_BASED,
                        model_name=None,
                    )
                else:
                    return ClaimEvaluation(
                        evaluation_id=eval_id,
                        claim_id=claim.claim_id,
                        company_ticker=claim.company_ticker,
                        company_name=claim.company_name,
                        claim_text=claim.claim_text,
                        claim_type=claim.claim_type,
                        category=claim.category,
                        category_group=claim.category_group,
                        claim_section_id=claim.section_id,
                        assessment=AssessmentCategory.SUPPORTED,
                        confidence=EvaluationConfidence.MEDIUM,
                        reasoning=(
                            f"[Rule-Based Evaluation] The forward-looking {cat_str} commitment is formally acknowledged "
                            f"and affirmed in the company's disclosures in {top_sup.section_title}."
                        ),
                        caveats=[],
                        referenced_evidence=refs,
                        evaluation_mode=EvaluationMode.RULE_BASED,
                        model_name=None,
                    )
            else:
                refs = [
                    EvidenceReference(
                        evidence_id=e.evidence_id,
                        section_id=e.section_id,
                        relevance_score=e.relevance_score,
                        relationship=e.relationship,
                        quote=e.evidence_text[:500],
                    )
                    for e in (contextual_items or qualifying_items)[:1]
                ]
                return ClaimEvaluation(
                    evaluation_id=eval_id,
                    claim_id=claim.claim_id,
                    company_ticker=claim.company_ticker,
                    company_name=claim.company_name,
                    claim_text=claim.claim_text,
                    claim_type=claim.claim_type,
                    category=claim.category,
                    category_group=claim.category_group,
                    claim_section_id=claim.section_id,
                    assessment=AssessmentCategory.UNSUBSTANTIATED,
                    confidence=EvaluationConfidence.MEDIUM,
                    reasoning=(
                        f"[Rule-Based Evaluation] The claim states a {cat_str} commitment, but no other passage was found "
                        f"that backs it with an amount, a milestone or a dated plan."
                    ),
                    caveats=[f"No other passage was found with a figure or milestone for this {cat_str} commitment."],
                    referenced_evidence=refs,
                    evaluation_mode=EvaluationMode.RULE_BASED,
                    model_name=None,
                )

        # 5. Policy claims (Code of Conduct, Governance standards, Equal Opportunity)
        if claim.claim_type == ClaimType.POLICY.value:
            if supporting_items:
                top_sup = supporting_items[0]
                refs = [
                    EvidenceReference(
                        evidence_id=e.evidence_id,
                        section_id=e.section_id,
                        relevance_score=e.relevance_score,
                        relationship=e.relationship,
                        quote=e.evidence_text[:500],
                    )
                    for e in supporting_items[:2]
                ]
                if qualifying_items:
                    caveat_text = qualifying_items[0].evidence_text[:180]
                    return ClaimEvaluation(
                        evaluation_id=eval_id,
                        claim_id=claim.claim_id,
                        company_ticker=claim.company_ticker,
                        company_name=claim.company_name,
                        claim_text=claim.claim_text,
                        claim_type=claim.claim_type,
                        category=claim.category,
                        category_group=claim.category_group,
                        claim_section_id=claim.section_id,
                        assessment=AssessmentCategory.PARTIALLY_SUPPORTED,
                        confidence=EvaluationConfidence.MEDIUM,
                        reasoning=(
                            f"[Rule-Based Evaluation] The company's {cat_str} policy framework is active in {top_sup.section_title}, "
                            f"but disclosures cite compliance exceptions, operational violations, or enforcement challenges."
                        ),
                        caveats=[
                            f"Filing notes policy compliance challenges: {caveat_text}",
                            "Documented policy confirms corporate framework, but does not establish quantitative outcome metrics.",
                        ],
                        referenced_evidence=refs,
                        evaluation_mode=EvaluationMode.RULE_BASED,
                        model_name=None,
                    )
                else:
                    return ClaimEvaluation(
                        evaluation_id=eval_id,
                        claim_id=claim.claim_id,
                        company_ticker=claim.company_ticker,
                        company_name=claim.company_name,
                        claim_text=claim.claim_text,
                        claim_type=claim.claim_type,
                        category=claim.category,
                        category_group=claim.category_group,
                        claim_section_id=claim.section_id,
                        assessment=AssessmentCategory.SUPPORTED,
                        confidence=EvaluationConfidence.MEDIUM,
                        reasoning=(
                            f"[Rule-Based Evaluation] The company's {cat_str} policy commitment is affirmed "
                            f"by formal disclosures in {top_sup.section_title}. Note that while this verifies the existence "
                            f"of the corporate policy, the document does not report quantitative performance or representation outcome metrics."
                        ),
                        caveats=[
                            "Documented policy confirms corporate commitment, but the document lacks quantitative workforce representation or performance outcome data."
                        ],
                        referenced_evidence=refs,
                        evaluation_mode=EvaluationMode.RULE_BASED,
                        model_name=None,
                    )
            else:
                return ClaimEvaluation(
                    evaluation_id=eval_id,
                    claim_id=claim.claim_id,
                    company_ticker=claim.company_ticker,
                    company_name=claim.company_name,
                    claim_text=claim.claim_text,
                    claim_type=claim.claim_type,
                    category=claim.category,
                    category_group=claim.category_group,
                    claim_section_id=claim.section_id,
                    assessment=AssessmentCategory.UNSUBSTANTIATED,
                    confidence=EvaluationConfidence.MEDIUM,
                    reasoning=(
                        f"[Rule-Based Evaluation] Filing lacks documentation or verification of the claimed {cat_str} policy standard."
                    ),
                    caveats=[f"Policy standard for {cat_str} not documented in the document."],
                    referenced_evidence=[],
                    evaluation_mode=EvaluationMode.RULE_BASED,
                    model_name=None,
                )

        # 6. Default fallback for general claims
        if supporting_items:
            top_sup = supporting_items[0]
            refs = [
                EvidenceReference(
                    evidence_id=top_sup.evidence_id,
                    section_id=top_sup.section_id,
                    relevance_score=top_sup.relevance_score,
                    relationship=top_sup.relationship,
                    quote=top_sup.evidence_text[:500],
                )
            ]
            return ClaimEvaluation(
                evaluation_id=eval_id,
                claim_id=claim.claim_id,
                company_ticker=claim.company_ticker,
                company_name=claim.company_name,
                claim_text=claim.claim_text,
                claim_type=claim.claim_type,
                category=claim.category,
                category_group=claim.category_group,
                claim_section_id=claim.section_id,
                assessment=AssessmentCategory.SUPPORTED,
                confidence=EvaluationConfidence.LOW,
                reasoning=f"[Rule-Based Evaluation] General sustainability assertion regarding {cat_str} supported by affirmative context in {top_sup.section_title}.",
                caveats=[],
                referenced_evidence=refs,
                evaluation_mode=EvaluationMode.RULE_BASED,
                model_name=None,
            )

        return ClaimEvaluation(
            evaluation_id=eval_id,
            claim_id=claim.claim_id,
            company_ticker=claim.company_ticker,
            company_name=claim.company_name,
            claim_text=claim.claim_text,
            claim_type=claim.claim_type,
            category=claim.category,
            category_group=claim.category_group,
            claim_section_id=claim.section_id,
            assessment=AssessmentCategory.UNSUBSTANTIATED,
            confidence=EvaluationConfidence.LOW,
            reasoning=f"[Rule-Based Evaluation] Contextual disclosures exist regarding {cat_str} but do not substantiate the claim.",
            caveats=[f"Substantiating metrics for {cat_str} absent."],
            referenced_evidence=[],
            evaluation_mode=EvaluationMode.RULE_BASED,
            model_name=None,
        )

    # ─────────────────────────────────────────────────────────
    # Public Evaluation Dispatchers
    # ─────────────────────────────────────────────────────────

    def evaluate_claim(
        self,
        claim: Claim,
        evidence_list: List[Evidence],
    ) -> ClaimEvaluation:
        """Evaluate a single claim with the deterministic rule-based engine."""
        return self.evaluate_claim_rule_based(claim, evidence_list)

    def evaluate_claim_evidence_result(
        self,
        result: ClaimEvidenceResult,
    ) -> ClaimEvaluation:
        """Evaluate a ClaimEvidenceResult instance from Phase 5."""
        return self.evaluate_claim(result.claim, result.evidence)

    def evaluate_company_filing(
        self,
        company_ticker: str,
        filing_accession: Optional[str] = None,
    ) -> CompanyEvaluationResponse:
        """Execute end-to-end claim evaluation for a company's SEC 10-K filing.

        Pipeline:
        Ticker -> Company -> SEC Filing -> Document -> Claims -> Evidence -> Claim Evaluations.
        """
        ticker = normalize_and_validate_ticker(company_ticker)

        # 1. Resolve company metadata
        company = self.sec_service.get_company_by_ticker(ticker)

        # 2. Select prevailing filing
        if filing_accession:
            filings_resp = self.sec_service.get_company_filings(ticker)
            selected_filing = next((f for f in filings_resp.filings if f.accession_number == filing_accession), None)
            if not selected_filing:
                raise FilingNotFoundError(f"Filing accession '{filing_accession}' not found for {ticker}")
        else:
            latest_resp = self.sec_service.get_latest_annual_filing(ticker)
            selected_filing = latest_resp.filing

        # Check in-memory cache
        if self.settings.EVALUATION_CACHE_IN_MEMORY and selected_filing.accession_number in self._evaluation_cache:
            summary, cached_evals = self._evaluation_cache[selected_filing.accession_number]
            return CompanyEvaluationResponse(
                company=company,
                filing_accession_number=selected_filing.accession_number,
                predecessor_cik=selected_filing.predecessor_cik,
                predecessor_name=selected_filing.predecessor_name,
                form_type=selected_filing.form_type,
                filing_date=selected_filing.filing_date,
                report_date=selected_filing.report_date,
                fiscal_year=selected_filing.fiscal_year,
                summary=summary,
                evaluations=cached_evals,
                provider_mode=self.active_provider_mode,
                model_name=None,
            )

        # 3. Retrieve evidence results
        evidence_resp = self.evidence_service.get_company_evidence(ticker=ticker, limit=500)
        evidence_results = evidence_resp.results

        total_claims_extracted = len(evidence_results)
        valid_results: List[ClaimEvidenceResult] = []
        excluded_count = 0
        for ev_res in evidence_results:
            is_valid, reason = self.is_sustainability_claim(ev_res.claim)
            if not is_valid:
                logger.info(
                    "Excluding non-sustainability claim %s (%s): %s",
                    ev_res.claim.claim_id,
                    reason,
                    ev_res.claim.claim_text,
                )
                excluded_count += 1
            else:
                valid_results.append(ev_res)

        # 4. Evaluate each valid claim
        evaluations: List[ClaimEvaluation] = []
        for ev_res in valid_results:
            evaluation = self.evaluate_claim_evidence_result(ev_res)
            evaluations.append(evaluation)

        summary = self._compute_summary(
            evaluations,
            total_claims_extracted=total_claims_extracted,
            excluded_claims_count=excluded_count,
        )

        # Cache results
        if self.settings.EVALUATION_CACHE_IN_MEMORY:
            self._evaluation_cache[selected_filing.accession_number] = (summary, evaluations)

        return CompanyEvaluationResponse(
            company=company,
            filing_accession_number=selected_filing.accession_number,
            predecessor_cik=selected_filing.predecessor_cik,
            predecessor_name=selected_filing.predecessor_name,
            form_type=selected_filing.form_type,
            filing_date=selected_filing.filing_date,
            report_date=selected_filing.report_date,
            fiscal_year=selected_filing.fiscal_year,
            summary=summary,
            evaluations=evaluations,
            provider_mode=self.active_provider_mode,
            model_name=None,
        )

    def get_single_claim_evaluation(
        self,
        company_ticker: str,
        claim_id: str,
    ) -> SingleClaimEvaluationResponse:
        """Retrieve or compute evaluation for a specific claim ID."""
        comp_eval = self.evaluate_company_filing(company_ticker)
        for ev in comp_eval.evaluations:
            if ev.claim_id == claim_id:
                return SingleClaimEvaluationResponse(
                    evaluation=ev,
                    provider_mode=comp_eval.provider_mode,
                )
        raise ClaimNotFoundError(f"Claim ID '{claim_id}' not found in evaluations for {company_ticker}")

    # ─────────────────────────────────────────────────────────
    # Summary Computation Helper
    # ─────────────────────────────────────────────────────────

    @staticmethod
    def _compute_summary(
        evaluations: List[ClaimEvaluation],
        total_claims_extracted: int = 0,
        excluded_claims_count: int = 0,
    ) -> EvaluationSummary:
        """Compute aggregate summary distribution of evaluations."""
        summary = EvaluationSummary(
            total_claims_evaluated=len(evaluations),
            total_claims_extracted=total_claims_extracted or len(evaluations),
            excluded_claims_count=excluded_claims_count,
        )
        for ev in evaluations:
            if ev.assessment == AssessmentCategory.SUPPORTED:
                summary.supported_count += 1
            elif ev.assessment == AssessmentCategory.PARTIALLY_SUPPORTED:
                summary.partially_supported_count += 1
            elif ev.assessment == AssessmentCategory.INCONSISTENT:
                summary.inconsistent_count += 1
            elif ev.assessment == AssessmentCategory.UNSUBSTANTIATED:
                summary.unsubstantiated_count += 1
            elif ev.assessment == AssessmentCategory.INSUFFICIENT_EVIDENCE:
                summary.insufficient_evidence_count += 1

            if ev.evaluation_mode == EvaluationMode.RULE_BASED:
                summary.rule_based_evaluations_count += 1
            elif ev.evaluation_mode == EvaluationMode.LLM:
                summary.llm_evaluations_count += 1

        return summary


# Singleton instance
_llm_service_instance: Optional[LLMService] = None


def get_llm_service() -> LLMService:
    """Return a singleton instance of LLMService."""
    global _llm_service_instance
    if _llm_service_instance is None:
        _llm_service_instance = LLMService()
    return _llm_service_instance
