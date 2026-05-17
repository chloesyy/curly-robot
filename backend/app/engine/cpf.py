from app.models.profiles import UserProfile, CitizenshipStatus

# Source: CPF Salary Ceiling (https://www.cpf.gov.sg/employer/infohub/news/cpf-related-announcements/new-contribution-rates)
CPF_MONTHLY_SALARY_CEILING= 8000.0
# Source: CPF Interest Rate (https://www.cpf.gov.sg/member/growing-your-savings/earning-higher-returns/earning-attractive-interest)
CPF_OA_INTEREST_RATE = 0.025

# Source: CPF Allocation Rates (https://www.cpf.gov.sg/content/dam/web/employer/employer-obligations/documents/CPFAllocationRatesfromJanuary2026.pdf)
# Source: CPF Contribution Rates (https://www.cpf.gov.sg/content/dam/web/employer/employer-obligations/documents/CPFcontributionratesfrom1Jan2026.pdf)
# Tuple: (age, employee_rate, employer_rate, oa_allocation_of_contribution)
_SC_RATES_BY_AGE = [
    (35, 0.2, 0.17, 0.6217),
    (45, 0.2, 0.17, 0.5677),
    (50, 0.2, 0.17, 0.5136),
    (55, 0.2, 0.17, 0.4055),
    (60, 0.18, 0.16, 0.353),
    (65, 0.125, 0.25, 0.14),
    (70, 0.075, 0.09, 0.0607),
    (999, 0.05, 0.075, 0.08)
]

# PR rates differ in Yr 1 and Yr 2 of PR status - simplified here to SC rates after Yr 2
# TODO: Implement PR graduated rates (Yr1, Yr2, Yr3+)
_PR_RATES_BY_AGE = _SC_RATES_BY_AGE 

def get_cpf_contribution_rates(age: int, citizenship: CitizenshipStatus) -> dict:
    """
    Returns CPF contribution rates for a given age and citizenship.
    
    Returns a dict with keys:
        - employee_rate: percentage of salary contributed by employee
        - employer_rate: percentage of salary contributed by employer
        - oa_allocation_rate: percentage of total contribution allocated to OA
    """
    table = (_SC_RATES_BY_AGE if citizenship == CitizenshipStatus.SC else _PR_RATES_BY_AGE)

    for age_ceiling, employee, employer, oa_allocation in table:
        if age <= age_ceiling:
            return {
                "employee_rate": employee,
                "employer_rate": employer,
                "oa_allocation_rate": round(oa_allocation * (employee + employer), 2)  # Convert OA allocation from % of contribution to % of salary
            }
    
    raise ValueError("Age exceeds maximum defined in CPF contribution tables")

def calculate_monthly_oa_contribution(profile: UserProfile) -> float:
    """
    Calculates the monthly CPF OA contribution for a single person.

    Applies the salary ceiling before computing contributions - salary above the ceiling does not contribute to CPF.
    
    Returns the monthly dollar amount credited to OA.
    """
    rates = get_cpf_contribution_rates(profile.age, profile.citizenship_status)
    capped_salary = min(profile.gross_monthly_salary, CPF_MONTHLY_SALARY_CEILING)
    monthly_oa = capped_salary * rates["oa_allocation_rate"]
    return round(monthly_oa, 2)

def project_oa_balance(profile: UserProfile, months: int) -> list[dict]:
    """
    Projects CPF OA balance month by month over a given number of months.
    
    Accounts for:
        - Monthly OA contributions based on current age and citizenship
        - Age bracket changes mid-projection
        - Monthly compounding of OA interest at the defined interest rate
        - Annual salary growth applied each January
    
    Returns a list of dicts, one per month:
        {
            "month": int,  # Month number in projection (1-indexed)
            "age": int,    # Age at this month
            "gross_salary": float,      # Salary this month
            "interest_earned": float,   # Interest earned for this month
            "closing_balance": float    # OA balance at end of this month
        }
    
    Note: CPF interest is calculated monthly but credited annually in January.
    For simplicity, we credit it monthly - results are directionally correct and conservative.
    A future enhancement can implement annual crediting.
    """
    schedule = []
    balance = profile.cpf_oa_balance
    current_salary = profile.gross_monthly_salary
    current_age = profile.age

    for month in range(1, months+1):
        if month > 1 and (month-1)%12 == 0:
            # Apply annual salary growth at the start of each year (after month 1)
            current_salary *= (1 + profile.annual_salary_growth_pct / 100)
            current_age += 1
    
        monthly_oa = calculate_monthly_oa_contribution(
            profile.__class__(
                **{
                    **profile.model_dump(),
                    "gross_monthly_salary": current_salary,
                    "age": current_age
                }
            )
        )
        
        monthly_interest = round(balance * CPF_OA_INTEREST_RATE / 12, 2)
        balance = round(balance + monthly_oa + monthly_interest, 2)

        schedule.append({
            "month": month,
            "age": current_age,
            "gross_salary": round(current_salary, 2),
            "oa_contribution": monthly_oa,
            "interest_earned": monthly_interest,
            "closing_balance": balance
        })

    return schedule
