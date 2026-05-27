from enum import Enum
from pydantic import BaseModel, Field, model_validator
from typing import Optional


class CitizenshipStatus(str, Enum):
    SC = "SC"
    PR = "PR"
    FOREIGNER = "FOREIGNER"

class MaritalStatus(str, Enum):
    SINGLE = "SINGLE"
    MARRIED = "MARRIED"
    ENGAGED = "ENGAGED"
    DIVORCED = "DIVORCED"
    WIDOWED = "WIDOWED"

class UserProfile(BaseModel):
    name: str
    age: int = Field(ge=21, le=65)
    citizenship_status: CitizenshipStatus
    marital_status: MaritalStatus
    is_first_timer: bool
    
    # Income
    gross_monthly_salary: float = Field(ge=0)
    annual_bonus_months: float = Field(default=0.0, ge=0, le=24)
    annual_salary_growth_pct: float = Field(default=3.0, ge=0, le=20)

    # Assets
    cpf_oa_balance: float = Field(default=0.0, ge=0)
    current_cash_savings: float = Field(default=0.0, ge=0)
    monthly_cash_savings: float = Field(default=0.0, ge=0)

    # Property history
    existing_property_count: int = Field(default=0, ge=0)

    @property
    def effective_monthly_income_for_loan(self) -> float:
        """
        Total annual income (salary + bonus) divided by 12, with a conservative 70% multiplier on bonus.
        Used for MSR and TDSR calculations, not income ceiling checks.
        """
        annual_salary = self.gross_monthly_salary * 12
        annual_bonus = self.gross_monthly_salary * self.annual_bonus_months * 0.7  # Conservative bonus multiplier
        return (annual_salary + annual_bonus) / 12

class CoupleProfile(BaseModel):
    partner_1: UserProfile
    partner_2: Optional[UserProfile] = None
    
    @property
    def combined_gross_monthly_salary(self) -> float:
        p2_salary = self.partner_2.gross_monthly_salary if self.partner_2 else 0.0
        return self.partner_1.gross_monthly_salary + p2_salary

    @property
    def combined_effective_monthly_income_for_loan(self) -> float:
        p2_effective_income = self.partner_2.effective_monthly_income_for_loan if self.partner_2 else 0.0
        return self.partner_1.effective_monthly_income_for_loan + p2_effective_income
    
    @property
    def combined_cpf_oa_balance(self) -> float:
        p2_cpf = self.partner_2.cpf_oa_balance if self.partner_2 else 0.0
        return self.partner_1.cpf_oa_balance + p2_cpf
    
    @property
    def combined_current_cash_savings(self) -> float:
        p2_cash = self.partner_2.current_cash_savings if self.partner_2 else 0.0
        return self.partner_1.current_cash_savings + p2_cash


class PropertyType(str, Enum):
    BTO = "BTO"
    RESALE_HDB = "RESALE_HDB"
    EC = "EC"
    NEW_CONDO = "NEW_CONDO"
    RESALE_CONDO = "RESALE_CONDO"

class FlatType(str, Enum):
    TWO_ROOM = "2R"
    THREE_ROOM = "3R"
    FOUR_ROOM = "4R"
    FIVE_ROOM = "5R"
    EXECUTIVE = "EA"

class LoanType(str, Enum):
    HDB = "HDB"
    BANK = "BANK"

class PropertyScenario(BaseModel):
    property_type: PropertyType
    flat_type: Optional[FlatType] = None  # Only relevant for HDB
    purchase_price: float = Field(gt=0)
    location: str
    expected_completion_year: int = Field(ge=2024, le=2040)
    loan_type: LoanType
    loan_tenure_years: int = Field(ge=5, le=30)
    interest_rate_pct: float = Field(ge=0.0, le=10.0, default=2.6)

    # -- Derived helpers --
    
    @property
    def is_hdb_scheme(self) -> bool:
        """HDB or EC - subject to HDB eligibility rules and income ceilings."""
        return self.property_type in {
            PropertyType.BTO,
            PropertyType.RESALE_HDB,
            PropertyType.EC
        }
    
    @property
    def is_private(self) -> bool:
        return self.property_type in {
            PropertyType.NEW_CONDO,
            PropertyType.RESALE_CONDO
        }
    
    @property
    def is_new_launch(self) -> bool:
        """New launch properties (BTO, EC, New Condo) have different grant eligibility and timelines."""
        return self.property_type in {
            PropertyType.BTO,
            PropertyType.EC,
            PropertyType.NEW_CONDO
        }
    
    @property
    def is_resale(self) -> bool:
        return self.property_type in {
            PropertyType.RESALE_HDB,
            PropertyType.RESALE_CONDO
        }
    
    @property
    def grants_applicable(self) -> bool:
        """Only HDB and EC are eligible for grants."""
        return self.property_type in {
            PropertyType.BTO,
            PropertyType.RESALE_HDB,
            PropertyType.EC
        }
    
    @property
    def hdb_loan_eligible(self) -> bool:
        """Only BTO and Resale HDB are eligible for HDB loans."""
        return self.property_type in {
            PropertyType.BTO,
            PropertyType.RESALE_HDB
        }
    
    @property
    def ltv_limit(self) -> float:
        return 0.75
    
    @property
    def absd_applicable(self) -> bool:
        """ABSD is applicable for private properties."""
        return self.is_private
    
    @model_validator(mode="after")
    def validate_loan_type_for_property(self) -> "PropertyScenario":
        """
        EC and private property cannot use HDB loan.
        """
        if self.property_type in {
            PropertyType.EC,
            PropertyType.NEW_CONDO,
            PropertyType.RESALE_CONDO
        } and self.loan_type == LoanType.HDB:
            raise ValueError(f"{self.property_type} cannot use HDB loan. Please select a bank loan.")
        return self