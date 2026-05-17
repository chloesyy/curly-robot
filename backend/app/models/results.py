from pydantic import BaseModel
from typing import List, Optional
from datetime import date


class Grant(BaseModel):
    name: str
    amount: float
    is_eligible: bool
    ineligibility_reason: Optional[str] = None

class PaymentEvent(BaseModel):
    event_name: str
    estimated_date: str
    cash_required: float
    cpf_required: float
    description: str

class DownpaymentBreakdown(BaseModel):
    total_downpayment: float
    minimum_cash_required: float
    cpf_usable: float

class PlanResult(BaseModel):
    # Eligibility
    is_eligible: bool
    eligibility_flags: List[str]

    # Grants
    grants: List[Grant]
    total_grant_amount: float
    
    # Loan
    max_loan_amount: float
    monthly_instalment: float
    total_interest_paid: float
    
    # Affordability
    downpayment: DownpaymentBreakdown
    cash_needed_at_keys: float
    cpf_needed_at_keys: float
    projected_cpf_at_keys: float
    cash_shortfall_or_surplus: float
    cpf_shortfall_or_surplus: float
    
    # Timeline
    payment_timeline: List[PaymentEvent]