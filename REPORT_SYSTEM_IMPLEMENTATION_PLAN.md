# Legal Report System Implementation Plan

## 📋 Current Requirements Analysis

### **New Business Logic**
1. **Judgment Reports**: Accessible to both client and advisor (case participants)
2. **Explanatory Reports**: Restricted to assigned advisor only
3. **Data Auto-Fetching**: System automatically gathers chat summary + Form E data
4. **Database Storage**: Both report types stored with version history
5. **Report Lifecycle**: 
   - Client creates initial judgment report
   - Explanatory report auto-generated with judgment
   - Both parties can view judgment, only advisor sees explanatory
   - Changes to judgment create new versions

### **Security Changes Needed**
- Remove mock responses completely
- Restrict explanatory report access to assigned advisor only
- Auto-fetch data instead of accepting it in requests

## 🗄️ Database Design

### **New Table: `legal_reports`**
```sql
CREATE TABLE legal_reports (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    case_id UUID NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    created_by_user_id UUID NOT NULL REFERENCES users(id),
    
    -- Report Content
    judgment_report TEXT NOT NULL,
    explanatory_report TEXT,
    
    -- Data Sources Used
    chat_summary_used TEXT,
    form_e_data_used JSONB,
    legal_laws_used TEXT,
    
    -- Version Control
    version INTEGER NOT NULL DEFAULT 1,
    is_current BOOLEAN NOT NULL DEFAULT TRUE,
    
    -- Metadata
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    
    -- Status
    status VARCHAR(50) DEFAULT 'active' -- active, archived
);

-- History table for tracking changes
CREATE TABLE legal_reports_history (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    report_id UUID NOT NULL REFERENCES legal_reports(id) ON DELETE CASCADE,
    version INTEGER NOT NULL,
    
    -- Historical Content
    judgment_report TEXT NOT NULL,
    explanatory_report TEXT,
    
    -- Change Metadata
    changed_by_user_id UUID NOT NULL REFERENCES users(id),
    change_description TEXT,
    changed_fields TEXT[], -- Array of changed field names
    
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Indexes
CREATE INDEX idx_legal_reports_case_id ON legal_reports(case_id);
CREATE INDEX idx_legal_reports_current ON legal_reports(case_id, is_current);
CREATE INDEX idx_legal_reports_history_report_id ON legal_reports_history(report_id);
CREATE UNIQUE INDEX idx_legal_reports_unique_current ON legal_reports(case_id) WHERE is_current = true;
```

## 🔧 Implementation Steps

### **Phase 1: Database Layer**
1. **Create Models** (`app/models/legal_report.py`)
   - `LegalReport` model with relationships
   - `LegalReportHistory` model
   - Add relationship to Case model

2. **Create Repository** (`app/database/repositories/legal_report_repository.py`)
   - CRUD operations for reports
   - Version management
   - History tracking
   - Permission checks

3. **Create Migration**
   - Generate Alembic migration for new tables
   - Include proper indexes and constraints

### **Phase 2: Service Layer Updates**
4. **Update ReportGenerationService** (`app/core/chat/report_service.py`)
   - Remove all mock response methods
   - Add database storage functionality
   - Implement version management
   - Add data auto-fetching from database

5. **Create Report Management Service** (`app/core/services/legal_report_service.py`)
   - Business logic for report lifecycle
   - Permission checking
   - Version control
   - History management

### **Phase 3: API Layer Updates**
6. **Create New Schemas** (`app/core/services/legal_report_schemas.py`)
   - Request/response models for new API structure
   - Remove data input fields (auto-fetched now)

7. **Update API Endpoints** (`app/api/v1/endpoints/reports.py`)
   - Simplify requests (no data input needed)
   - Add database storage
   - Implement proper authorization
   - Add history endpoints

### **Phase 4: New API Structure**

#### **New Endpoints:**
```
POST /api/v1/cases/{case_id}/reports           # Create new report (both types)
GET /api/v1/cases/{case_id}/reports/current    # Get current reports
PUT /api/v1/cases/{case_id}/reports/current    # Update current reports
GET /api/v1/cases/{case_id}/reports/judgment   # Get judgment report only
GET /api/v1/cases/{case_id}/reports/explanatory # Get explanatory (advisor only)
GET /api/v1/cases/{case_id}/reports/history    # Get report history
GET /api/v1/cases/{case_id}/reports/history/{version} # Get specific version
```

## 🔐 Security Implementation

### **Permission Matrix:**
| Action | Client | Advisor | Admin |
|--------|--------|---------|-------|
| Create Reports | ✅ | ✅ | ✅ |
| View Judgment | ✅ | ✅ (if assigned) | ✅ |
| View Explanatory | ❌ | ✅ (if assigned) | ✅ |
| Update Reports | ✅ | ✅ (if assigned) | ✅ |
| View History | ✅ | ✅ (if assigned) | ✅ |

### **Authorization Logic:**
```python
def check_judgment_access(user: User, case: Case) -> bool:
    """Both client and assigned advisor can access judgment reports"""
    return user.id in [case.client_id, case.advisor_id]

def check_explanatory_access(user: User, case: Case) -> bool:
    """Only assigned advisor can access explanatory reports"""
    return user.id == case.advisor_id or user.role == UserRole.ADMIN
```

## 📊 Data Flow Changes

### **Current Flow:**
```
Frontend Request → API → Manual Data Input → AI Generation → Response
```

### **New Flow:**
```
Frontend Request → API → Auto-fetch Data from DB → AI Generation → Store in DB → Response
```

### **Data Auto-Fetching Logic:**
```python
async def gather_case_data(case_id: UUID4) -> Dict[str, Any]:
    """Auto-gather all data needed for report generation"""
    data = {}
    
    # Get latest chat summary
    summary = summary_service.get_latest_summary(case_id)
    data["chat_summary"] = summary.summary_content if summary else ""
    
    # Get current Form E data
    form_e = form_e_repo.get_by_case_id(case_id)
    if form_e:
        data["form_e_data"] = {
            "general_information": form_e.general_information,
            "financial_details": form_e.financial_details,
            "other_information": form_e.other_information,
            "sought_outcome": form_e.sought_outcome
        }
    
    return data
```

## 🔄 Version Management

### **Report Update Logic:**
1. When reports are updated:
   - Archive current version to history table
   - Create new version with incremented version number
   - Mark new version as current
   - Store what changed and who changed it

### **History Tracking:**
- Track which fields changed (judgment_report, explanatory_report)
- Store who made the change
- Store when the change was made
- Optional change description

## 🧪 Testing Strategy

### **Unit Tests:**
- Repository CRUD operations
- Service business logic
- Permission checking
- Version management

### **Integration Tests:**
- API endpoint functionality
- Database transactions
- Report generation workflow
- Authorization enforcement

### **Security Tests:**
- Unauthorized access attempts
- Cross-case data access
- Role-based permission enforcement

## 📦 File Structure After Implementation

```
app/
├── models/
│   ├── legal_report.py          # NEW: Report models
│   └── case.py                  # UPDATED: Add report relationship
├── database/repositories/
│   └── legal_report_repository.py # NEW: Report data access
├── core/services/
│   ├── legal_report_service.py   # NEW: Report business logic
│   ├── legal_report_schemas.py   # NEW: Report schemas
│   └── report_service.py         # UPDATED: Remove mocks, add storage
├── api/v1/endpoints/
│   └── reports.py               # UPDATED: New API structure
└── alembic/versions/
    └── xxx_add_legal_reports.py # NEW: Migration
```

## 🎯 Success Criteria

### **Functional Requirements:**
- ✅ Reports stored in database with history
- ✅ Auto-fetch data from existing sources
- ✅ Proper permission controls
- ✅ Version management working
- ✅ No mock responses in production

### **Security Requirements:**
- ✅ Explanatory reports restricted to assigned advisor
- ✅ Judgment reports accessible to case participants
- ✅ Proper authentication on all endpoints
- ✅ Case-level authorization enforced

### **Performance Requirements:**
- ✅ Efficient data fetching
- ✅ Proper database indexing
- ✅ Minimal API calls needed

## ⚠️ Migration Considerations

### **Backward Compatibility:**
- Current API endpoints will be updated
- Frontend will need updates to match new API structure
- No existing data migration needed (new feature)

### **Rollback Plan:**
- Keep current report generation service as backup
- Database migration can be rolled back
- API endpoints can be reverted

## 🚀 Deployment Checklist

- [ ] Database migration tested
- [ ] All unit tests passing
- [ ] Integration tests passing
- [ ] Security tests verified
- [ ] API documentation updated
- [ ] Frontend integration points defined
- [ ] Performance benchmarks met

---

**Implementation Priority: HIGH**
**Estimated Development Time: 4-6 hours**
**Risk Level: MEDIUM** (Database changes, permission logic)

This plan ensures a robust, secure, and scalable legal report system that meets all requirements while maintaining data integrity and proper access controls.