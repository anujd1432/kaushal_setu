from pydantic import BaseModel
from typing import Optional, List
from datetime import date


# ── Student Schemas ───────────────────────────────────────────────
class StudentBase(BaseModel):
    student_id: str
    full_name: str
    gender: Optional[str]
    age: Optional[int]
    email: Optional[str]
    city: Optional[str]
    state: Optional[str]
    category: Optional[str]
    annual_family_income: Optional[str]
    is_first_gen_college: Optional[bool]
    twelfth_stream: Optional[str]
    twelfth_percentage: Optional[float]
    current_degree: Optional[str]
    current_branch: Optional[str]
    current_year: Optional[int]
    current_cgpa: Optional[float]

    class Config:
        from_attributes = True

class ForgotPasswordRequest(BaseModel):
    email: str

class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str


# ── Career Assessment Schemas ─────────────────────────────────────
class AssessmentBase(BaseModel):
    student_id: str
    interest_score: Optional[float]
    aptitude_score: Optional[float]
    personality_type: Optional[str]
    career_readiness_score: Optional[float]
    recommended_career_1: Optional[str]
    recommended_career_2: Optional[str]
    recommended_career_3: Optional[str]
    career_suitability_score_1: Optional[float]

    class Config:
        from_attributes = True


# ── Internship Schemas ────────────────────────────────────────────
class InternshipBase(BaseModel):
    internship_id: str
    company_name: Optional[str]
    role_title: Optional[str]
    domain: Optional[str]
    location: Optional[str]
    mode: Optional[str]
    duration_months: Optional[int]
    stipend_per_month: Optional[int]
    is_paid: Optional[bool]
    ppo_available: Optional[bool]
    skills_required: Optional[str]
    application_deadline: Optional[date]
    is_active: Optional[bool]
    rating: Optional[float]

    class Config:
        from_attributes = True


# ── Career Schemas ────────────────────────────────────────────────
class CareerBase(BaseModel):
    career_id: str
    career_title: Optional[str]
    domain: Optional[str]
    avg_salary_lpa_entry: Optional[float]
    avg_salary_lpa_mid: Optional[float]
    avg_salary_lpa_senior: Optional[float]
    growth_rate_pct: Optional[int]
    demand_level: Optional[str]
    required_skills: Optional[str]
    exam_required: Optional[bool]
    exam_name: Optional[str]

    class Config:
        from_attributes = True


# ── Scholarship Schemas ───────────────────────────────────────────
class ScholarshipBase(BaseModel):
    scholarship_id: str
    scholarship_name: Optional[str]
    sponsoring_body: Optional[str]
    scholarship_type: Optional[str]
    amount_per_year: Optional[int]
    eligible_categories: Optional[str]
    eligible_gender: Optional[str]
    eligible_streams: Optional[str]
    application_deadline: Optional[date]
    first_gen_preferred: Optional[bool]
    is_active: Optional[bool]

    class Config:
        from_attributes = True


# ── Response wrappers ─────────────────────────────────────────────
class PaginatedStudents(BaseModel):
    total: int
    page: int
    per_page: int
    data: List[StudentBase]

class PaginatedInternships(BaseModel):
    total: int
    page: int
    per_page: int
    data: List[InternshipBase]

class PaginatedScholarships(BaseModel):
    total: int
    page: int
    per_page: int
    data: List[ScholarshipBase]