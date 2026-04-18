# Form E Data Collection API Design Document (Submit-Only Approach)

## Overview
Form E is a financial disclosure form used in UK divorce proceedings. This document outlines the design for storing and managing Form E data in the Winuyar platform, where each Form E is associated with a legal case.

## Key Design Decisions

### Submit-Only Approach
- Form E data is only saved to database upon submission
- No intermediate saves or auto-saves to database
- Frontend manages all draft state until submission
- Version history is maintained only for submitted versions
- Previous versions are archived before updating current form

## Data Structure Analysis

### Form Steps and Fields
Based on the frontend components, Form E consists of 4 steps:

1. **General Information**
   - personalInfo (names, ages, residences)
   - occupation (employment details)
   - children (details about children)
   - healthState (health conditions)
   - educationalArrangements (education plans)

2. **Financial Details**
   - income (financial situation overview)
   - expenses (mortgage details)
   - assets (properties and assets)
   - debts (bank account values)
   - financialConcerns (investments details)

3. **Other Information**
   - additionalDetails (investment income)
   - relevantDocuments (capital tax/liabilities)
   - specialCircumstances (state benefits)
   - otherIncome (additional income sources)
   - additionalInfo (miscellaneous)

4. **Sought Outcome**
   - desiredOutcome (court requests)
   - timeline (family home decisions)
   - priorities (property transfers)
   - additionalInfo (order dismissals)
   - additionalRequests (other court requests)

## Database Design

### Simplified Table Structure
```sql
-- Main table: current submitted version only
CREATE TABLE form_e_submissions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    case_id UUID NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id),
    
    -- Form data stored as JSONB
    general_information JSONB DEFAULT '{}',
    financial_details JSONB DEFAULT '{}',
    other_information JSONB DEFAULT '{}',
    sought_outcome JSONB DEFAULT '{}',
    
    -- Submission tracking
    submitted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- History table: previous submitted versions
CREATE TABLE form_e_history (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    form_e_id UUID NOT NULL REFERENCES form_e_submissions(id) ON DELETE CASCADE,
    version INTEGER NOT NULL,
    user_id UUID NOT NULL REFERENCES users(id),
    
    -- Snapshot of previous version
    general_information JSONB,
    financial_details JSONB,
    other_information JSONB,
    sought_outcome JSONB,
    
    submitted_at TIMESTAMP
);

-- Indexes for performance
CREATE INDEX idx_form_e_case_id ON form_e_submissions(case_id);
CREATE INDEX idx_form_e_user_id ON form_e_submissions(user_id);
CREATE INDEX idx_form_e_history_form_id ON form_e_history(form_e_id);
CREATE INDEX idx_form_e_history_version ON form_e_history(form_e_id, version);

-- Ensure one Form E per case
CREATE UNIQUE INDEX idx_form_e_unique_case ON form_e_submissions(case_id);
```

## API Design

### Endpoints

#### 1. Get Current Form E Data
```
GET /api/v1/cases/{case_id}/form-e
```
Returns current submitted form data (empty if never submitted)

#### 2. Submit Form E
```
POST /api/v1/cases/{case_id}/form-e/submit
```
Submits complete form data. Archives previous version if exists.

#### 3. Get Form E History
```
GET /api/v1/cases/{case_id}/form-e/history
```
Returns all previous submitted versions

#### 4. Get Specific Version
```
GET /api/v1/cases/{case_id}/form-e/history/{version}
```
Returns form data at specific version

### Request/Response Models

```python
# Pydantic models for each step
class GeneralInformationData(BaseModel):
    personalInfo: Optional[str] = ""
    occupation: Optional[str] = ""
    children: Optional[str] = ""
    healthState: Optional[str] = ""
    educationalArrangements: Optional[str] = ""

class FinancialDetailsData(BaseModel):
    income: Optional[str] = ""
    expenses: Optional[str] = ""
    assets: Optional[str] = ""
    debts: Optional[str] = ""
    financialConcerns: Optional[str] = ""

class OtherInformationData(BaseModel):
    additionalDetails: Optional[str] = ""
    relevantDocuments: Optional[str] = ""
    specialCircumstances: Optional[str] = ""
    otherIncome: Optional[str] = ""
    additionalInfo: Optional[str] = ""

class SoughtOutcomeData(BaseModel):
    desiredOutcome: Optional[str] = ""
    timeline: Optional[str] = ""
    priorities: Optional[str] = ""
    additionalInfo: Optional[str] = ""
    additionalRequests: Optional[str] = ""

# Request models
class SubmitFormERequest(BaseModel):
    general_information: GeneralInformationData
    financial_details: FinancialDetailsData
    other_information: OtherInformationData
    sought_outcome: SoughtOutcomeData

# Response models
class FormEResponse(BaseModel):
    id: UUID
    case_id: UUID
    general_information: GeneralInformationData
    financial_details: FinancialDetailsData
    other_information: OtherInformationData
    sought_outcome: SoughtOutcomeData
    submitted_at: datetime
    created_at: datetime

class FormEHistoryEntry(BaseModel):
    id: UUID
    version: int
    submitted_at: datetime
    user_name: str

class FormEHistoryResponse(BaseModel):
    current_version: int
    history: List[FormEHistoryEntry]

class FormEVersionResponse(BaseModel):
    version: int
    general_information: GeneralInformationData
    financial_details: FinancialDetailsData
    other_information: OtherInformationData
    sought_outcome: SoughtOutcomeData
    submitted_at: datetime
```

## Implementation Steps

### Step 1: Create Database Migration
1. Create new Alembic migration file
2. Define both `form_e_submissions` and `form_e_history` tables
3. Add necessary indexes and constraints
4. Test migration up and down

### Step 2: Create SQLModel Models
1. Create `app/models/form_e.py`
```python
from sqlmodel import SQLModel, Field, Column, Relationship
from sqlalchemy.dialects.postgresql import UUID as pgUUID, JSONB
from typing import Optional, Dict, Any, List
from datetime import datetime
import uuid

class FormESubmission(SQLModel, table=True):
    __tablename__ = "form_e_submissions"
    
    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(pgUUID(as_uuid=True), primary_key=True)
    )
    case_id: uuid.UUID = Field(
        sa_column=Column(pgUUID(as_uuid=True), nullable=False)
    )
    user_id: uuid.UUID = Field(
        sa_column=Column(pgUUID(as_uuid=True), nullable=False)
    )
    
    # JSONB fields
    general_information: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False, default={})
    )
    financial_details: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False, default={})
    )
    other_information: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False, default={})
    )
    sought_outcome: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False, default={})
    )
    
    # Timestamps
    submitted_at: datetime = Field(default_factory=datetime.utcnow)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    
    # Relationships
    history: List["FormEHistory"] = Relationship(back_populates="form_e")

class FormEHistory(SQLModel, table=True):
    __tablename__ = "form_e_history"
    
    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(pgUUID(as_uuid=True), primary_key=True)
    )
    form_e_id: uuid.UUID = Field(
        sa_column=Column(pgUUID(as_uuid=True), nullable=False)
    )
    version: int = Field(nullable=False)
    user_id: uuid.UUID = Field(
        sa_column=Column(pgUUID(as_uuid=True), nullable=False)
    )
    
    # Snapshot fields
    general_information: Dict[str, Any] = Field(
        sa_column=Column(JSONB, nullable=True)
    )
    financial_details: Dict[str, Any] = Field(
        sa_column=Column(JSONB, nullable=True)
    )
    other_information: Dict[str, Any] = Field(
        sa_column=Column(JSONB, nullable=True)
    )
    sought_outcome: Dict[str, Any] = Field(
        sa_column=Column(JSONB, nullable=True)
    )
    
    submitted_at: Optional[datetime] = None
    
    # Relationships
    form_e: FormESubmission = Relationship(back_populates="history")
```

### Step 3: Create Repository Layer
1. Create `app/database/repositories/form_e_repository.py`
2. Implement operations:
   - `get_by_case_id()`
   - `submit_form()`
   - `create_history_entry()`
   - `get_history()`
   - `get_version()`

### Step 4: Create Service Layer
1. Create `app/core/services/form_e_service.py`
```python
class FormEService:
    def __init__(self, repository: FormERepository):
        self.repository = repository
    
    async def submit_form(
        self,
        case_id: UUID,
        form_data: SubmitFormERequest,
        user: User
    ) -> FormEResponse:
        """Submit complete form data"""
        
        # Check permissions
        if not self._can_edit(user, case_id):
            raise PermissionError("You don't have permission to edit this form")
        
        # Get existing form if any
        existing_form = self.repository.get_by_case_id(case_id)
        
        if existing_form:
            # Archive current version to history
            next_version = await self._get_next_version(existing_form.id)
            await self.repository.create_history_entry(
                form_e_id=existing_form.id,
                version=next_version,
                user_id=existing_form.user_id,
                snapshot={
                    'general_information': existing_form.general_information,
                    'financial_details': existing_form.financial_details,
                    'other_information': existing_form.other_information,
                    'sought_outcome': existing_form.sought_outcome
                },
                submitted_at=existing_form.submitted_at
            )
            
            # Update existing form with new data
            updated_form = await self.repository.update_form(
                existing_form.id,
                form_data.dict(),
                user.id
            )
        else:
            # Create new form
            updated_form = await self.repository.create_form(
                case_id,
                form_data.dict(),
                user.id
            )
        
        # Send notification
        await self._notify_submission(case_id, user)
        
        return updated_form
```

### Step 5: Create API Endpoints
1. Create `app/api/v1/endpoints/form_e.py`
2. Implement endpoints with:
   - Authentication checks
   - Permission validation
   - Error handling

### Step 6: Add Notification System
1. Extend notification queue for Form E submissions
2. Create email templates for:
   - Form submission confirmations

### Step 7: Testing Strategy
1. Unit tests for:
   - Repository operations
   - Service business logic
   - History archiving
   - Permission checks
2. Integration tests for:
   - API endpoints
   - Submission notifications
   - Version history

## Submit Logic

### History Archiving on Submit
```python
async def _archive_current_version(self, form_e: FormESubmission) -> None:
    """Archive current version before overwriting"""
    next_version = await self._get_next_version(form_e.id)
    
    await self.repository.create_history_entry(
        form_e_id=form_e.id,
        version=next_version,
        user_id=form_e.user_id,
        snapshot={
            'general_information': form_e.general_information,
            'financial_details': form_e.financial_details,
            'other_information': form_e.other_information,
            'sought_outcome': form_e.sought_outcome
        },
        submitted_at=form_e.submitted_at
    )
```

### Form Submission Process
```python
async def submit_form(self, case_id: UUID, form_data: dict, user: User):
    """Complete form submission process"""
    existing_form = await self.repository.get_by_case_id(case_id)
    
    if existing_form:
        # Archive current version
        await self._archive_current_version(existing_form)
        # Overwrite with new data
        return await self.repository.update_form(existing_form.id, form_data, user.id)
    else:
        # Create new form
        return await self.repository.create_form(case_id, form_data, user.id)
```

## Security and Permissions

### Submit Permissions
```python
def _can_edit(self, user: User, case_id: UUID) -> bool:
    """Check if user can submit Form E"""
    # Get case
    case = self.case_repository.get_by_id(case_id)
    
    # Check if user is participant
    if user.id not in [case.client_id, case.advisor_id]:
        return False
    
    # Additional business rules can be added here
    # e.g., time limits, case status checks
    
    return True
```

## API Usage Examples

### Submit Form E
```bash
POST /api/v1/cases/{case_id}/form-e/submit
{
  "general_information": {
    "personalInfo": "Personal details...",
    "occupation": "Employment information...",
    "children": "Children details...",
    "healthState": "Health information...",
    "educationalArrangements": "Education plans..."
  },
  "financial_details": {
    "income": "Income information...",
    "expenses": "Expense details...",
    "assets": "Asset information...",
    "debts": "Debt details...",
    "financialConcerns": "Investment details..."
  },
  "other_information": {
    "additionalDetails": "Additional information...",
    "relevantDocuments": "Document details...",
    "specialCircumstances": "Special circumstances...",
    "otherIncome": "Other income sources...",
    "additionalInfo": "Miscellaneous information..."
  },
  "sought_outcome": {
    "desiredOutcome": "Court requests...",
    "timeline": "Timeline information...",
    "priorities": "Priority details...",
    "additionalInfo": "Additional outcome info...",
    "additionalRequests": "Other requests..."
  }
}
```

### Get Current Form
```bash
GET /api/v1/cases/{case_id}/form-e
```

### Get History
```bash
GET /api/v1/cases/{case_id}/form-e/history

Response:
{
  "current_version": 3,
  "history": [
    {
      "version": 2,
      "submitted_at": "2024-01-15T10:30:00Z",
      "user_name": "John Smith"
    },
    {
      "version": 1,
      "submitted_at": "2024-01-10T14:00:00Z",
      "user_name": "John Smith"
    }
  ]
}
```

## Frontend Integration Considerations

1. **Local State Management**: Keep all form data in frontend state until submission
2. **Unsaved Changes Warning**: Show indicator when form has unsaved changes
3. **History View**: Allow users to see previous submitted versions
4. **Submit Confirmation**: Clear confirmation dialog before submission
5. **Validation**: Client-side validation before allowing submission

## Monitoring and Analytics

### Key Metrics
1. Average time to submission
2. Number of resubmissions per case
3. Form completion rates
4. Submission frequency patterns

### Queries for Analytics
```sql
-- Number of submissions per case
SELECT case_id, COUNT(*) as submission_count
FROM form_e_history
GROUP BY case_id
ORDER BY submission_count DESC;

-- Average versions per form
SELECT AVG(version_count) FROM (
    SELECT form_e_id, MAX(version) as version_count
    FROM form_e_history
    GROUP BY form_e_id
) version_stats;

-- Most active submission periods
SELECT DATE_TRUNC('week', submitted_at) as week, COUNT(*)
FROM form_e_submissions
GROUP BY week
ORDER BY week DESC;
```

This simplified design provides a clean, submit-only system for Form E management that focuses on preserving submitted versions while keeping the current implementation lightweight and focused.
# Form E Data Collection API Design Document (Revised - Always Editable)

## Overview
Form E is a financial disclosure form used in UK divorce proceedings. This document outlines the design for storing and managing Form E data in the Winuyar platform, where each Form E is associated with a legal case and remains editable throughout the case lifecycle.

## Key Design Decisions

### Always Editable Approach
- Form E remains editable even after submission
- All changes are tracked with timestamps
- Version history is maintained for legal compliance
- Notifications are sent when significant changes occur post-submission

## Data Structure Analysis

### Form Steps and Fields
Based on the frontend components, Form E consists of 4 steps:

1. **General Information**
   - personalInfo (names, ages, residences)
   - occupation (employment details)
   - children (details about children)
   - healthState (health conditions)
   - educationalArrangements (education plans)

2. **Financial Details**
   - income (financial situation overview)
   - expenses (mortgage details)
   - assets (properties and assets)
   - debts (bank account values)
   - financialConcerns (investments details)

3. **Other Information**
   - additionalDetails (investment income)
   - relevantDocuments (capital tax/liabilities)
   - specialCircumstances (state benefits)
   - otherIncome (additional income sources)
   - additionalInfo (miscellaneous)

4. **Sought Outcome**
   - desiredOutcome (court requests)
   - timeline (family home decisions)
   - priorities (property transfers)
   - additionalInfo (order dismissals)
   - additionalRequests (other court requests)

## Database Design

### Main Table Structure
```sql
-- Main table: form_e_submissions
CREATE TABLE form_e_submissions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    case_id UUID NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id),
    
    -- Form data stored as JSONB for flexibility
    general_information JSONB DEFAULT '{}',
    financial_details JSONB DEFAULT '{}',
    other_information JSONB DEFAULT '{}',
    sought_outcome JSONB DEFAULT '{}',
    
    -- Tracking fields
    is_submitted BOOLEAN DEFAULT FALSE,
    first_submitted_at TIMESTAMP,
    last_modified_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_steps INTEGER DEFAULT 0,
    
    -- Change tracking
    version INTEGER DEFAULT 1,
    modified_after_submission BOOLEAN DEFAULT FALSE,
    
    -- Audit fields
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- History table for tracking changes
CREATE TABLE form_e_history (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    form_e_id UUID NOT NULL REFERENCES form_e_submissions(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES users(id),
    
    -- Snapshot of data at this version
    general_information JSONB,
    financial_details JSONB,
    other_information JSONB,
    sought_outcome JSONB,
    
    -- Change metadata
    version INTEGER NOT NULL,
    change_type VARCHAR(50), -- 'update', 'submit', 'major_revision'
    change_description TEXT,
    changed_fields TEXT[], -- Array of field names that changed
    
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Indexes for performance
CREATE INDEX idx_form_e_case_id ON form_e_submissions(case_id);
CREATE INDEX idx_form_e_user_id ON form_e_submissions(user_id);
CREATE INDEX idx_form_e_submitted ON form_e_submissions(is_submitted);
CREATE INDEX idx_form_e_history_form_id ON form_e_history(form_e_id);
CREATE INDEX idx_form_e_history_version ON form_e_history(form_e_id, version);

-- Ensure one Form E per case
CREATE UNIQUE INDEX idx_form_e_unique_case ON form_e_submissions(case_id);
```

## API Design

### Endpoints

#### 1. Get Form E Data
```
GET /api/v1/cases/{case_id}/form-e
```
Returns current form data with metadata

#### 2. Update Form E (Single Step)
```
PUT /api/v1/cases/{case_id}/form-e/steps/{step_name}
```
Updates a specific step and creates history entry

#### 3. Update Form E (Bulk Update)
```
PUT /api/v1/cases/{case_id}/form-e
```
Updates multiple steps at once

#### 4. Submit Form E
```
POST /api/v1/cases/{case_id}/form-e/submit
```
Marks form as submitted (but still editable)

#### 5. Get Form E History
```
GET /api/v1/cases/{case_id}/form-e/history
```
Returns version history with changes

#### 6. Get Specific Version
```
GET /api/v1/cases/{case_id}/form-e/history/{version}
```
Returns form data at specific version

### Request/Response Models

```python
# Pydantic models for each step
class GeneralInformationData(BaseModel):
    personalInfo: Optional[str] = ""
    occupation: Optional[str] = ""
    children: Optional[str] = ""
    healthState: Optional[str] = ""
    educationalArrangements: Optional[str] = ""

class FinancialDetailsData(BaseModel):
    income: Optional[str] = ""
    expenses: Optional[str] = ""
    assets: Optional[str] = ""
    debts: Optional[str] = ""
    financialConcerns: Optional[str] = ""

class OtherInformationData(BaseModel):
    additionalDetails: Optional[str] = ""
    relevantDocuments: Optional[str] = ""
    specialCircumstances: Optional[str] = ""
    otherIncome: Optional[str] = ""
    additionalInfo: Optional[str] = ""

class SoughtOutcomeData(BaseModel):
    desiredOutcome: Optional[str] = ""
    timeline: Optional[str] = ""
    priorities: Optional[str] = ""
    additionalInfo: Optional[str] = ""
    additionalRequests: Optional[str] = ""

# Request models
class UpdateStepRequest(BaseModel):
    data: Dict[str, Any]
    change_description: Optional[str] = None

class BulkUpdateRequest(BaseModel):
    general_information: Optional[GeneralInformationData]
    financial_details: Optional[FinancialDetailsData]
    other_information: Optional[OtherInformationData]
    sought_outcome: Optional[SoughtOutcomeData]
    change_description: Optional[str] = None

# Response models
class FormEResponse(BaseModel):
    id: UUID
    case_id: UUID
    general_information: GeneralInformationData
    financial_details: FinancialDetailsData
    other_information: OtherInformationData
    sought_outcome: SoughtOutcomeData
    is_submitted: bool
    first_submitted_at: Optional[datetime]
    last_modified_at: datetime
    completed_steps: int
    version: int
    modified_after_submission: bool
    created_at: datetime
    updated_at: datetime

class FormEHistoryEntry(BaseModel):
    id: UUID
    version: int
    change_type: str
    change_description: Optional[str]
    changed_fields: List[str]
    created_at: datetime
    user_name: str

class FormEHistoryResponse(BaseModel):
    current_version: int
    history: List[FormEHistoryEntry]
```

## Implementation Steps

### Step 1: Create Database Migration
1. Create new Alembic migration file
2. Define both `form_e_submissions` and `form_e_history` tables
3. Add necessary indexes and constraints
4. Test migration up and down

### Step 2: Create SQLModel Models
1. Create `app/models/form_e.py`
```python
from sqlmodel import SQLModel, Field, Column, Relationship
from sqlalchemy.dialects.postgresql import UUID as pgUUID, JSONB
from typing import Optional, Dict, Any, List
from datetime import datetime
import uuid

class FormESubmission(SQLModel, table=True):
    __tablename__ = "form_e_submissions"
    
    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        sa_column=Column(pgUUID(as_uuid=True), primary_key=True)
    )
    case_id: uuid.UUID = Field(
        sa_column=Column(pgUUID(as_uuid=True), nullable=False)
    )
    user_id: uuid.UUID = Field(
        sa_column=Column(pgUUID(as_uuid=True), nullable=False)
    )
    
    # JSONB fields
    general_information: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False, default={})
    )
    financial_details: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False, default={})
    )
    other_information: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False, default={})
    )
    sought_outcome: Dict[str, Any] = Field(
        default_factory=dict,
        sa_column=Column(JSONB, nullable=False, default={})
    )
    
    # Tracking fields
    is_submitted: bool = Field(default=False)
    first_submitted_at: Optional[datetime] = None
    last_modified_at: datetime = Field(default_factory=datetime.utcnow)
    completed_steps: int = Field(default=0)
    version: int = Field(default=1)
    modified_after_submission: bool = Field(default=False)
    
    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    
    # Relationships
    history: List["FormEHistory"] = Relationship(back_populates="form_e")
```

### Step 3: Create Repository Layer
1. Create `app/database/repositories/form_e_repository.py`
2. Implement operations:
   - `get_by_case_id()`
   - `create()`
   - `update_step()`
   - `create_history_entry()`
   - `get_history()`
   - `get_version()`

### Step 4: Create Service Layer
1. Create `app/core/services/form_e_service.py`
```python
class FormEService:
    def __init__(self, repository: FormERepository):
        self.repository = repository
    
    async def update_form_step(
        self,
        case_id: UUID,
        step_name: str,
        step_data: Dict[str, Any],
        user: User,
        change_description: Optional[str] = None
    ) -> FormEResponse:
        """Update a single form step with history tracking"""
        
        # Get current form
        form_e = self.repository.get_by_case_id(case_id)
        if not form_e:
            # Create new form if doesn't exist
            form_e = self.repository.create(case_id, user.id)
        
        # Check permissions
        if not self._can_edit(user, form_e):
            raise PermissionError("You don't have permission to edit this form")
        
        # Store old data for comparison
        old_data = getattr(form_e, step_name)
        
        # Update the step
        setattr(form_e, step_name, step_data)
        form_e.last_modified_at = datetime.utcnow()
        form_e.version += 1
        
        # Track if modified after submission
        if form_e.is_submitted:
            form_e.modified_after_submission = True
        
        # Calculate completed steps
        form_e.completed_steps = self._calculate_completed_steps(form_e)
        
        # Save changes
        updated_form = self.repository.update(form_e)
        
        # Create history entry
        changed_fields = self._compare_fields(old_data, step_data)
        if changed_fields:
            self.repository.create_history_entry(
                form_e_id=form_e.id,
                user_id=user.id,
                version=form_e.version,
                change_type='update',
                change_description=change_description,
                changed_fields=[f"{step_name}.{field}" for field in changed_fields],
                snapshot={
                    'general_information': form_e.general_information,
                    'financial_details': form_e.financial_details,
                    'other_information': form_e.other_information,
                    'sought_outcome': form_e.sought_outcome
                }
            )
            
            # Send notification if significant change after submission
            if form_e.is_submitted and self._is_significant_change(changed_fields):
                await self._notify_parties(case_id, user, changed_fields)
        
        return updated_form
```

### Step 5: Create API Endpoints
1. Create `app/api/v1/endpoints/form_e.py`
2. Implement endpoints with:
   - Authentication checks
   - Permission validation
   - Change tracking
   - Error handling

### Step 6: Add Notification System
1. Extend notification queue for Form E changes
2. Create email templates for:
   - Initial submission
   - Significant changes post-submission
   - Reminder to complete Form E

### Step 7: Testing Strategy
1. Unit tests for:
   - Repository CRUD operations
   - Service business logic
   - History tracking
   - Permission checks
2. Integration tests for:
   - API endpoints
   - Change notifications
   - Version history

## Change Tracking Logic

### Determining Significant Changes
```python
SIGNIFICANT_FIELDS = {
    'financial_details': ['income', 'assets', 'debts'],
    'general_information': ['children', 'healthState'],
    'sought_outcome': ['desiredOutcome', 'priorities']
}

def _is_significant_change(self, changed_fields: List[str]) -> bool:
    """Determine if changes require notification"""
    for step, fields in SIGNIFICANT_FIELDS.items():
        for field in fields:
            if f"{step}.{field}" in changed_fields:
                return True
    return False
```

### History Entry Creation
```python
def create_history_entry(self, form_e, user, change_type, changed_fields):
    """Create a snapshot of current state"""
    history = FormEHistory(
        form_e_id=form_e.id,
        user_id=user.id,
        version=form_e.version,
        change_type=change_type,
        changed_fields=changed_fields,
        general_information=form_e.general_information,
        financial_details=form_e.financial_details,
        other_information=form_e.other_information,
        sought_outcome=form_e.sought_outcome
    )
    return self.session.add(history)
```

## Security and Permissions

### Edit Permissions
```python
def _can_edit(self, user: User, form_e: FormESubmission) -> bool:
    """Check if user can edit Form E"""
    # Get case
    case = self.case_repository.get_by_id(form_e.case_id)
    
    # Check if user is participant
    if user.id not in [case.client_id, case.advisor_id]:
        return False
    
    # Additional business rules can be added here
    # e.g., time limits, case status checks
    
    return True
```

## API Usage Examples

### Update Single Step
```bash
PUT /api/v1/cases/{case_id}/form-e/steps/financial_details
{
  "data": {
    "income": "Updated income information...",
    "assets": "Updated asset details..."
  },
  "change_description": "Updated income after salary increase"
}
```

### Submit Form E
```bash
POST /api/v1/cases/{case_id}/form-e/submit
{
  "notes": "Initial submission of Form E"
}
```

### Get History
```bash
GET /api/v1/cases/{case_id}/form-e/history

Response:
{
  "current_version": 5,
  "history": [
    {
      "version": 5,
      "change_type": "update",
      "change_description": "Updated income after salary increase",
      "changed_fields": ["financial_details.income"],
      "created_at": "2024-01-15T10:30:00Z",
      "user_name": "John Smith"
    },
    {
      "version": 4,
      "change_type": "submit",
      "change_description": "Initial submission",
      "changed_fields": [],
      "created_at": "2024-01-10T14:00:00Z",
      "user_name": "John Smith"
    }
  ]
}
```

## Frontend Integration Considerations

1. **Auto-save**: Implement debounced auto-save on field changes
2. **Change Indicators**: Show when form was last modified
3. **History View**: Allow users to see version history
4. **Submission Status**: Clear indication of submission status
5. **Post-submission Edits**: Warning when editing after submission

## Monitoring and Analytics

### Key Metrics
1. Average time to first submission
2. Number of post-submission edits
3. Most frequently updated fields
4. Completion rates by step

### Queries for Analytics
```sql
-- Forms with post-submission changes
SELECT COUNT(*) FROM form_e_submissions
WHERE modified_after_submission = true;

-- Average versions per form
SELECT AVG(version) FROM form_e_submissions;

-- Most changed fields
SELECT unnest(changed_fields) as field, COUNT(*)
FROM form_e_history
GROUP BY field
ORDER BY COUNT(*) DESC;
```

This design provides a flexible, auditable system for Form E management that maintains editability while ensuring proper tracking and compliance with legal requirements.