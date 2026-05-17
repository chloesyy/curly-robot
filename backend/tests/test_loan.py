import pytest
from app.engine.loan import (
    calculate_monthly_instalment,
    generate_amortisation_schedule,
    calculate_max_loan_from_instalment,
    summarise_amortisation,
    MSR_LIMIT,
    TDSR_LIMIT
)

# -- Tests --
@pytest.mark.parametrize("principal,annual_interest_rate_pct,tenure_years,expected_instalment", [
    (120000, 0, 10, 1000),
    (300000, 2.6, 25, 1361.01),
    (750000, 2.0, 25, 3178.91)
])
def test_calculate_monthly_instalment(principal, annual_interest_rate_pct, tenure_years, expected_instalment):
    instalment = calculate_monthly_instalment(principal, annual_interest_rate_pct, tenure_years)
    assert instalment == expected_instalment

@pytest.mark.parametrize("max_monthly_instalment,annual_interest_rate_pct,tenure_years,expected_principal", [
    (1000, 0, 10, 120000),
    (1361.01, 2.6, 25, 300000),
    (3178.91, 2.0, 25, 750000)
])
def test_calculate_max_loan_from_instalment(max_monthly_instalment, annual_interest_rate_pct, tenure_years, expected_principal):
    principal = calculate_max_loan_from_instalment(max_monthly_instalment, annual_interest_rate_pct, tenure_years)
    assert principal <= expected_principal + 1 # Allow for rounding differences

    # Check that the functions are inverse
    instalment = calculate_monthly_instalment(principal, annual_interest_rate_pct, tenure_years)
    assert instalment == max_monthly_instalment

@pytest.mark.parametrize("principal,annual_interest_rate_pct,tenure_years", [
    (120000, 0, 10),
    (300000, 2.6, 25),
    (750000, 2.0, 25)
])
def test_generate_amortisation_schedule(principal, annual_interest_rate_pct, tenure_years):
    schedule = generate_amortisation_schedule(principal, annual_interest_rate_pct, tenure_years)
    assert len(schedule) == tenure_years * 12
    # Check first month details
    first_month = schedule[0]
    assert first_month["month"] == 1
    assert first_month["opening_balance"] == principal
    # Check last month details
    last_month = schedule[-1]
    assert last_month["closing_balance"] == 0.0
    # Check that interest and principal components sum to instalment each month
    for month in schedule:
        assert round(month["interest_component"] + month["principal_component"], 2) == month["instalment"]
    # Check that month 1 interest should be greater than month 2 interest
    assert schedule[0]["interest_component"] >= schedule[1]["interest_component"]
    # Principal repaid per month should grow over time
    assert schedule[0]["principal_component"] <= schedule[1]["principal_component"]

@pytest.mark.parametrize("principal,annual_interest_rate_pct,tenure_years,expected_summary", [
    (120000, 0, 10, {"total_paid": 120000, "total_interest_paid": 0, "total_principal_paid": 120000}),
    (300000, 2.6, 25, {"total_paid": 408302.38, "total_interest_paid": 108302.38, "total_principal_paid": 300000}),
    (750000, 2.0, 25, {"total_paid": 953672.01, "total_interest_paid": 203672.01, "total_principal_paid": 750000})
])
def test_summarise_amortisation(principal, annual_interest_rate_pct, tenure_years, expected_summary):
    schedule = generate_amortisation_schedule(principal, annual_interest_rate_pct, tenure_years)
    summary = summarise_amortisation(schedule)
    assert summary["total_paid"] == expected_summary["total_paid"]
    assert summary["total_interest_paid"] == expected_summary["total_interest_paid"]