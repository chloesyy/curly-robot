# -- Policy constants --
HDB_LOAN_INTEREST_RATE_PCT = 2.6
MAX_LOAN_TENURE_HDB_YEARS = 30
MAX_LOAN_TENURE_BANK_YEARS = 35
MSR_LIMIT = 0.3
TDSR_LIMIT = 0.55

def calculate_monthly_instalment(
    principal: float,
    annual_interest_rate_pct: float,
    tenure_years: int
) -> float:
    """
    Calculates the monthly instalment for a loan using the annuity formula.
    
    Args:
        principal: The loan amount
        annual_interest_rate_pct: Annual interest rate in percentage (e.g., 2.6 for 2.6%)
        tenure_years: Loan tenure in years
    
    Returns:
        Monthly instalment amount
    """
    r = annual_interest_rate_pct / 100 / 12  # Monthly interest rate in decimal
    n = tenure_years * 12  # Total number of monthly payments
    
    if r == 0:  # Handle zero interest rate case
        return round(principal / n, 2)
    
    instalment = principal * r * (1 + r)**n / ((1 + r)**n - 1)
    return round(instalment, 2)

def generate_amortisation_schedule(
    principal: float,
    annual_interest_rate_pct: float,
    tenure_years: int
) -> list[dict]:
    """
    Generates an amortisation schedule for the loan.
    
    Returns a list of dicts, one per month:
        {
            "month":                int,    # Month number (1-indexed)
            "year":                 int,    # Year number (1-indexed)
            "opening_balance":      float,  # Loan balance at the start of the month
            "instalment":           float,  # Monthly instalment amount
            "interest_component":   float,  # Interest portion of the instalment for this month
            "principal_component":  float,  # Principal portion of the instalment for this month
            "closing_balance":      float   # Balance at the end of the month after payment
        }
    """
    r = annual_interest_rate_pct / 100 / 12  # Monthly interest rate in decimal
    n = tenure_years * 12  # Total number of monthly payments
    instalment = calculate_monthly_instalment(principal, annual_interest_rate_pct, tenure_years)
    
    schedule = []
    balance = principal
    
    for month in range(1, n+1):
        interest_component = round(balance * r, 2)
        principal_component = round(instalment - interest_component, 2)

        # Final month: clear any rounding issues to ensure loan is fully paid off
        if month == n:
            principal_component = balance
            instalment = round(interest_component + principal_component, 2)
        
        closing_balance = round(balance - principal_component, 2)
        
        schedule.append({
            "month": month,
            "year": (month - 1) // 12 + 1,
            "opening_balance": balance,
            "instalment": instalment,
            "interest_component": interest_component,
            "principal_component": principal_component,
            "closing_balance": max(closing_balance, 0.0)
        })
        
        balance = closing_balance

    return schedule

def calculate_max_loan_from_instalment(
    max_monthly_instalment: float,
    annual_interest_rate_pct: float,
    tenure_years: int
) -> float:
    """
    Inverse of PMT - given a maximum monthly payment, returns the maximum loan principal that payment can service.
    
    Used to derive the MSR/TDSR loan cap:
        1. Compute max instalment = effective_monthly_income * MSR_LIMIT
        2. Pass that into this function to get the max loan amount
    
    Args:
        max_monthly_instalment: The maximum monthly payment the borrower can afford
        annual_interest_rate_pct: Annual interest rate in percentage (e.g., 2.6 for 2.6%)
        tenure_years: Loan tenure in years
    
    Returns:
        Maximum loan principal in SGD, rounded to nearest dollar.
    """
    r = annual_interest_rate_pct / 100 / 12  # Monthly interest rate in decimal
    n = tenure_years * 12  # Total number of monthly payments
    
    if r == 0:  # Handle zero interest rate case
        return round(max_monthly_instalment * n, 0)
    
    principal = max_monthly_instalment * ((1 + r)**n - 1) / (r * (1 + r)**n)
    return round(principal, 0)

def summarise_amortisation(schedule: list[dict]) -> dict:
    """
    Produces a high-level summary from a full amortisation schhedule.
    
    Useful for displaying to the user without overwhelming them with 300 rows of monthly data.
    """
    total_paid = sum(row["instalment"] for row in schedule)
    total_interest = sum(row["interest_component"] for row in schedule)
    principal = schedule[0]["opening_balance"]

    return {
        "principal": round(principal, 2),
        "total_paid": round(total_paid, 2),
        "total_interest_paid": round(total_interest, 2),
        "interest_as_pct_of_principal": round((total_interest/principal) * 100, 1),
        "tenure_months": len(schedule),
        "tenure_years": len(schedule) // 12
    }
