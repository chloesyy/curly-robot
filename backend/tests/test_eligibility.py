# backend/tests/test_eligibility.py

import pytest
from app.engine.eligibility import (
    _check_citizenship,
    _check_income_ceiling,
    _check_ownership_history,
    _check_loan_eligibility,
    check_eligibility,
    INCOME_CEILING_HDB,
    INCOME_CEILING_EC,
)
from app.models.profiles import (
    CoupleProfile, UserProfile, PropertyScenario,
    CitizenshipStatus, MaritalStatus,
    PropertyType, FlatType, LoanType,
)

SC        = CitizenshipStatus.SC
PR        = CitizenshipStatus.PR
FOREIGNER = CitizenshipStatus.FOREIGNER


# ── Fixtures ──────────────────────────────────────────────────────────────────

def make_user(
    name="Alice",
    age=28,
    citizenship=SC,
    salary=5000.0,
    existing_properties=0,
    **kwargs,
) -> UserProfile:
    return UserProfile(
        name=name,
        age=age,
        citizenship_status=citizenship,
        marital_status=MaritalStatus.MARRIED,
        is_first_timer=True,
        gross_monthly_salary=salary,
        annual_bonus_months=1.0,
        annual_salary_growth_pct=3.0,
        cpf_oa_balance=20000.0,
        current_cash_savings=30000.0,
        monthly_cash_savings=1500.0,
        existing_property_count=existing_properties,
        **kwargs,
    )


def make_couple(p1=None, p2=None) -> CoupleProfile:
    return CoupleProfile(
        partner_1=p1 or make_user("Alice"),
        partner_2=p2 or make_user("Bob"),
    )


def make_scenario(
    property_type=PropertyType.BTO,
    purchase_price=450_000,
    loan_type=LoanType.HDB,
    interest_rate_pct=2.6,
    **kwargs,
) -> PropertyScenario:
    return PropertyScenario(
        property_type=property_type,
        flat_type=FlatType.FOUR_ROOM,
        purchase_price=purchase_price,
        location="Tengah",
        expected_completion_year=2028,
        loan_type=loan_type,
        loan_tenure_years=25,
        interest_rate_pct=interest_rate_pct,
        **kwargs,
    )


# ── Unit: _check_citizenship ──────────────────────────────────────────────────
# Calls _check_citizenship directly.
# expected_reasons_empty: True means no ineligibility reasons returned.
# check_reason: substring expected in reasons if ineligible.
# check_warning: substring expected in warnings if eligible with caveats.

@pytest.mark.parametrize("p1_citizenship, p2_citizenship, age, property_type, loan_type, purchase_price, interest_rate, expected_reasons_empty, check_reason, check_warning", [
    # BTO — couple
    (SC,        SC,        28, PropertyType.BTO,        LoanType.HDB,  450_000,   2.6, True,  None,                  None),
    (SC,        PR,        28, PropertyType.BTO,        LoanType.HDB,  450_000,   2.6, True,  None,                  None),
    (PR,        SC,        28, PropertyType.BTO,        LoanType.HDB,  450_000,   2.6, True,  None,                  None),
    (PR,        PR,        28, PropertyType.BTO,        LoanType.HDB,  450_000,   2.6, False, "Citizen",             None),
    (SC,        FOREIGNER, 30, PropertyType.BTO,        LoanType.HDB,  450_000,   2.6, False, "35",                  None),
    (SC,        FOREIGNER, 35, PropertyType.BTO,        LoanType.HDB,  450_000,   2.6, True,  None,                  "Non-Citizen Spouse Scheme"),
    # BTO — single
    (SC,        None,      35, PropertyType.BTO,        LoanType.HDB,  450_000,   2.6, True,  None,                  None),
    (SC,        None,      34, PropertyType.BTO,        LoanType.HDB,  450_000,   2.6, False, "35",                  None),
    (PR,        None,      35, PropertyType.BTO,        LoanType.HDB,  450_000,   2.6, False, "Citizen",             None),
    # EC — couple
    (SC,        SC,        28, PropertyType.EC,         LoanType.BANK, 900_000,   3.5, True,  None,                  None),
    (SC,        PR,        28, PropertyType.EC,         LoanType.BANK, 900_000,   3.5, True,  None,                  None),
    (PR,        PR,        28, PropertyType.EC,         LoanType.BANK, 900_000,   3.5, False, "Citizen",             None),
    (SC,        FOREIGNER, 35, PropertyType.EC,         LoanType.BANK, 900_000,   3.5, False, "Permanent Residents", None),
    # EC — single
    (SC,        None,      35, PropertyType.EC,         LoanType.BANK, 900_000,   3.5, False, "two applicants",      None),
    # Resale HDB — couple
    (SC,        SC,        28, PropertyType.RESALE_HDB, LoanType.HDB,  450_000,   2.6, True,  None,                  None),
    (SC,        PR,        28, PropertyType.RESALE_HDB, LoanType.HDB,  450_000,   2.6, True,  None,                  None),
    (SC,        FOREIGNER, 28, PropertyType.RESALE_HDB, LoanType.HDB,  450_000,   2.6, True,  None,                  None),
    (PR,        PR,        28, PropertyType.RESALE_HDB, LoanType.BANK, 450_000,   3.5, True,  None,                  None),
    (PR,        FOREIGNER, 28, PropertyType.RESALE_HDB, LoanType.BANK, 450_000,   3.5, False, "Permanent Residents", None),
    # Resale HDB — single
    (SC,        None,      35, PropertyType.RESALE_HDB, LoanType.HDB,  450_000,   2.6, True,  None,                  None),
    (SC,        None,      34, PropertyType.RESALE_HDB, LoanType.HDB,  450_000,   2.6, False, "35",                  None),
    (PR,        None,      35, PropertyType.RESALE_HDB, LoanType.BANK, 450_000,   3.5, False, "Citizen",             None),
    # Private — no restriction
    (FOREIGNER, FOREIGNER, 28, PropertyType.NEW_CONDO,  LoanType.BANK, 1_200_000, 3.5, True,  None,                  None),
])
def test__check_citizenship(
    p1_citizenship, p2_citizenship, age, property_type,
    loan_type, purchase_price, interest_rate,
    expected_reasons_empty, check_reason, check_warning,
):
    p1 = make_user(name="P1", citizenship=p1_citizenship, age=age)
    p2 = make_user(name="P2", citizenship=p2_citizenship) if p2_citizenship else None
    couple   = CoupleProfile(partner_1=p1, partner_2=p2)
    scenario = make_scenario(
        property_type=property_type,
        loan_type=loan_type,
        purchase_price=purchase_price,
        interest_rate_pct=interest_rate,
    )

    reasons, warnings = _check_citizenship(couple, scenario)

    assert (len(reasons) == 0) == expected_reasons_empty
    if check_reason:
        assert any(check_reason in r for r in reasons)
    if check_warning:
        assert any(check_warning in w for w in warnings)


# ── Unit: _check_income_ceiling ───────────────────────────────────────────────
# Calls _check_income_ceiling directly.
# Only income and property type vary — citizenship is always valid SC+SC.

@pytest.mark.parametrize("p1_salary, p2_salary, property_type, loan_type, purchase_price, interest_rate, expected_reasons_empty, check_reason", [
    # BTO ceiling: $14,000
    (7000.0, 7000.0, PropertyType.BTO,        LoanType.HDB,  450_000,   2.6, True,  None),             # exactly at ceiling
    (7000.0, 7001.0, PropertyType.BTO,        LoanType.HDB,  450_000,   2.6, False, "income ceiling"), # $1 over ceiling
    (8000.0, 7000.0, PropertyType.BTO,        LoanType.HDB,  450_000,   2.6, False, "income ceiling"), # over ceiling
    # EC ceiling: $16,000
    (8000.0, 7000.0, PropertyType.EC,         LoanType.BANK, 900_000,   3.5, True,  None),             # under EC ceiling
    (8000.0, 8000.0, PropertyType.EC,         LoanType.BANK, 900_000,   3.5, True,  None),             # exactly at EC ceiling
    (9000.0, 8000.0, PropertyType.EC,         LoanType.BANK, 900_000,   3.5, False, "income ceiling"), # over EC ceiling
    # Private — no ceiling
    (9000.0, 8000.0, PropertyType.NEW_CONDO,  LoanType.BANK, 1_200_000, 3.5, True,  None),
    (9000.0, 8000.0, PropertyType.RESALE_CONDO,LoanType.BANK,1_200_000, 3.5, True,  None),
])
def test__check_income_ceiling(
    p1_salary, p2_salary, property_type, loan_type,
    purchase_price, interest_rate, expected_reasons_empty, check_reason,
):
    couple   = make_couple(
        p1=make_user(salary=p1_salary),
        p2=make_user(salary=p2_salary),
    )
    scenario = make_scenario(
        property_type=property_type,
        loan_type=loan_type,
        purchase_price=purchase_price,
        interest_rate_pct=interest_rate,
    )

    reasons = _check_income_ceiling(couple, scenario)

    assert (len(reasons) == 0) == expected_reasons_empty
    if check_reason:
        assert any(check_reason in r for r in reasons)


# ── Unit: _check_ownership_history ───────────────────────────────────────────
# Calls _check_ownership_history directly.
# Varies existing property count and property type.

@pytest.mark.parametrize("p1_properties, p2_properties, property_type, loan_type, purchase_price, interest_rate, expected_reasons_empty, check_reason, check_warning", [
    # HDB — any existing property blocks purchase
    (0, 0, PropertyType.BTO,          LoanType.HDB,  450_000,   2.6, True,  None,      None),
    (1, 0, PropertyType.BTO,          LoanType.HDB,  450_000,   2.6, False, "dispose", None),
    (0, 1, PropertyType.BTO,          LoanType.HDB,  450_000,   2.6, False, "dispose", None),
    (1, 0, PropertyType.RESALE_HDB,   LoanType.HDB,  450_000,   2.6, False, "dispose", None),
    (1, 0, PropertyType.EC,           LoanType.BANK, 900_000,   3.5, False, "dispose", None),
    # Private — existing property is a warning (ABSD), not a block
    (0, 0, PropertyType.NEW_CONDO,    LoanType.BANK, 1_200_000, 3.5, True,  None,      None),
    (1, 0, PropertyType.NEW_CONDO,    LoanType.BANK, 1_200_000, 3.5, True,  None,      "ABSD"),
    (0, 0, PropertyType.RESALE_CONDO, LoanType.BANK, 1_200_000, 3.5, True,  None,      None),
    (1, 0, PropertyType.RESALE_CONDO, LoanType.BANK, 1_200_000, 3.5, True,  None,      "ABSD"),
])
def test__check_ownership_history(
    p1_properties, p2_properties, property_type, loan_type,
    purchase_price, interest_rate, expected_reasons_empty, check_reason, check_warning,
):
    couple   = make_couple(
        p1=make_user(existing_properties=p1_properties),
        p2=make_user(existing_properties=p2_properties),
    )
    scenario = make_scenario(
        property_type=property_type,
        loan_type=loan_type,
        purchase_price=purchase_price,
        interest_rate_pct=interest_rate,
    )

    reasons, warnings = _check_ownership_history(couple, scenario)

    assert (len(reasons) == 0) == expected_reasons_empty
    if check_reason:
        assert any(check_reason in r for r in reasons)
    if check_warning:
        assert any(check_warning in w for w in warnings)


# ── Unit: _check_loan_eligibility ─────────────────────────────────────────────
# Calls _check_loan_eligibility directly.
# Verifies loan limits are computed correctly and MSR is respected.

@pytest.mark.parametrize("p1_salary, p2_salary, purchase_price, loan_type, interest_rate, expected_reasons_empty, check_msr", [
    # MSR should be the binding constraint at low incomes
    (3000.0, 3000.0, 500_000, LoanType.HDB,  2.6, True, True),
    (2000.0, 2000.0, 500_000, LoanType.HDB,  2.6, True, True),
    (5000.0, 5000.0, 450_000, LoanType.HDB,  2.6, True, True),
    # Bank loan — MSR does not apply, only TDSR
    (5000.0, 5000.0, 900_000, LoanType.BANK, 3.5, True, False),
])
def test__check_loan_eligibility(
    p1_salary, p2_salary, purchase_price, loan_type,
    interest_rate, expected_reasons_empty, check_msr,
):
    couple   = make_couple(
        p1=make_user(salary=p1_salary),
        p2=make_user(salary=p2_salary),
    )
    scenario = make_scenario(
        purchase_price=purchase_price,
        loan_type=loan_type,
        interest_rate_pct=interest_rate,
        property_type=PropertyType.BTO if loan_type == LoanType.HDB else PropertyType.NEW_CONDO,
    )

    reasons, warnings, loan_limits = _check_loan_eligibility(couple, scenario)

    assert (len(reasons) == 0) == expected_reasons_empty

    if check_msr:
        effective_income = couple.combined_effective_monthly_income_for_loan
        instalment       = loan_limits.get("monthly_instalment", 0.0)
        assert instalment <= effective_income * 0.30 + 1   # +$1 rounding tolerance


# ── Integration: check_eligibility ───────────────────────────────────────────
# Verifies all four layers compose correctly into a single result.
# Does not re-test every edge case — those are covered by the unit tests above.

@pytest.mark.parametrize("p1_salary, p2_salary, p1_citizenship, p2_citizenship, p1_properties, property_type, loan_type, purchase_price, interest_rate, expected_eligible", [
    # Happy path — SC couple, within ceiling, no existing property
    (5000.0, 5000.0, SC, SC, 0, PropertyType.BTO,        LoanType.HDB,  450_000,   2.6, True),
    # Fails citizenship only
    (5000.0, 5000.0, PR, PR, 0, PropertyType.BTO,        LoanType.HDB,  450_000,   2.6, False),
    # Fails income ceiling only
    (8000.0, 7000.0, SC, SC, 0, PropertyType.BTO,        LoanType.HDB,  450_000,   2.6, False),
    # Fails ownership only
    (5000.0, 5000.0, SC, SC, 1, PropertyType.BTO,        LoanType.HDB,  450_000,   2.6, False),
    # Fails multiple layers — all reasons should be reported
    (8000.0, 7000.0, PR, PR, 1, PropertyType.BTO,        LoanType.HDB,  450_000,   2.6, False),
    # EC — SC + PR couple, under ceiling, no existing property
    (6000.0, 6000.0, SC, PR, 0, PropertyType.EC,         LoanType.BANK, 900_000,   3.5, True),
    # Private — no citizenship or income restriction
    (9000.0, 9000.0, SC, SC, 0, PropertyType.NEW_CONDO,  LoanType.BANK, 1_200_000, 3.5, True),
])
def test_check_eligibility(
    p1_salary, p2_salary, p1_citizenship, p2_citizenship,
    p1_properties, property_type, loan_type,
    purchase_price, interest_rate, expected_eligible,
):
    couple   = make_couple(
        p1=make_user(salary=p1_salary, citizenship=p1_citizenship, existing_properties=p1_properties),
        p2=make_user(salary=p2_salary, citizenship=p2_citizenship),
    )
    scenario = make_scenario(
        property_type=property_type,
        loan_type=loan_type,
        purchase_price=purchase_price,
        interest_rate_pct=interest_rate,
    )

    result = check_eligibility(couple, scenario)

    assert result.is_eligible == expected_eligible