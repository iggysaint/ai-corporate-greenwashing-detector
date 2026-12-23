"""Regression tests for how documents are cut up and how claims are matched with evidence."""

from unittest.mock import MagicMock

import httpx
import pytest

from app.models.evaluation import AssessmentCategory
from app.services.gse_service import PAGE_BREAK, GSEService, extract_text_from_html
from app.utils.text import evidence_passages, is_same_statement, rebuild_paragraphs, split_sentences


def _assess(*paragraphs):
    html = "<html><body>" + "".join(f"<p>{p}</p>" for p in paragraphs) + "</body></html>"
    listing = MagicMock(status_code=200)
    listing.json.return_value = [{"name": "GCB", "price": 1}]
    http = MagicMock(spec=httpx.Client)
    http.get.return_value = listing
    svc = GSEService(http_client=http, document_fetcher=lambda _: (html.encode(), "text/html"))
    result = svc.analyze_company_document("GCB", source_url="https://example.com/r.html")
    return {e.claim_text: e for e in result.evaluations}


FILLER = "This section describes the general business of the bank and the way its branches are organised. " * 2


@pytest.mark.parametrize("text,expected", [
    ("We cut emissions in 2024. We aim to halve waste by 2030. Water use fell.", 3),
    ("Emissions fell 12.4% to 3.1 tonnes. Costs rose.", 2),
    ("Scancom Plc. Ghana is regulated by the U.S. Treasury and Dr. Mensah.", 1),
    ("Done.\nNext line starts here.", 2),
])
def test_sentences_end_after_numbers_but_not_after_abbreviations(text, expected):
    assert len(split_sentences(text)) == expected


def test_claims_ending_in_a_year_are_not_merged_with_the_next():
    found = _assess(FILLER, "We achieved 50% female representation on our Board of Directors in 2024. "
                            "We aim to reduce carbon emissions by 30% by 2030. We trained 1,200 employees.")
    assert set(found) == {
        "We achieved 50% female representation on our Board of Directors in 2024.",
        "We aim to reduce carbon emissions by 30% by 2030.",
        "We trained 1,200 employees.",
    }


def test_a_claim_is_never_evidence_for_itself():
    claim = "We reduced our carbon emissions by 15% compared with 2021."
    alone = _assess(FILLER, claim)
    assert alone[claim].assessment == AssessmentCategory.INSUFFICIENT_EVIDENCE

    repeated = _assess(FILLER, claim, FILLER, claim.replace("our carbon", "carbon"))
    assert all(e.assessment != AssessmentCategory.SUPPORTED for e in repeated.values())


def test_independent_evidence_still_supports_a_claim():
    claim = "We reduced our carbon emissions by 15% compared with 2021."
    proof = "Measured carbon emissions were 8,500 tonnes in 2024 against 10,000 tonnes in 2021, 15% lower."
    result = _assess(FILLER, claim, proof)[claim]
    assert result.assessment == AssessmentCategory.SUPPORTED
    assert claim not in result.referenced_evidence[0].quote


def test_evidence_beside_the_claim_in_one_paragraph_is_kept():
    claim = "We reduced waste by 20%."
    assert evidence_passages(f"{claim} Landfill tonnage fell from 500 to 400.", claim) == [
        "Landfill tonnage fell from 500 to 400."]


@pytest.mark.parametrize("other", [
    "Carbon emissions from vehicles accounted for 62% of carbon emissions in 2024.",  # a share, not a change
    "Carbon emissions were reduced by 70% in 2015.",  # another year
])
def test_unrelated_percentages_are_not_called_contradictions(other):
    claim = "We reduced carbon emissions by 15% in 2024."
    assert _assess(FILLER, claim, other)[claim].assessment != AssessmentCategory.INCONSISTENT


def test_a_real_conflict_is_still_reported():
    claim = "We reduced carbon emissions by 45% in 2024."
    result = _assess(FILLER, claim, "Audited carbon emissions decreased by 9% in 2024 across all sites.")
    assert result[claim].assessment == AssessmentCategory.INCONSISTENT


def test_doubt_about_delivery_is_not_full_support():
    claim = "We are committed to achieving net zero carbon emissions by 2040."
    result = _assess(FILLER, claim, "Progress toward net zero carbon emissions may be delayed beyond 2040.")
    assert result[claim].assessment != AssessmentCategory.SUPPORTED


def test_near_identical_statements_are_recognised():
    assert is_same_statement("We cut water use by 30%.", "We cut water use by 30%")
    assert not is_same_statement("We cut water use by 30%.", "Water use fell by 12% at two sites in 2024.")


def test_pdf_lines_become_paragraphs():
    page = (
        "Our environment\n"
        "We reduced diesel consumption at our network sites by 14% during the year, which\n"
        "lowered carbon emissions and improved the relia-\nbility of power supply across the north.\n"
        "• Planted 40,000 trees in Bono Region\n"
        "• Recycled 12 tonnes of e-waste"
    )
    assert rebuild_paragraphs(page).split("\n\n") == [
        "Our environment",
        "We reduced diesel consumption at our network sites by 14% during the year, which lowered carbon "
        "emissions and improved the reliability of power supply across the north.",
        "• Planted 40,000 trees in Bono Region",
        "• Recycled 12 tonnes of e-waste",
    ]


def test_inline_formatting_does_not_split_a_sentence():
    text = extract_text_from_html("<h2>Water</h2><p>We cut <b>water</b> use by <i>30%</i> in 2024.</p><p>Next.</p>")
    assert [p for p in text.split("\n\n") if p] == ["Water", "We cut water use by 30% in 2024.", "Next."]


def test_pages_keep_their_numbers():
    doc = MagicMock(text_content=f"one{PAGE_BREAK}{PAGE_BREAK}three", title="R")
    sections = GSEService._page_sections(doc)
    assert [(s.section_id, s.text) for s in sections] == [("page_1", "one"), ("page_3", "three")]
    assert doc.text_content[sections[1].start_position:sections[1].end_position] == "three"


def test_matching_money_amounts_support_a_claim():
    claim = "We invested GHS 25 million in community health programmes."
    result = _assess(FILLER, claim, f"{FILLER}Community health spending came to GHS 25 million in 2024, paid to 41 projects.")
    assert result[claim].assessment == AssessmentCategory.SUPPORTED
    # the quote starts at the relevant sentence, not at the unrelated text before it
    assert result[claim].referenced_evidence[0].quote.startswith("Community health spending")


def test_no_overall_score_when_most_claims_have_no_evidence():
    from app.services.scoring_service import ScoringService
    html = "<p>We reduced our carbon emissions by 15% compared with 2021.</p><p>Measured carbon emissions were 15% lower in 2024.</p>"
    html += "<p>We invested GHS 25 million in community health programmes.</p><p>Community health spending totalled GHS 25 million.</p>"
    for claim in ("We planted 40,000 trees.", "We aim to divert 90% of landfill waste.", "We achieved 40% female representation.",
                  "We maintain a whistleblowing policy.", "We aim to improve water efficiency."):
        html += f"<p>{claim}</p>"
    listing = MagicMock(status_code=200)
    listing.json.return_value = [{"name": "GCB", "price": 1}]
    http = MagicMock(spec=httpx.Client)
    http.get.return_value = listing
    gse = GSEService(http_client=http, document_fetcher=lambda _: (html.encode(), "text/html"))
    result = ScoringService(gse_service=gse).calculate_gse_score("GCB", source_url="https://example.com/r.html")
    assert result.evidence_coverage < 50
    assert result.esg_integrity_score is None and result.score_status == "insufficient_data"
    assert result.environmental_score is not None  # pillar detail is still shown


def test_a_different_figure_is_never_support():
    high, low = "We achieved 60% renewable electricity at network sites in 2024.", "Renewable electricity supplied 22% of power at network sites in 2024."
    result = _assess(FILLER, high, low)
    assert result[high].assessment == AssessmentCategory.INCONSISTENT
    close = "We achieved 30% renewable electricity at network sites in 2024."
    assert _assess(FILLER, close, low)[close].assessment != AssessmentCategory.SUPPORTED


def test_a_percentage_can_be_confirmed_from_two_amounts():
    claim = "We reduced our carbon emissions by 15.8% in 2024."
    result = _assess(FILLER, claim, "Carbon emissions were 8,420 tonnes in 2024 against 10,000 tonnes in 2021.")
    assert result[claim].assessment == AssessmentCategory.SUPPORTED
    wrong = _assess(FILLER, claim, "Carbon emissions were 9,700 tonnes in 2024 against 10,000 tonnes in 2021.")
    assert wrong[claim].assessment != AssessmentCategory.SUPPORTED


def test_a_named_policy_is_backed_by_that_policy_in_use():
    claim = "We maintain a whistleblowing policy for all staff."
    result = _assess(FILLER, claim, "The whistleblowing policy led to 12 investigations in 2024.")
    assert result[claim].assessment == AssessmentCategory.SUPPORTED
    other = _assess(FILLER, claim, "The travel policy was updated in 2024 for all staff.")
    assert other[claim].assessment != AssessmentCategory.SUPPORTED


def test_an_unrelated_caveat_does_not_weaken_a_claim():
    claim = "We invested GHS 25 million in community health programmes."
    result = _assess(FILLER, claim, "Community health spending came to GHS 25 million.", FILLER,
                     "Branch opening hours are subject to community events.")
    assert result[claim].assessment == AssessmentCategory.SUPPORTED


@pytest.mark.parametrize("text", [
    "The Company operates in a highly competitive market for skilled employees, critical to achieving its strategic initiatives.",
    "We intend to continue returning capital to shareholders in the form of dividends declared by our Board of Directors.",
    "If we fail to achieve our carbon emissions goals, our reputation could suffer.",
    "While the Company relies on partners to adhere to its supplier code of conduct, violations occur from time to time.",
    "Our employees receive restricted stock that vested in 2024 and we achieved 12 grants.",
])
def test_ordinary_business_text_is_not_a_claim(text):
    """Sentences like these, from real 10-K filings, were once scored as sustainability claims."""
    assert _assess(FILLER, text) == {}


def test_sharing_only_the_topic_is_not_support():
    claim = "We are committed to building an inclusive culture that supports the growth of our employees."
    result = _assess(FILLER, claim, "Payments to tax authorities for employees were settled in cash and employees were notified in 2024.")
    assert result[claim].assessment != AssessmentCategory.SUPPORTED
