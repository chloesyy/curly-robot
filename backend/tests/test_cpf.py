import pytest
from app.engine.cpf import (
    get_cpf_contribution_rates,
    calculate_monthly_oa_contribution,
    project_oa_balance,
    CPF_MONTHLY_SALARY_CEILING
)
from app.models.profiles import (
    UserProfile,
    CitizenshipStatus,
    MaritalStatus
)

# -- Fixtures -- 

def make_profile(**overrides) -> UserProfile:
    defaults = dict(
        name="Test User",
        age=26,
        citizenship_status=CitizenshipStatus.SC,
        marital_status=MaritalStatus.ENGAGED,
        is_first_timer=True,
        gross_monthly_salary=5000.0,
        annual_bonus_months=3.0,
        annual_salary_growth_pct=3.0,
        cpf_oa_balance=10000.0,
        current_cash_savings=10000.0,
        monthly_cash_savings=1000.0,
        existing_property_count=0
    )
    defaults.update(overrides)
    return UserProfile(**defaults)

# -- Tests --

@pytest.mark.parametrize("age,citizenship,expected_rates", [
    (26, CitizenshipStatus.SC, {"employee_rate": 0.20, "employer_rate": 0.17, "oa_allocation_rate": 0.23}),
    (35, CitizenshipStatus.SC, {"employee_rate": 0.20, "employer_rate": 0.17, "oa_allocation_rate": 0.23}),
    (45, CitizenshipStatus.SC, {"employee_rate": 0.20, "employer_rate": 0.17, "oa_allocation_rate": 0.21}),
    (55, CitizenshipStatus.SC, {"employee_rate": 0.20, "employer_rate": 0.17, "oa_allocation_rate": 0.15}),
    (65, CitizenshipStatus.SC, {"employee_rate": 0.125, "employer_rate": 0.25, "oa_allocation_rate": 0.05}),
    (26, CitizenshipStatus.PR, {"employee_rate": 0.20, "employer_rate": 0.17, "oa_allocation_rate": 0.23}),
])
def test_get_cpf_contribution_rates(age, citizenship, expected_rates):
    rates = get_cpf_contribution_rates(age, citizenship)
    assert rates["employee_rate"] == expected_rates["employee_rate"]
    assert rates["employer_rate"] == expected_rates["employer_rate"]
    assert rates["oa_allocation_rate"] == expected_rates["oa_allocation_rate"]

@pytest.mark.parametrize("age,gross_salary,expected_oa", [
    (26, 5000.0, 1150.00),
    (26, 10000.0, 1840.00),
    (26, 8000.0, 1840.00)
])
def test_calculate_monthly_oa_contribution(age, gross_salary, expected_oa):
    profile = make_profile(age=age, gross_monthly_salary=gross_salary)
    monthly_oa = calculate_monthly_oa_contribution(profile)
    assert monthly_oa == expected_oa

def test_project_oa_balance():
    profile = make_profile()
    projection = project_oa_balance(profile, months=24)
    
    # Check that we have 12 months of projections
    assert len(projection) == 24
    
    # Check that OA balance increases each month due to contributions and interest
    for i in range(1, len(projection)):
        assert projection[i]["closing_balance"] > projection[i-1]["closing_balance"]
    
    # Check first month projection against expected contribution + interest
    first_month = projection[0]
    expected_first_month_oa = profile.cpf_oa_balance + 1610.00  # Initial balance + first month contribution (based on test profile)
    assert first_month["oa_contribution"] == 1610.00
    assert first_month["interest_earned"] == round(60000.00 * 0.025 / 12, 2)
    assert first_month["closing_balance"] == round(60000 + 1610 + first_month["interest_earned"], 2)
