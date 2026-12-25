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


# ── Method 1.2.0: what counts as a claim, and what counts as proof ──

@pytest.mark.parametrize("text", [
    "Corporate social responsibility and code of ethics",
    "Corporate Social Responsibility activities and extract of the Code of Conduct can be found in Appendix 2 and Appendix 3 respectively.",
    "We are independent of the Group in accordance with the International Code of Ethics for Professional Accountants.",
    "GRI 410-1: Security personnel trained in human rights policies GRI 411-1: Incidents involving 12 communities supported",
    "The project office received the Excellence Award in Diversity and Inclusion, showing our commitment to inclusion.",
    "I would like to thank our employees for their commitment to the company.",
    "It is responsible for monitoring the implementation of the company's Code of Ethics and community programmes.",
    "Staff costs increased by 49% as we provided 200 employees with a salary increment.",
])
def test_text_that_only_looks_like_a_claim_is_left_out(text):
    assert text not in _assess(FILLER, text, FILLER)


@pytest.mark.parametrize("text", [
    "In 2024, we spent $20.56m (2023: $18.84m) and donated 40 computers to community investment projects.",
    "We aim to protect biodiversity and to restore mined land (see page 40).",
])
def test_real_claims_with_figures_or_references_are_kept(text):
    assert text in _assess(FILLER, text, FILLER)


@pytest.mark.parametrize("claim,passage", [
    # a slogan is not proof of a slogan
    ("Our commitment to community development and education remains unwavering.",
     "We are committed to community development, education and lasting partnerships."),
    # the same number about something else
    ("We increased female representation to 35% in 2024.", "Occupancy at Advantage Place increased from 35% in 2019 to 87% in 2024."),
    # part of a larger number
    ("Our school project reached 90,000 students through recycling lessons.", "The school project has reached 390,000 students through recycling lessons."),
    # last year's figure in brackets
    ("We achieved 41.6% female representation in the workforce in 2024.", "Female representation in the workforce was higher in 2024 (2023: 41.6%)."),
    # another policy
    ("We maintain a whistleblowing policy for all directors and staff.", "The conflict of interest policy is reviewed annually by directors and staff."),
    # a breach is not proof of compliance
    ("We are committed to restoring capital and ensuring full regulatory compliance.",
     "The bank must restore capital to 10% because of a breach of section 102 on regulatory compliance and capital."),
    # a director's career
    ("We are committed to a sound enterprise risk management culture and control.",
     "The officer has 16 years of experience in enterprise risk management culture and control."),
])
def test_weak_proof_is_rejected(claim, passage):
    assert _assess(FILLER, claim, passage)[claim].assessment not in (AssessmentCategory.SUPPORTED, AssessmentCategory.PARTIALLY_SUPPORTED)


def test_a_commitment_is_backed_by_a_concrete_amount():
    claim = "We are committed to supporting education, sanitation and healthcare in every community."
    result = _assess(FILLER, claim, "During the year, education, sanitation and healthcare projects worth GHS 3 million reached the community.")
    assert result[claim].assessment == AssessmentCategory.SUPPORTED


def test_the_figure_reached_is_checked_not_the_minimum():
    claim = "The 30% minimum for women on the Board was achieved, giving a 50% female representation of the Board."
    assert _assess(FILLER, claim, "Localisation of 30% was achieved.")[claim].assessment != AssessmentCategory.SUPPORTED
    assert _assess(FILLER, claim, "Female representation on the Board stood at 50%.")[claim].assessment == AssessmentCategory.SUPPORTED


def test_two_different_shares_of_women_for_the_same_year_clash():
    first = "As of 2024, women make up 41.55% of our total workforce."
    second = ("In advancing our goal to increase the representation of women in the workforce, we implemented targeted "
              "programmes that helped us to achieve a representation of 42.8% women in 2024 (2023: 41.6%).")
    result = _assess(FILLER, first, FILLER, second)
    assert result[first].assessment == result[second].assessment == AssessmentCategory.INCONSISTENT


@pytest.mark.parametrize("other", [
    "Women made up 38% of the workforce in 2023.",  # another year
    "Women made up 50% of the Board in 2024.",  # another group
    "Women made up 29% of managers in the workforce in 2024.",  # part of the workforce
    "Our target is for women to be 50% of the workforce in 2024.",  # a target
    "Women were 41.6% of the workforce in 2024.",  # rounding
])
def test_other_shares_of_women_do_not_clash(other):
    claim = "As of 2024, women make up 41.55% of our total workforce."
    assert _assess(FILLER, claim, other)[claim].assessment != AssessmentCategory.INCONSISTENT


def test_different_kinds_of_waste_do_not_clash():
    claim = "We achieved a 43% reduction in waste to landfill in 2024."
    result = _assess(FILLER, claim, "Total hazardous waste was reduced by 17% in 2024.")
    assert result[claim].assessment != AssessmentCategory.INCONSISTENT


def test_a_statement_cut_short_is_one_claim():
    full = "In total 191 students have also benefited from the scheme to the tune of GHS 2 million and the scholarship was expanded."
    short = "In total 191 students have also benefited from the scheme to the tune of GHS 2 million and the scholarship"
    assert len(_assess(FILLER, full, FILLER, short)) == 1


def test_counts_with_describing_words_are_figures():
    claim = "The bank expanded its agent network to over 2,200 active outlets, reinforcing its commitment to financial inclusion."
    assert _assess(FILLER, claim, "The agent network grew to over 2,200 outlets from 905.")[claim].assessment == AssessmentCategory.SUPPORTED
    assert _assess(FILLER, claim, "The agent network grew to over 1,900 outlets from 905.")[claim].assessment != AssessmentCategory.SUPPORTED


# ── Method 1.3.0: faults found by reading the claims from 42 reports ──

@pytest.mark.parametrize("text", [
    "Against this backdrop, the government requested assistance from the IMF in July 2023 and a staff-level agreement was reached in December 2023.",
    "Personnel expenses rose by 15 per cent to GHS 567 million, reflecting annual remuneration adjustments.",
    "The group recognises termination benefits when it is demonstrably committed to terminating the employment of current employees.",
    "Compensation paid to key management personnel 21,174,010 15,213,468 Loans and advances disbursed during the year 4,357,743 6,599,887",
    "Her career is defined by a commitment to inspiring young talent, supporting women in business, and driving change.",
    "In the first half of 2025, renewable energy generation surpassed fossil fuels in global electricity production for the first time.",
    "This pipeline gives us confidence in the sustainability and trajectory of the product's growth, which exceeded 20%.",
    "There was also a 36 percent reduction of crop from the smallholder plantings as 500 hectares were replanted in 2021.",
    "• Nurturing Communities Not just a tagline, but a Commitment to:",
])
def test_text_about_something_else_is_left_out(text):
    assert text not in _assess(FILLER, text, FILLER)


@pytest.mark.parametrize("text", [
    "• Collecting over 600 tons of plastic waste through the same partnership during the year under review.",
    "Approximately 2 tons of plastics waste were collected from the beachfront during the exercise.",
])
def test_plastic_waste_is_a_topic(text):
    result = _assess(FILLER, text, FILLER)
    assert (result[text].category, result[text].claim_type) == ("waste", "achievement")


def test_tonnage_needs_the_same_tonnage():
    claim = "• Collecting over 600 tons of plastic waste through the same partnership during the year under review."
    assert _assess(FILLER, claim, "The partnership gathered 600 tonnes of plastic waste.")[claim].assessment == AssessmentCategory.SUPPORTED
    assert _assess(FILLER, claim, "The partnership gathered 400 tonnes of plastic waste.")[claim].assessment != AssessmentCategory.SUPPORTED


def test_per_cent_in_words_is_a_figure():
    claim = "We increased female representation to 35 per cent in 2024."
    assert _assess(FILLER, claim, "Female representation stood at 35% in 2024.")[claim].assessment == AssessmentCategory.SUPPORTED
    assert _assess(FILLER, claim, "Female representation stood at 20% in 2024.")[claim].assessment != AssessmentCategory.SUPPORTED


@pytest.mark.parametrize("text,kind", [
    ("Across these efforts, Ecobank planted over 4,500 trees, reinforcing its commitment to environmental sustainability.", "achievement"),
    ("We have reduced our carbon emissions by 15.8% relative to the 2021 baseline, ahead of our 12.5% target for the same period.", "achievement"),
    ("We have reduced emissions by 10% and are committed to a 50% cut in carbon emissions by 2030.", "target"),
    ("This programme reflects our commitment to community development.", "target"),
])
def test_a_result_is_not_a_promise(text, kind):
    assert _assess(FILLER, text, FILLER)[text].claim_type == kind


def test_a_section_heading_is_not_part_of_the_claim():
    body = "The Bank is committed to the socioeconomic development of the community and the country as a whole."
    assert list(_assess(FILLER, "CORPORATE SOCIAL RESPONSIBILITY REPORT 2024 " + body, FILLER)) == [body]


def test_a_company_name_in_capitals_is_not_a_heading():
    text = "SCANCOM PLC GHANA is committed to the development of the community and the country as a whole."
    assert text in _assess(FILLER, text, FILLER)


def test_the_same_fact_in_other_words_is_counted_once():
    first = "• Training 100 women waste pickers in Northern Ghana as part of the project in partnership with AppCyclers."
    again = "AppCyclers in Northern Ghana trained 100 women in plastic waste collection and supported them in selling collected plastics."
    result = _assess(FILLER, first, FILLER, again)
    assert list(result) == [first]
    assert result[first].assessment == AssessmentCategory.SUPPORTED


def test_the_same_figure_about_different_things_is_two_claims():
    first = "We trained 100 women in tailoring at our community centre in Tema."
    other = "We donated laptops to 100 women studying nursing at universities near every rural community."
    assert len(_assess(FILLER, first, FILLER, other)) == 2


def test_a_heading_can_name_the_topic_of_a_result():
    body = "Dannex Ayrton Starwin Plc, in the year under review, contributed a total of GHS 54,076 to various institutions."
    result = _assess(FILLER, "CORPORATE SOCIAL RESPONSIBILITY AND CODE OF ETHICS " + body, FILLER)
    assert result[body].category == "community"


def test_print_marks_are_not_part_of_the_claim():
    body = "We are committed to projects that benefit the community and the country as a whole."
    assert list(_assess(FILLER, "ANNUAL REPORT 2024 MUST USE.indd 28 06/02/2025 4:13 PM " + body, FILLER)) == [body]


# ── Method 1.4.0: disclaimers, forecasts and other people's goals ──
@pytest.mark.parametrize("text", [
    "Current trends for policy and lower-emission solutions are not yet on a pathway to achieve net-zero by 2050.",
    "As such, the Outlook does not project the degree of technology advancement for the world, or ExxonMobil, to meet net zero by 2050.",
    "Similarly, discussion of future plans to reduce emissions is dependent on future market factors, such as policy.",
    "Total energy supplied from wind and solar is expected to increase rapidly, growing nearly 350 percent from 2024 to 2050.",
    "Accordingly, parties to the Paris Agreement have set targets to reduce emissions by 2030.",
    "National legislation and regulations that aim to reduce GHG emissions are in various stages of adoption.",
    "Our ability to execute on our plans to reduce our GHG emissions is subject to a number of risks and uncertainties.",
])
def test_disclaimers_and_forecasts_are_not_claims(text):
    assert not _assess(FILLER, text)


@pytest.mark.parametrize("text", [
    "The project is expected to be the world's first net-zero by 2030 ethylene complex and will cut carbon emissions.",
    "ExxonMobil aims to reach net-zero emissions by 2050 for its operated assets.",
    "By 2030, we plan to reduce emissions in our combined Permian operations by more than half.",
])
def test_a_companys_own_goals_are_kept(text):
    assert text in _assess(FILLER, text)


def test_a_disclaimer_or_world_fact_is_not_evidence():
    claim = "We are committed to mitigating the effects of global climate change and carbon emissions in Africa."
    world = "Although the African continent contributes less than 3% of global carbon emissions, climate change has severe effects in Africa."
    assert _assess(FILLER, claim, world)[claim].assessment != AssessmentCategory.SUPPORTED


def test_only_the_disclaimer_is_cut_from_a_paragraph():
    fact = "We cut carbon emissions by 15% in 2024."
    text = f"{fact} The Outlook does not project net zero by 2050."
    assert evidence_passages(text, "Another statement about something else entirely.") == [fact]


# ── Method 1.6.0: government rules ──
@pytest.mark.parametrize("text", [
    "In December 2025, the EU Commission set a legally-binding target of 90% reduction in net GHG emissions for 2040.",
    "For example, in 2024, Brazil introduced its MOVER Program, which aims to significantly reduce carbon emissions from cars.",
    "The state of North Carolina passed HB951, which directed a plan with a target of a 70% reduction in carbon emissions by 2030.",
    "The emissions limits, which are currently in place in China, are approximately 30% lower than the EU limits.",
    "The National Environmental Policy Act, which requires federal agencies to consider environmental policy in permits, applies.",
    "We have audited the internal control of the company, its code of conduct and the board of directors as of 2025.",
])
def test_government_rules_are_not_company_claims(text):
    assert not _assess(FILLER, text)


@pytest.mark.parametrize("text", [
    "The European Union requires lower emissions, and we aim to reduce our carbon emissions by 30% by 2030.",
    "MTN Ghana introduced a programme that aims to reduce carbon emissions at 200 sites.",
    "We are committed to working with governments to reduce carbon emissions in our communities.",
    "The government of Ghana benefits from the bank's commitment to regulatory compliance within the country.",
])
def test_company_claims_that_mention_governments_are_kept(text):
    assert text in _assess(FILLER, text)


@pytest.mark.parametrize("text", [
    "The EPA issued a notice of violation to the company over water discharge at its plant.",
    "In 2024, the EPA fined the company $2 million for emissions above the permitted limit.",
])
def test_a_regulators_action_against_the_company_stays_visible(text):
    assert evidence_passages(text, "Another statement about something else entirely.") == [text]


# ── Method 1.7.0: notices that securities rules require ──
@pytest.mark.parametrize("text", [
    "The Code of Ethics is also available free of charge in print to any shareholder by requesting a copy.",
    "Any amendment to or waiver from the Code of Ethics that applies to executive officers will be posted on the website.",
    "The finance code of ethics is publicly available on our website at https://example.com/code.",
    "The information about the board of directors and the Code of Conduct is incorporated by reference to the 2026 Proxy Statement.",
])
def test_legal_notices_are_neither_claims_nor_evidence(text):
    assert not _assess(FILLER, text)
    assert evidence_passages(text, "Another statement about something else entirely.") == []


@pytest.mark.parametrize("text", [
    "All directors and employees signed the Code of Conduct during the year under review.",
    "The Code of Conduct has been made available to the Board of Directors and all employees.",
    "Employees are required on an annual basis to sign the Code of Conduct to reaffirm their commitment.",
    "The bank has adopted, and posted on its website, a Code of Conduct for all employees.",
])
def test_statements_about_using_a_code_are_kept(text):
    assert text in _assess(FILLER, text)


def test_who_a_code_applies_to_does_not_show_it_is_used():
    claim = "The bank has adopted a Code of Ethics with clear standards of integrity."
    scope = "The Code of Ethics applies to each director, officer and employee of the bank and its standards of integrity."
    used = "During 2024, 1,200 employees completed training on the Code of Ethics and its standards of integrity."
    assert _assess(FILLER, claim, scope)[claim].assessment != AssessmentCategory.SUPPORTED
    assert _assess(FILLER, claim, used)[claim].assessment == AssessmentCategory.SUPPORTED
