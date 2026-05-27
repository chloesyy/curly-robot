from dataclasses import dataclass, field
from app.models.profiles import (
    CoupleProfile,
    CitizenshipStatus,
    PropertyScenario,
    PropertyType,
    LoanType
)
from app.engine.loan import (
    calculate_monthly_instalment,
    calculate_max_loan_from_instalment,
    MSR_LIMIT,
    TDSR_LIMIT
)

INCOME_CEILING_HDB = 14_000.0
INCOME_CEILING_HDB_EXTENDED = 21_000.0  # Extended family nucleus
INCOME_CEILING_EC = 16_000.0
PRIVATE_DISPOSAL_MONTHS = 30

@dataclass
class EligibilityResult:
    is_eligible: bool
    reasons: list[str] = field(default_factory=list)    # Why ineligible
    warnings: list[str] = field(default_factory=list)   # Eligible but with warnings (e.g., close to limits)
    max_loan_ltv: float = 0.0
    max_loan_msr: float = 0.0
    max_loan_tdsr: float = 0.0
    effective_max_loan: float = 0.0
    monthly_instalment: float = 0.0


# -- Layer checks --

def _check_citizenship(
    couple: CoupleProfile,
    scenario: PropertyScenario,
) -> tuple[list[str], list[str]]:
    """
    Checks citizenship eligibility for the given property type.
    Returns (reasons, warnings).

    Rules:
    - BTO:          At least one SC required. SC + Foreigner allowed under
                    Non-Citizen Spouse Scheme (SC ≥35, restricted to 2-Room
                    Flexi in non-mature estates).
    - EC:           Must have at least two applicants, both SC or PR, at
                    least one must be SC. No foreigners, no singles.
    - Resale HDB:   At least one SC, OR both PR. Single SC allowed.
                    Single PR, any foreigner pairing → ineligible.
    - Private:      No citizenship restriction.
    """
    reasons  = []
    warnings = []

    p1 = couple.partner_1
    p2 = couple.partner_2

    is_single    = p2 is None
    p1_citizen   = p1.citizenship_status
    p2_citizen   = p2.citizenship_status if p2 else None

    SC        = CitizenshipStatus.SC
    PR        = CitizenshipStatus.PR
    FOREIGNER = CitizenshipStatus.FOREIGNER

    has_sc  = p1_citizen == SC or p2_citizen == SC
    has_pr  = p1_citizen == PR or p2_citizen == PR
    all_sc_or_pr = all(
        c in {SC, PR}
        for c in [p1_citizen, p2_citizen]
        if c is not None
    )
    has_foreigner = (
        p1_citizen == FOREIGNER or p2_citizen == FOREIGNER
    )

    # ── Private property — no restriction ────────────────────────────────────
    if scenario.property_type in {PropertyType.NEW_CONDO, PropertyType.RESALE_CONDO}:
        return reasons, warnings

    # ── EC ────────────────────────────────────────────────────────────────────
    if scenario.property_type == PropertyType.EC:
        if is_single:
            reasons.append(
                "EC purchase requires at least two applicants. "
                "Single applicants are not eligible for EC."
            )
        elif not has_sc:
            reasons.append(
                "At least one applicant must be a Singapore Citizen to purchase an EC."
            )
        elif not all_sc_or_pr:
            reasons.append(
                "Both applicants must be Singapore Citizens or Permanent Residents "
                "to purchase an EC. Foreigners are not eligible."
            )
        return reasons, warnings

    # ── BTO ───────────────────────────────────────────────────────────────────────
    if scenario.property_type == PropertyType.BTO:
        if is_single:
            if p1_citizen != SC:
                reasons.append(
                    "Single applicants must be a Singapore Citizen to purchase a BTO flat."
                )
            elif p1.age < 35:
                reasons.append(
                    f"{p1.name} is {p1.age} years old. "
                    f"Single applicants must be at least 35 years old to purchase a BTO flat."
                )
            return reasons, warnings

        # Couple
        if not has_sc:
            reasons.append(
                "At least one applicant must be a Singapore Citizen to purchase a BTO flat."
            )
            return reasons, warnings

        if has_foreigner:
            # SC + Foreigner — Non-Citizen Spouse Scheme
            sc_partner = p1 if p1_citizen == SC else p2
            if sc_partner.age < 35:
                reasons.append(
                    f"{sc_partner.name} is {sc_partner.age} years old. "
                    f"The Non-Citizen Spouse Scheme requires the Singapore Citizen "
                    f"to be at least 35 years old."
                )
            else:
                warnings.append(
                    f"You are eligible under the Non-Citizen Spouse Scheme. "
                    f"Note: you are restricted to 2-Room Flexi flats in "
                    f"non-mature estates only."
                )

        return reasons, warnings

    # ── Resale HDB ────────────────────────────────────────────────────────────────
    if scenario.property_type == PropertyType.RESALE_HDB:
        if is_single:
            if p1_citizen != SC:
                reasons.append(
                    "Single applicants must be a Singapore Citizen to purchase "
                    "a Resale HDB flat. Single PRs are not eligible."
                )
            elif p1.age < 35:
                reasons.append(
                    f"{p1.name} is {p1.age} years old. "
                    f"Single applicants must be at least 35 years old to purchase "
                    f"a Resale HDB flat."
                )
            return reasons, warnings

        # Couple: at least one SC, or both PR
        if has_foreigner and not has_sc:
            reasons.append(
                "For a Resale HDB flat, at least one applicant must be a "
                "Singapore Citizen, or both applicants must be Permanent Residents. "
                "A PR + Foreigner pairing is not eligible."
            )
        elif not has_sc and not (all_sc_or_pr and has_pr):
            reasons.append(
                "For a Resale HDB flat, at least one applicant must be a "
                "Singapore Citizen, or both applicants must be Permanent Residents."
            )

        return reasons, warnings

    return reasons, warnings


def _check_income_ceiling(
    couple: CoupleProfile,
    scenario: PropertyScenario,
) -> list[str]:
    """
    Checks household income against property type ceiling.
    Private property has no income ceiling.
    """
    reasons = []
    combined = couple.combined_gross_monthly_salary

    if scenario.property_type in {PropertyType.BTO, PropertyType.RESALE_HDB}:
        if combined > INCOME_CEILING_HDB:
            reasons.append(
                f"Combined household income ${combined:,.0f}/month exceeds "
                f"the ${INCOME_CEILING_HDB:,.0f}/month HDB income ceiling. "
                f"Consider an EC or private property."
            )

    elif scenario.property_type == PropertyType.EC:
        if combined > INCOME_CEILING_EC:
            reasons.append(
                f"Combined household income ${combined:,.0f}/month exceeds "
                f"the ${INCOME_CEILING_EC:,.0f}/month EC income ceiling. "
                f"Consider private property."
            )

    return reasons


def _check_ownership_history(
    couple: CoupleProfile,
    scenario: PropertyScenario,
) -> tuple[list[str], list[str]]:
    """
    Checks existing property ownership against HDB rules.
    Returns (reasons, warnings) — warnings don't block eligibility
    but the user should know about them.
    """
    reasons  = []
    warnings = []

    profiles = [couple.partner_1]
    if couple.partner_2:
        profiles.append(couple.partner_2)

    for profile in profiles:
        if profile.existing_property_count > 0:
            if scenario.property_type in {
                PropertyType.BTO,
                PropertyType.RESALE_HDB,
                PropertyType.EC
            }:
                reasons.append(
                    f"{profile.name} currently owns property. "
                    f"You must dispose of all existing properties before "
                    f"purchasing an HDB flat or EC."
                )
            elif scenario.is_private:
                warnings.append(
                    f"{profile.name} owns existing property. "
                    f"ABSD will apply — additional stamp duty of 20% for "
                    f"a second residential property."
                )

    return reasons, warnings


def _check_loan_eligibility(
    couple: CoupleProfile,
    scenario: PropertyScenario,
) -> tuple[list[str], list[str], dict]:
    """
    Checks loan type eligibility and computes maximum loan amounts
    under LTV, MSR, and TDSR constraints.

    Returns (reasons, warnings, loan_limits dict)
    """
    reasons  = []
    warnings = []

    # EC and private cannot use HDB loan — already enforced in PropertyScenario
    # validator, but we check again here for belt-and-suspenders safety
    if scenario.loan_type == LoanType.HDB and not scenario.hdb_loan_eligible:
        reasons.append(
            f"{scenario.property_type} is not eligible for an HDB concessionary loan. "
            f"Please select a bank loan."
        )
        return reasons, warnings, {}

    effective_income = couple.combined_effective_monthly_income_for_loan

    # ── LTV cap ──
    max_loan_ltv = scenario.purchase_price * scenario.ltv_limit

    # ── MSR cap (HDB and EC only) ──
    max_loan_msr = 0.0
    if scenario.property_type in {
        PropertyType.BTO,
        PropertyType.RESALE_HDB,
        PropertyType.EC,
    }:
        max_msr_instalment = effective_income * MSR_LIMIT
        max_loan_msr = calculate_max_loan_from_instalment(
            max_msr_instalment,
            scenario.interest_rate_pct,
            scenario.loan_tenure_years,
        )

    # ── TDSR cap (all property types) ──
    max_tdsr_instalment = effective_income * TDSR_LIMIT
    max_loan_tdsr = calculate_max_loan_from_instalment(
        max_tdsr_instalment,
        scenario.interest_rate_pct,
        scenario.loan_tenure_years,
    )

    # ── Most restrictive limit wins ──
    candidates = [max_loan_ltv, max_loan_tdsr]
    if max_loan_msr > 0:
        candidates.append(max_loan_msr)
    effective_max = min(candidates)

    if effective_max <= 0:
        reasons.append(
            "Based on your income and the MSR/TDSR limits, "
            "you do not qualify for a loan on this property."
        )

    if effective_max < scenario.purchase_price * 0.5:
        warnings.append(
            f"Your maximum loan of ${effective_max:,.0f} covers less than 50% "
            f"of the purchase price. Ensure you have sufficient CPF and cash "
            f"to cover the shortfall."
        )

    monthly_instalment = calculate_monthly_instalment(
        effective_max,
        scenario.interest_rate_pct,
        scenario.loan_tenure_years,
    )

    loan_limits = {
        "max_loan_ltv":        round(max_loan_ltv),
        "max_loan_msr":        round(max_loan_msr),
        "max_loan_tdsr":       round(max_loan_tdsr),
        "effective_max_loan":  round(effective_max),
        "monthly_instalment":  monthly_instalment,
    }

    return reasons, warnings, loan_limits


# ── Main entry point ──────────────────────────────────────────────────────────

def check_eligibility(
    couple: CoupleProfile,
    scenario: PropertyScenario,
) -> EligibilityResult:
    """
    Master eligibility check. Runs all layers in order.

    Layers are checked sequentially — a failure in an earlier layer
    does not prevent later layers from running, so the user sees
    ALL reasons they are ineligible in one pass, not one at a time.

    Returns an EligibilityResult with a full picture of eligibility,
    warnings, and loan limits.
    """
    all_reasons  = []
    all_warnings = []

    # Layer 1 — Citizenship
    citizenship_reasons, citizenship_warnings = _check_citizenship(couple, scenario)
    all_reasons  += citizenship_reasons
    all_warnings += citizenship_warnings

    # Layer 2 — Income ceiling
    all_reasons += _check_income_ceiling(couple, scenario)

    # Layer 3 — Ownership history
    ownership_reasons, ownership_warnings = _check_ownership_history(couple, scenario)
    all_reasons  += ownership_reasons
    all_warnings += ownership_warnings

    # Layer 4 — Loan eligibility and limits
    loan_reasons, loan_warnings, loan_limits = _check_loan_eligibility(couple, scenario)
    all_reasons  += loan_reasons
    all_warnings += loan_warnings

    is_eligible = len(all_reasons) == 0

    return EligibilityResult(
        is_eligible=is_eligible,
        reasons=all_reasons,
        warnings=all_warnings,
        max_loan_ltv=loan_limits.get("max_loan_ltv", 0.0),
        max_loan_msr=loan_limits.get("max_loan_msr", 0.0),
        max_loan_tdsr=loan_limits.get("max_loan_tdsr", 0.0),
        effective_max_loan=loan_limits.get("effective_max_loan", 0.0),
        monthly_instalment=loan_limits.get("monthly_instalment", 0.0),
    )
