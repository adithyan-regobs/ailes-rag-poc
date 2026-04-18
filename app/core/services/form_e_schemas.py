from pydantic import BaseModel, UUID4
from typing import Optional, List
from datetime import datetime


# Individual step data models
class GeneralInformationData(BaseModel):
    personalInfo: Optional[str] = ""
    personalInfoAdvisorComment: Optional[str] = ""
    relationshipStatus: Optional[str] = ""
    relationshipStatusAdvisorComment: Optional[str] = "" 
    relationshipDuration: Optional[str] = ""
    relationshipDurationAdvisorComment: Optional[str] = ""
    livingArrangements: Optional[str] = ""
    livingArrangementsAdvisorComment: Optional[str] = ""
    courtProceedings: Optional[str] = ""
    courtProceedingsAdvisorComment: Optional[str] = ""


class FinancialDetailsData(BaseModel):
    propertyOwnership: Optional[str] = ""
    propertyOwnershipAdvisorComment: Optional[str] = ""
    pensionsAssets: Optional[str] = ""
    pensionsAssetsAdvisorComment: Optional[str] = ""
    debtsLoans: Optional[str] = ""
    debtsLoansAdvisorComment: Optional[str] = ""
    currentIncome: Optional[str] = ""
    currentIncomeAdvisorComment: Optional[str] = ""
    monthlyExpenditure: Optional[str] = ""
    monthlyExpenditureAdvisorComment: Optional[str] = ""


class OtherInformationData(BaseModel):
    childrenDetails: Optional[str] = ""
    childrenDetailsAdvisorComment: Optional[str] = ""
    livingArrangements: Optional[str] = ""
    livingArrangementsAdvisorComment: Optional[str] = ""
    wellbeingNeeds: Optional[str] = ""
    wellbeingNeedsAdvisorComment: Optional[str] = ""
    culturalCircumstances: Optional[str] = ""
    culturalCircumstancesAdvisorComment: Optional[str] = ""


class SoughtOutcomeData(BaseModel):
    personalPriorities: Optional[str] = ""
    personalPrioritiesAdvisorComment: Optional[str] = ""
    urgentConcerns: Optional[str] = ""
    urgentConcernsAdvisorComment: Optional[str] = ""
    idealResolution: Optional[str] = ""
    idealResolutionAdvisorComment: Optional[str] = ""
    disputeResolution: Optional[str] = ""
    disputeResolutionAdvisorComment: Optional[str] = ""
    additionalInformation: Optional[str] = ""
    additionalInformationAdvisorComment: Optional[str] = ""


# Request models
class SubmitFormERequest(BaseModel):
    general_information: GeneralInformationData
    financial_details: FinancialDetailsData
    other_information: OtherInformationData
    sought_outcome: SoughtOutcomeData


# Response models
class FormEResponse(BaseModel):
    id: UUID4
    case_id: UUID4
    general_information: GeneralInformationData
    financial_details: FinancialDetailsData
    other_information: OtherInformationData
    sought_outcome: SoughtOutcomeData
    submitted_at: datetime
    created_at: datetime

    class Config:
        from_attributes = True


class FormEHistoryEntry(BaseModel):
    id: UUID4
    version: int
    submitted_at: Optional[datetime]
    user_name: str

    class Config:
        from_attributes = True


class FormEHistoryResponse(BaseModel):
    current_version: int
    history: List[FormEHistoryEntry]

    class Config:
        from_attributes = True


class FormEVersionResponse(BaseModel):
    version: int
    general_information: GeneralInformationData
    financial_details: FinancialDetailsData
    other_information: OtherInformationData
    sought_outcome: SoughtOutcomeData
    submitted_at: Optional[datetime]

    class Config:
        from_attributes = True