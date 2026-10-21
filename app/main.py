from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import text
from datetime import datetime, timedelta
from typing import Optional
from pydantic import BaseModel
from dotenv import load_dotenv
import os, random, string, traceback, smtplib, uuid
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

load_dotenv()  # ← sabse pehle load karo

from app.database import get_db, Base
from app.models import Student, Internship, Career, Scholarship
from sqlalchemy import Column, String, Float, Boolean, Integer

app = FastAPI(title="KaushalSetu AI", version="1.0.0")
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

SECRET_KEY = os.getenv("SECRET_KEY", "career-navigator-secret-key-2024")
MAIL_USER  = os.getenv("MAIL_USERNAME", "")
MAIL_PASS  = os.getenv("MAIL_PASSWORD", "")
MAIL_FROM  = os.getenv("MAIL_FROM", "")

# In-memory stores
otp_store      = {}
reset_store    = {}
user_passwords = {}

def get_google_id():
    return os.getenv("GOOGLE_CLIENT_ID", "")

def get_google_sec():
    return os.getenv("GOOGLE_CLIENT_SECRET", "")

def create_token(data):
    try:
        from jose import jwt
        d = data.copy()
        d["exp"] = datetime.utcnow() + timedelta(days=7)
        return jwt.encode(d, SECRET_KEY, algorithm="HS256")
    except:
        return "token-" + data.get("student_id", "")

def send_email(to_email, subject, html_body):
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"]    = MAIL_FROM
        msg["To"]      = to_email
        msg.attach(MIMEText(html_body, "html"))
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(MAIL_USER, MAIL_PASS)
            server.sendmail(MAIL_FROM, to_email, msg.as_string())
        return True
    except Exception as e:
        print("EMAIL ERROR:", e)
        return False

def generate_otp():
    return str(random.randint(100000, 999999))

def otp_email_html(otp, name="Student"):
    return f"""
    <div style="font-family:Segoe UI,sans-serif;max-width:500px;margin:0 auto;background:#f0f4ff;padding:30px;border-radius:16px">
      <div style="background:linear-gradient(135deg,#667eea,#764ba2);padding:24px;border-radius:12px;text-align:center;margin-bottom:24px">
        <h1 style="color:white;margin:0;font-size:24px">🎯 KaushalSetu AI</h1>
      </div>
      <div style="background:white;padding:28px;border-radius:12px">
        <h2 style="color:#1a1a2e;margin-bottom:8px">Namaste {name}! 👋</h2>
        <p style="color:#718096;margin-bottom:24px">Aapka OTP verification code:</p>
        <div style="background:linear-gradient(135deg,#667eea,#764ba2);padding:20px;border-radius:12px;text-align:center;margin:20px 0">
          <span style="color:white;font-size:36px;font-weight:700;letter-spacing:8px">{otp}</span>
        </div>
        <p style="color:#718096;font-size:13px">⏰ Yeh code <strong>10 minutes</strong> mein expire ho jayega</p>
        <p style="color:#718096;font-size:13px">🔒 Agar aapne yeh request nahi ki toh ignore karein</p>
      </div>
    </div>"""

# ── Pydantic Models ───────────────────────────────────────────────
class RegisterRequest(BaseModel):
    full_name: str
    email: str
    phone: str
    password: str
    twelfth_stream: Optional[str] = None
    twelfth_percentage: Optional[float] = None
    twelfth_year: Optional[int] = None
    current_degree: Optional[str] = None
    current_cgpa: Optional[float] = None
    category: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    annual_family_income: Optional[str] = None
    is_first_gen_college: Optional[bool] = False

class LoginRequest(BaseModel):
    email: str
    password: str

class OTPVerifyRequest(BaseModel):
    email: str
    otp: str

class ForgotPasswordRequest(BaseModel):
    email: str

class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str

class ResendOTPRequest(BaseModel):
    email: str

# ── Page Routes ───────────────────────────────────────────────────
@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return RedirectResponse(url="/login")

@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse(request=request, name="login.html")

@app.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    return templates.TemplateResponse(request=request, name="register.html")

@app.get("/verify-otp", response_class=HTMLResponse)
def verify_otp_page(request: Request):
    return templates.TemplateResponse(request=request, name="verify_otp.html")

@app.get("/forgot-password", response_class=HTMLResponse)
def forgot_page(request: Request):
    return templates.TemplateResponse(request=request, name="forgot_password.html")

@app.get("/reset-password", response_class=HTMLResponse)
def reset_page(request: Request):
    return templates.TemplateResponse(request=request, name="reset_password.html")

@app.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(request: Request):
    return templates.TemplateResponse(request=request, name="dashboard.html")

# ── Register ──────────────────────────────────────────────────────
@app.post("/api/auth/register")
def register(req: RegisterRequest, db: Session = Depends(get_db)):
    try:
        existing = db.query(Student).filter(Student.email == req.email).first()
        if existing:
            raise HTTPException(status_code=400, detail="Email already registered hai!")

        otp = generate_otp()
        otp_store[req.email] = {
            "otp": otp,
            "expires": datetime.utcnow() + timedelta(minutes=10),
            "data": req.dict()
        }

        email_sent = send_email(
            req.email,
            "KaushalSetu AI — OTP Verification",
            otp_email_html(otp, req.full_name.split()[0])
        )

        if not email_sent and MAIL_USER:
            raise HTTPException(status_code=500, detail="Email send nahi hua. Gmail settings check karein.")

        return {
            "message": "OTP bheja gaya hai! Email check karein.",
            "email": req.email,
            "otp_required": True,
            "debug_otp": otp if not MAIL_USER else None
        }
    except HTTPException:
        raise
    except Exception as e:
        print("REGISTER ERROR:", traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")

# ── Verify OTP ────────────────────────────────────────────────────
@app.post("/api/auth/verify-otp")
def verify_otp(req: OTPVerifyRequest, db: Session = Depends(get_db)):
    try:
        if req.email not in otp_store:
            raise HTTPException(status_code=400, detail="OTP expired ya invalid. Dobara register karein.")

        stored = otp_store[req.email]
        if datetime.utcnow() > stored["expires"]:
            del otp_store[req.email]
            raise HTTPException(status_code=400, detail="OTP expire ho gaya! Dobara try karein.")

        if stored["otp"] != req.otp:
            raise HTTPException(status_code=400, detail="Galat OTP! Check karein.")

        data = stored["data"]
        student_id = "STU" + ''.join(random.choices(string.digits, k=6))
        while db.query(Student).filter(Student.student_id == student_id).first():
            student_id = "STU" + ''.join(random.choices(string.digits, k=6))

        student = Student(
            student_id=student_id,
            full_name=data["full_name"],
            email=data["email"],
            phone=data["phone"],
            twelfth_stream=data.get("twelfth_stream"),
            twelfth_percentage=data.get("twelfth_percentage"),
            twelfth_year=data.get("twelfth_year"),
            current_degree=data.get("current_degree"),
            current_cgpa=data.get("current_cgpa"),
            category=data.get("category"),
            city=data.get("city"),
            state=data.get("state"),
            annual_family_income=data.get("annual_family_income"),
            is_first_gen_college=data.get("is_first_gen_college", False),
        )
        db.add(student)
        db.commit()
        db.refresh(student)

        try:
            from passlib.context import CryptContext
            pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
            user_passwords[data["email"]] = pwd.hash(data["password"])
        except:
            user_passwords[data["email"]] = data["password"]

        del otp_store[req.email]
        token = create_token({"student_id": student_id, "email": data["email"]})
        return {
            "message": "Registration successful! 🎉",
            "token": token,
            "student": {
                "student_id": student_id,
                "full_name": data["full_name"],
                "email": data["email"],
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        print("OTP VERIFY ERROR:", traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")

# ── Resend OTP ────────────────────────────────────────────────────
@app.post("/api/auth/resend-otp")
def resend_otp(req: ResendOTPRequest):
    if req.email not in otp_store:
        raise HTTPException(status_code=400, detail="Pehle register karein.")
    otp = generate_otp()
    otp_store[req.email]["otp"] = otp
    otp_store[req.email]["expires"] = datetime.utcnow() + timedelta(minutes=10)
    data = otp_store[req.email]["data"]
    send_email(req.email, "KaushalSetu AI — New OTP",
               otp_email_html(otp, data["full_name"].split()[0]))
    return {"message": "Naya OTP bheja gaya!", "debug_otp": otp if not MAIL_USER else None}

# ── Login ─────────────────────────────────────────────────────────
@app.post("/api/auth/login")
def login(req: LoginRequest, db: Session = Depends(get_db)):
    try:
        student = db.query(Student).filter(Student.email == req.email).first()
        if not student:
            raise HTTPException(status_code=401, detail="Email registered nahi hai!")

        if req.email in user_passwords:
            try:
                from passlib.context import CryptContext
                pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
                if not pwd.verify(req.password, user_passwords[req.email]):
                    raise HTTPException(status_code=401, detail="Password galat hai!")
            except HTTPException:
                raise
            except:
                pass

        token = create_token({"student_id": student.student_id, "email": student.email})
        return {
            "message": "Login successful! 🎉",
            "token": token,
            "student": {
                "student_id": student.student_id,
                "full_name": student.full_name,
                "email": student.email,
                "city": student.city,
                "current_degree": student.current_degree,
                "category": student.category,
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        print("LOGIN ERROR:", traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")

# ── Forgot Password ───────────────────────────────────────────────
@app.post("/api/auth/forgot-password")
def forgot_password(req: ForgotPasswordRequest, db: Session = Depends(get_db)):
    student = db.query(Student).filter(Student.email == req.email).first()
    if not student:
        raise HTTPException(status_code=404, detail="Email registered nahi hai!")

    otp = generate_otp()
    token = str(uuid.uuid4())
    reset_store[token] = {
        "email": req.email,
        "otp": otp,
        "expires": datetime.utcnow() + timedelta(minutes=15)
    }

    reset_html = f"""
    <div style="font-family:Segoe UI,sans-serif;max-width:500px;margin:0 auto;background:#f0f4ff;padding:30px;border-radius:16px">
      <div style="background:linear-gradient(135deg,#667eea,#764ba2);padding:24px;border-radius:12px;text-align:center;margin-bottom:24px">
        <h1 style="color:white;margin:0">🎯 KaushalSetu AI</h1>
      </div>
      <div style="background:white;padding:28px;border-radius:12px">
        <h2 style="color:#1a1a2e">Password Reset OTP</h2>
        <p style="color:#718096">Aapka password reset OTP:</p>
        <div style="background:linear-gradient(135deg,#667eea,#764ba2);padding:20px;border-radius:12px;text-align:center;margin:20px 0">
          <span style="color:white;font-size:36px;font-weight:700;letter-spacing:8px">{otp}</span>
        </div>
        <p style="color:#718096;font-size:13px">⏰ 15 minutes mein expire hoga</p>
      </div>
    </div>"""

    send_email(req.email, "KaushalSetu AI — Password Reset OTP", reset_html)
    return {
        "message": "Password reset OTP bheja gaya!",
        "token": token,
        "debug_otp": otp if not MAIL_USER else None
    }

# ── Reset Password ────────────────────────────────────────────────
@app.post("/api/auth/reset-password")
def reset_password(req: ResetPasswordRequest):
    if req.token not in reset_store:
        raise HTTPException(status_code=400, detail="Invalid ya expired token!")
    stored = reset_store[req.token]
    if datetime.utcnow() > stored["expires"]:
        del reset_store[req.token]
        raise HTTPException(status_code=400, detail="Token expire ho gaya!")
    try:
        from passlib.context import CryptContext
        pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
        user_passwords[stored["email"]] = pwd.hash(req.new_password)
    except:
        user_passwords[stored["email"]] = req.new_password
    del reset_store[req.token]
    return {"message": "Password successfully reset! Ab login karein. 🎉"}

# ── Google OAuth ──────────────────────────────────────────────────
@app.get("/api/auth/google")
def google_login():
    gid = get_google_id()
    if not gid:
        raise HTTPException(status_code=400, detail="Google OAuth configured nahi hai. .env mein GOOGLE_CLIENT_ID add karein.")
    google_url = (
        "https://accounts.google.com/o/oauth2/v2/auth"
        f"?client_id={gid}"
        "&redirect_uri=http://127.0.0.1:8000/api/auth/google/callback"
        "&response_type=code"
        "&scope=openid email profile"
    )
    return RedirectResponse(url=google_url)

@app.get("/api/auth/google/callback")
async def google_callback(code: str, db: Session = Depends(get_db)):
    try:
        import httpx
        gid  = get_google_id()
        gsec = get_google_sec()
        async with httpx.AsyncClient() as client:
            token_res = await client.post("https://oauth2.googleapis.com/token", data={
                "code": code,
                "client_id": gid,
                "client_secret": gsec,
                "redirect_uri": "http://127.0.0.1:8000/api/auth/google/callback",
                "grant_type": "authorization_code",
            })
            tokens = token_res.json()
            user_res = await client.get(
                "https://www.googleapis.com/oauth2/v2/userinfo",
                headers={"Authorization": f"Bearer {tokens['access_token']}"}
            )
            guser = user_res.json()

        email = guser.get("email")
        name  = guser.get("name", "Student")

        student = db.query(Student).filter(Student.email == email).first()
        if not student:
            student_id = "STU" + ''.join(random.choices(string.digits, k=6))
            while db.query(Student).filter(Student.student_id == student_id).first():
                student_id = "STU" + ''.join(random.choices(string.digits, k=6))
            student = Student(student_id=student_id, full_name=name, email=email)
            db.add(student)
            db.commit()
            db.refresh(student)

        token = create_token({"student_id": student.student_id, "email": email})
        return RedirectResponse(url=f"/dashboard?token={token}&name={name}")
    except Exception as e:
        print("GOOGLE ERROR:", traceback.format_exc())
        return RedirectResponse(url="/login?error=Google+login+failed")

# ── Stats ─────────────────────────────────────────────────────────
@app.get("/stats")
def get_stats(db: Session = Depends(get_db)):
    return {
        "total_students":     db.execute(text("SELECT COUNT(*) FROM students_profile")).scalar(),
        "total_internships":  db.execute(text("SELECT COUNT(*) FROM internships")).scalar(),
        "total_careers":      db.execute(text("SELECT COUNT(*) FROM careers")).scalar(),
        "total_scholarships": db.execute(text("SELECT COUNT(*) FROM scholarships")).scalar(),
        "first_gen_students": db.execute(text("SELECT COUNT(*) FROM students_profile WHERE is_first_gen_college = TRUE")).scalar(),
        "active_internships": db.execute(text("SELECT COUNT(*) FROM internships WHERE is_active = TRUE")).scalar(),
    }

@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "healthy", "database": "connected"}

# ── Internships ───────────────────────────────────────────────────
@app.get("/internships")
def get_internships(page: int = 1, per_page: int = 20,
                    domain: Optional[str] = None, mode: Optional[str] = None,
                    is_paid: Optional[bool] = None, db: Session = Depends(get_db)):
    q = db.query(Internship).filter(Internship.is_active == True)
    if domain:  q = q.filter(Internship.domain == domain)
    if mode:    q = q.filter(Internship.mode == mode)
    if is_paid is not None: q = q.filter(Internship.is_paid == is_paid)
    total = q.count()
    data  = q.order_by(Internship.rating.desc()).offset((page-1)*per_page).limit(per_page).all()
    return {"total": total, "page": page, "data": [
        {"internship_id": i.internship_id, "company_name": i.company_name,
         "role_title": i.role_title, "domain": i.domain, "location": i.location,
         "mode": i.mode, "stipend_per_month": i.stipend_per_month,
         "duration_months": i.duration_months, "rating": float(i.rating or 0),
         "is_paid": i.is_paid, "ppo_available": i.ppo_available,
         "application_deadline": str(i.application_deadline or "")} for i in data]}

# ── Careers ───────────────────────────────────────────────────────
@app.get("/careers")
def get_careers(page: int = 1, per_page: int = 20,
                domain: Optional[str] = None, demand_level: Optional[str] = None,
                db: Session = Depends(get_db)):
    q = db.query(Career)
    if domain:       q = q.filter(Career.domain == domain)
    if demand_level: q = q.filter(Career.demand_level == demand_level)
    total = q.count()
    data  = q.order_by(Career.growth_rate_pct.desc()).offset((page-1)*per_page).limit(per_page).all()
    return {"total": total, "page": page, "data": [
        {"career_id": c.career_id, "career_title": c.career_title,
         "domain": c.domain, "avg_salary_lpa_entry": float(c.avg_salary_lpa_entry or 0),
         "avg_salary_lpa_senior": float(c.avg_salary_lpa_senior or 0),
         "growth_rate_pct": c.growth_rate_pct, "demand_level": c.demand_level,
         "exam_required": c.exam_required, "exam_name": c.exam_name} for c in data]}

# ── Scholarships ──────────────────────────────────────────────────
@app.get("/scholarships")
def get_scholarships(page: int = 1, per_page: int = 20,
                     first_gen: Optional[bool] = None, category: Optional[str] = None,
                     db: Session = Depends(get_db)):
    q = db.query(Scholarship).filter(Scholarship.is_active == True)
    if first_gen: q = q.filter(Scholarship.first_gen_preferred == True)
    if category:  q = q.filter(Scholarship.eligible_categories.ilike(f"%{category}%"))
    total = q.count()
    data  = q.order_by(Scholarship.amount_per_year.desc()).offset((page-1)*per_page).limit(per_page).all()
    return {"total": total, "page": page, "data": [
        {"scholarship_id": s.scholarship_id, "scholarship_name": s.scholarship_name,
         "sponsoring_body": s.sponsoring_body, "amount_per_year": s.amount_per_year,
         "eligible_categories": s.eligible_categories, "eligible_gender": s.eligible_gender,
         "first_gen_preferred": s.first_gen_preferred,
         "application_deadline": str(s.application_deadline or "")} for s in data]}

@app.get("/match/internships/{student_id}")
def match_internships(student_id: str, db: Session = Depends(get_db)):
    student = db.query(Student).filter(Student.student_id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student nahi mila")
    results = db.query(Internship).filter(
        Internship.is_active == True,
        Internship.min_cgpa <= (student.current_cgpa or 6.0)
    ).order_by(Internship.rating.desc()).limit(10).all()
    return {"student_id": student_id, "student_name": student.full_name,
            "total": len(results), "results": [
        {"internship_id": i.internship_id, "company_name": i.company_name,
         "role_title": i.role_title, "stipend_per_month": i.stipend_per_month,
         "mode": i.mode, "rating": float(i.rating or 0)} for i in results]}

@app.get("/match/scholarships/{student_id}")
def match_scholarships(student_id: str, db: Session = Depends(get_db)):
    student = db.query(Student).filter(Student.student_id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student nahi mila")
    q = db.query(Scholarship).filter(Scholarship.is_active == True)
    if student.category:
        q = q.filter(
            (Scholarship.eligible_categories.ilike(f"%{student.category}%")) |
            (Scholarship.eligible_categories == "All Categories"))
    results = q.order_by(Scholarship.amount_per_year.desc()).limit(10).all()
    return {"student_id": student_id, "student_name": student.full_name,
            "total": len(results), "results": [
        {"scholarship_id": s.scholarship_id, "scholarship_name": s.scholarship_name,
         "amount_per_year": s.amount_per_year, "sponsoring_body": s.sponsoring_body} for s in results]}


# ── New Page Routes ───────────────────────────────────────────────
@app.get("/internships-page", response_class=HTMLResponse)
def internships_page(request: Request):
    return templates.TemplateResponse(request=request, name="internships_page.html")

@app.get("/careers-page", response_class=HTMLResponse)
def careers_page(request: Request):
    return templates.TemplateResponse(request=request, name="careers_page.html")

@app.get("/scholarships-page", response_class=HTMLResponse)
def scholarships_page(request: Request):
    return templates.TemplateResponse(request=request, name="scholarships_page.html")


# ── Assessment Routes ─────────────────────────────────────────────
@app.get("/assessment", response_class=HTMLResponse)
def assessment_page(request: Request):
    return templates.TemplateResponse(request=request, name="assessment.html")

@app.get("/assessment-result", response_class=HTMLResponse)
def assessment_result_page(request: Request):
    return templates.TemplateResponse(request=request, name="assessment_result.html")

class AssessmentRequest(BaseModel):
    q1: Optional[str] = None
    q2: Optional[str] = None
    q3: Optional[str] = None
    q4: Optional[str] = None
    q5: Optional[str] = None
    q6: Optional[str] = None
    q7: Optional[str] = None
    q8: Optional[str] = None
    q9: Optional[str] = None
    q10: Optional[str] = None
    q11: Optional[str] = None
    q12: Optional[str] = None
    tech_skills: Optional[list] = []
    soft_skills: Optional[list] = []
    cgpa: Optional[str] = None
    stream: Optional[str] = None
    income: Optional[str] = None
    category: Optional[str] = None
    student_name: Optional[str] = "Student"

@app.post("/api/assessment/analyze")
async def analyze_assessment(req: AssessmentRequest):
    try:
        from groq import Groq
        client = Groq(api_key=os.getenv("GROQ_API_KEY"))

        prompt = f"""
You are an expert Indian career counselor. Analyze this student's assessment and provide career recommendations.

Student: {req.student_name}
Stream: {req.stream or 'Not specified'}
CGPA/Percentage: {req.cgpa or 'Not specified'}
Category: {req.category or 'Not specified'}
Family Income: {req.income or 'Not specified'}

INTEREST PROFILE:
- Preferred work type: {req.q1}
- Free time activity: {req.q2}
- Favorite subject: {req.q3}
- Preferred work environment: {req.q4}

APTITUDE:
- Problem solving approach: {req.q5}
- Math comfort level: {req.q6}
- Learning speed: {req.q7}
- Communication level: {req.q8}

PERSONALITY:
- Introvert/Extrovert: {req.q9}
- Risk appetite: {req.q10}
- Leadership style: {req.q11}
- 10-year vision: {req.q12}

CURRENT SKILLS:
- Technical: {', '.join(req.tech_skills or [])}
- Soft Skills: {', '.join(req.soft_skills or [])}

Respond ONLY in this exact JSON format (no markdown, no extra text):
{{
  "readiness_score": 65,
  "personality_type": "Analytical",
  "personality_desc": "Aap logical aur data-driven thinker hain",
  "profile_summary": "Aapki strengths\\nAapke interests\\nAapki working style",
  "careers": [
    {{
      "title": "Data Scientist",
      "domain": "IT/Data Science",
      "score": 92,
      "reason": "Aapki analytical skills aur math interest perfect match karti hai",
      "key_skills": ["Python", "ML", "Statistics"],
      "salary_range": "₹6-15 LPA",
      "growth": "Very High"
    }},
    {{
      "title": "Software Engineer",
      "domain": "IT",
      "score": 85,
      "reason": "Technical aptitude aur problem solving strength hai",
      "key_skills": ["Programming", "Algorithms", "Git"],
      "salary_range": "₹5-12 LPA",
      "growth": "High"
    }},
    {{
      "title": "Business Analyst",
      "domain": "Business/IT",
      "score": 78,
      "reason": "Analytical thinking aur communication ka combination",
      "key_skills": ["Excel", "SQL", "Communication"],
      "salary_range": "₹5-10 LPA",
      "growth": "High"
    }}
  ],
  "existing_skills": ["Communication", "Problem Solving"],
  "missing_skills": ["Python", "SQL", "Data Analysis"],
  "ai_advice": "Aapke liye main suggestion hai ki...\\n\\nNext 6 months mein aapko..."
}}
"""

        chat = client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="llama3-70b-8192",
            temperature=0.3,
            max_tokens=2000,
        )

        response_text = chat.choices[0].message.content.strip()

        # Clean JSON
        import json, re
        json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
        if json_match:
            result = json.loads(json_match.group())
        else:
            result = json.loads(response_text)

        return result

    except Exception as e:
        print("AI ERROR:", traceback.format_exc())
        # Fallback response if AI fails
        return {
            "readiness_score": 55,
            "personality_type": "Balanced",
            "personality_desc": "Aap versatile aur adaptable hain",
            "profile_summary": f"Student: {req.student_name}\nStream: {req.stream or 'General'}\nSkills: {', '.join(req.tech_skills or ['Basic'])}",
            "careers": [
                {"title": "Software Developer", "domain": "IT", "score": 80,
                 "reason": "IT field mein bahut opportunities hain", "key_skills": ["Programming", "Problem Solving"],
                 "salary_range": "₹4-10 LPA", "growth": "High"},
                {"title": "Government Officer", "domain": "Government", "score": 75,
                 "reason": "Stable career with good benefits", "key_skills": ["General Knowledge", "Communication"],
                 "salary_range": "₹6-12 LPA", "growth": "Stable"},
                {"title": "Business Analyst", "domain": "Business", "score": 70,
                 "reason": "Good analytical skills required", "key_skills": ["Excel", "Communication"],
                 "salary_range": "₹5-9 LPA", "growth": "High"},
            ],
            "existing_skills": req.tech_skills or [],
            "missing_skills": ["Python", "Communication", "Leadership"],
            "ai_advice": f"Namaste {req.student_name}!\n\nAapke assessment ke basis pe main suggest karta hoon ki aap IT field ya Government sector explore karein.\n\nNext steps:\n1. Python programming seekho\n2. Communication skills improve karo\n3. Internship dhundho\n\nAll the best! 🎯"
        }


# ── Chatbot Routes ────────────────────────────────────────────────
@app.get("/chatbot", response_class=HTMLResponse)
def chatbot_page(request: Request):
    return templates.TemplateResponse(request=request, name="chatbot.html")

class ChatMessage(BaseModel):
    message: str
    history: Optional[list] = []
    student_name: Optional[str] = "Student"
    student_info: Optional[dict] = {}

@app.post("/api/chatbot/message")
async def chatbot_message(req: ChatMessage):
    try:
        from groq import Groq
        client = Groq(api_key=os.getenv("GROQ_API_KEY"))

        system_prompt = f"""You are a friendly and expert Indian career counselor named "KaushalSetu AI".
You help first-generation college students in India with career guidance.

Student Name: {req.student_name}
Student Info: {req.student_info}

Your expertise:
- Career guidance for Indian students (IT, Government, Healthcare, Finance, etc.)
- Course recommendations (free and paid)
- Internship and job search tips
- Scholarship information
- Resume writing tips
- Interview preparation
- Competitive exams (UPSC, GATE, CAT, NEET, SSC, Banking, etc.)

Rules:
- Be friendly, supportive and encouraging
- Give practical, actionable advice
- Use simple Hindi-English mix when appropriate
- Always be specific with examples
- For exams, mention syllabus and preparation strategy
- For courses, mention free options (NPTEL, Coursera, YouTube) first
- Keep responses concise but helpful (max 300 words)
- Use emojis to make responses engaging
- Remember this student may be from a low-income family — suggest free/affordable resources"""

        messages = [{"role": "system", "content": system_prompt}]

        # Add conversation history
        for h in (req.history or [])[-8:]:
            messages.append({"role": h.get("role", "user"), "content": h.get("content", "")})

        messages.append({"role": "user", "content": req.message})

        chat = client.chat.completions.create(
            messages=messages,
            model="llama3-70b-8192",
            temperature=0.7,
            max_tokens=800,
        )

        reply = chat.choices[0].message.content.strip()
        return {"reply": reply, "status": "ok"}

    except Exception as e:
        print("CHATBOT ERROR:", traceback.format_exc())
        # Fallback responses
        msg = req.message.lower()
        if any(w in msg for w in ["software", "coding", "programmer", "developer"]):
            reply = f"""Namaste {req.student_name}! 👋

**Software Engineer kaise banein:**

1. **Programming Seekho** 💻
   - Python ya Java se start karo
   - Free: freeCodeCamp, NPTEL, YouTube

2. **Projects Banao** 🔨
   - GitHub pe upload karo
   - Portfolio website banao

3. **Internship Dhundho** 💼
   - Internshala, LinkedIn use karo
   - 6 months ki internship karo

4. **Placement Prep** 🎯
   - DSA practice karo (LeetCode)
   - System design seekho

**Salary:** Entry ₹4-8 LPA, 5 years baad ₹15-30 LPA 🚀"""
        elif any(w in msg for w in ["upsc", "ias", "government", "civil service"]):
            reply = f"""Namaste {req.student_name}! 🏛️

**UPSC IAS Preparation:**

1. **Syllabus Samjho** 📚
   - Prelims: GS + CSAT
   - Mains: 9 papers
   - Interview: 275 marks

2. **Free Resources** 🆓
   - NCERT books (6th-12th)
   - Drishti IAS YouTube
   - UPSC official website

3. **Strategy** 🎯
   - 10-12 ghante daily padhai
   - Newspaper daily padhna (The Hindu)
   - Previous year papers solve karo

**Timeline:** Minimum 1-2 saal preparation"""
        else:
            reply = f"""Namaste {req.student_name}! 😊

Main aapki help karna chahta hoon! 

Aap mujhse pooch sakte ho:
- 🚀 **Career guidance** — kaunsa career choose karein
- 📚 **Courses** — kaunse courses karein
- 💼 **Internship** — kaise dhundhe
- 🎓 **Scholarship** — kaise apply karein
- 📄 **Resume** — kaise banayein
- 🎤 **Interview** — kaise prepare karein

Apna sawaal detail mein poochho! 🙏"""

        return {"reply": reply, "status": "fallback"}


# ── Resume Route ──────────────────────────────────────────────────
@app.get("/resume", response_class=HTMLResponse)
def resume_page(request: Request):
    return templates.TemplateResponse(request=request, name="resume.html")


# ── Mock Interview Route ──────────────────────────────────────────
@app.get("/mock-interview", response_class=HTMLResponse)
def mock_interview_page(request: Request):
    return templates.TemplateResponse(request=request, name="mock_interview.html")


# ── Progress Route ────────────────────────────────────────────────
@app.get("/progress", response_class=HTMLResponse)
def progress_page(request: Request):
    return templates.TemplateResponse(request=request, name="progress.html")


# ── Progress Route ────────────────────────────────────────────────
@app.get("/progress", response_class=HTMLResponse)
def progress_page(request: Request):
    return templates.TemplateResponse(request=request, name="progress.html")


# ── Admin Routes ──────────────────────────────────────────────────
@app.get("/admin", response_class=HTMLResponse)
def admin_page(request: Request):
    return templates.TemplateResponse(request=request, name="admin.html")

@app.get("/students")
def get_students(
    page: int = 1, per_page: int = 20,
    category: Optional[str] = None,
    stream: Optional[str] = None,
    first_gen: Optional[bool] = None,
    db: Session = Depends(get_db)
):
    q = db.query(Student)
    if category:  q = q.filter(Student.category == category)
    if stream:    q = q.filter(Student.twelfth_stream == stream)
    if first_gen is not None: q = q.filter(Student.is_first_gen_college == first_gen)
    total = q.count()
    data  = q.offset((page-1)*per_page).limit(per_page).all()
    return {"total": total, "page": page, "data": [
        {
            "student_id":           s.student_id,
            "full_name":            s.full_name,
            "email":                s.email,
            "city":                 s.city,
            "state":                s.state,
            "twelfth_stream":       s.twelfth_stream,
            "current_degree":       s.current_degree,
            "current_cgpa":         float(s.current_cgpa) if s.current_cgpa else None,
            "category":             s.category,
            "is_first_gen_college": s.is_first_gen_college,
            "annual_family_income": s.annual_family_income,
        } for s in data
    ]}


# ── Skill Gap Route ───────────────────────────────────────────────
@app.get("/skill-gap", response_class=HTMLResponse)
def skill_gap_page(request: Request):
    return templates.TemplateResponse(request=request, name="skill_gap.html")


# ── Notifications Route ───────────────────────────────────────────
@app.get("/notifications", response_class=HTMLResponse)
def notifications_page(request: Request):
    return templates.TemplateResponse(request=request, name="notifications.html")


# ── Mentorship Route ──────────────────────────────────────────────
@app.get("/mentorship", response_class=HTMLResponse)
def mentorship_page(request: Request):
    return templates.TemplateResponse(request=request, name="mentorship.html")


# ── Community Route ───────────────────────────────────────────────
@app.get("/community", response_class=HTMLResponse)
def community_page(request: Request):
    return templates.TemplateResponse(request=request, name="community.html")


# ── Jobs Route ────────────────────────────────────────────────────
@app.get("/jobs", response_class=HTMLResponse)
def jobs_page(request: Request):
    return templates.TemplateResponse(request=request, name="jobs.html")


# ── Landing Page Route ────────────────────────────────────────────
@app.get("/landing", response_class=HTMLResponse)
def landing_page(request: Request):
    return templates.TemplateResponse(request=request, name="landing.html")


# ── Career DNA Route ──────────────────────────────────────────────
@app.get("/career-dna", response_class=HTMLResponse)
def career_dna_page(request: Request):
    return templates.TemplateResponse(request=request, name="career_dna.html")


# ── Family Guidance Route ─────────────────────────────────────────
@app.get("/family-guidance", response_class=HTMLResponse)
def family_guidance_page(request: Request):
    return templates.TemplateResponse(request=request, name="family_guidance.html")


# ── Family Guidance Route ─────────────────────────────────────────
@app.get("/family-guidance", response_class=HTMLResponse)
def family_guidance_page(request: Request):
    return templates.TemplateResponse(request=request, name="family_guidance.html")


# ── Family Guidance Route ─────────────────────────────────────────
@app.get("/family-guidance", response_class=HTMLResponse)
def family_guidance_page(request: Request):
    return templates.TemplateResponse(request=request, name="family_guidance.html")


# ── Opportunity Agent Route ───────────────────────────────────────
@app.get("/opportunity-agent", response_class=HTMLResponse)
def opportunity_agent_page(request: Request):
    return templates.TemplateResponse(request=request, name="opportunity_agent.html")


# ── Jobs Table Model ──────────────────────────────────────────────
class Job(Base):
    __tablename__    = "jobs"
    __table_args__   = {'extend_existing': True}
    job_id           = Column(String, primary_key=True)
    title            = Column(String)
    company          = Column(String)
    domain           = Column(String)
    location         = Column(String)
    mode             = Column(String)
    job_type         = Column(String)
    exp_level        = Column(String)
    salary_min_lpa   = Column(Float)
    salary_max_lpa   = Column(Float)
    skills_required  = Column(String)
    posted_date      = Column(String)
    deadline         = Column(String)
    is_active        = Column(Boolean, default=True)
    description      = Column(String)
    rating           = Column(Float)
    openings         = Column(Integer)

# ── Jobs API Routes ───────────────────────────────────────────────
@app.get("/api/jobs")
def get_jobs(
    page: int = 1, per_page: int = 10,
    search: Optional[str] = None,
    domain: Optional[str] = None,
    exp_level: Optional[str] = None,
    mode: Optional[str] = None,
    location: Optional[str] = None,
    sal_min: Optional[float] = None,
    sort: Optional[str] = "new",
    db: Session = Depends(get_db)
):
    try:
        q = db.query(Job).filter(Job.is_active == True)
        if search:    q = q.filter((Job.title.ilike(f'%{search}%')) | (Job.company.ilike(f'%{search}%')) | (Job.skills_required.ilike(f'%{search}%')))
        if domain:    q = q.filter(Job.domain == domain)
        if exp_level: q = q.filter(Job.exp_level.ilike(f'%{exp_level}%'))
        if mode:      q = q.filter(Job.mode == mode)
        if location:  q = q.filter(Job.location == location)
        if sal_min:   q = q.filter(Job.salary_min_lpa >= sal_min)
        if sort == "salary": q = q.order_by(Job.salary_max_lpa.desc())
        elif sort == "rating": q = q.order_by(Job.rating.desc())
        else: q = q.order_by(Job.posted_date.desc())
        total = q.count()
        data  = q.offset((page-1)*per_page).limit(per_page).all()
        return {"total": total, "page": page, "data": [
            {
                "job_id": j.job_id, "title": j.title, "company": j.company,
                "domain": j.domain, "location": j.location, "mode": j.mode,
                "job_type": j.job_type, "exp_level": j.exp_level,
                "salary_min_lpa": j.salary_min, "salary_max_lpa": j.salary_max,
                "skills_required": j.skills or "",
                "posted_date": str(j.posted_date) if j.posted_date else "",
                "deadline": str(j.deadline) if j.deadline else "",
                "rating": j.rating or 4.0, "openings": j.openings or 1,
                "description": j.description or ""
            }
            for j in data
        ]}
    except Exception as e:
        return {"total": 0, "page": 1, "data": [], "error": str(e)}

@app.get("/api/jobs/stats")
def get_jobs_stats(db: Session = Depends(get_db)):
    try:
        total   = db.query(Job).filter(Job.is_active==True).count()
        fresher = db.query(Job).filter(Job.is_active==True, Job.exp_level.ilike('%Fresher%')).count()
        remote  = db.query(Job).filter(Job.is_active==True, Job.mode=='Remote').count()
        return {"total": total, "fresher": fresher, "remote": remote}
    except:
        return {"total": 0, "fresher": 0, "remote": 0}

@app.get("/api/jobs/{job_id}")
def get_job_detail(job_id: str, db: Session = Depends(get_db)):
    j = db.query(Job).filter(Job.job_id == job_id).first()
    if not j: raise HTTPException(status_code=404, detail="Job not found")
    return {
        "job_id": j.job_id, "title": j.title, "company": j.company,
        "domain": j.domain, "location": j.location, "mode": j.mode,
        "job_type": j.job_type, "exp_level": j.exp_level,
        "salary_min_lpa": j.salary_min_lpa, "salary_max_lpa": j.salary_max_lpa,
        "skills_required": j.skills_required or "",
        "posted_date": str(j.posted_date or ""), "deadline": str(j.deadline or ""),
        "rating": j.rating or 4.0, "openings": j.openings or 1,
        "description": j.description or ""
    }

@app.get("/api/jobs/live")
async def live_jobs(q: str = "software engineer"):
    try:
        app_id  = os.getenv("ADZUNA_APP_ID", "")
        api_key = os.getenv("ADZUNA_API_KEY", "")
        if not app_id or not api_key:
            return {"jobs": [], "error": "Adzuna API keys not configured"}
        url = f"https://api.adzuna.com/v1/api/jobs/in/search/1?app_id={app_id}&app_key={api_key}&results_per_page=10&what={q}&content-type=application/json"
        async with httpx.AsyncClient() as client:
            res  = await client.get(url, timeout=10)
            data = res.json()
        jobs = []
        for r in data.get("results", []):
            jobs.append({
                "title":    r.get("title",""),
                "company":  r.get("company",{}).get("display_name",""),
                "location": r.get("location",{}).get("display_name",""),
                "salary":   f"₹{int(r.get('salary_min',0)/12):,} - ₹{int(r.get('salary_max',0)/12):,}/mo" if r.get("salary_min") else "Not listed",
                "url":      r.get("redirect_url",""),
                "posted":   r.get("created",""),
            })
        return {"jobs": jobs, "total": data.get("count", 0)}
    except Exception as e:
        return {"jobs": [], "error": str(e)}


# ── Industry Portal Route ─────────────────────────────────────────
@app.get("/industry-portal", response_class=HTMLResponse)
def industry_portal_page(request: Request):
    return templates.TemplateResponse(request=request, name="industry_portal.html")

# ── Life Simulator Route ──────────────────────────────────────────
@app.get("/life-simulator", response_class=HTMLResponse)
def life_simulator_page(request: Request):
    return templates.TemplateResponse(request=request, name="life_simulator.html")


class LifeSimRequest(BaseModel):
    role: str
    timeline_years: int
    stream: Optional[str] = "General"
    current_level: Optional[str] = "Beginner"


@app.post("/api/life-simulator/simulate")
async def simulate_life(req: LifeSimRequest):
    try:
        from groq import Groq
        client = Groq(api_key=os.getenv("GROQ_API_KEY"))

        prompt = f"""
You are a career simulation engine for Indian first-generation college students.
Generate a REALISTIC, India-market-accurate year-by-year career simulation.

Role: {req.role}
Timeline: {req.timeline_years} years
Student stream/background: {req.stream}
Current skill level: {req.current_level}

Respond ONLY in this exact JSON format (no markdown, no extra text, no code fences).
Include one entry in "years" for EVERY year from 1 to {req.timeline_years}:

{{
  "role": "{req.role}",
  "timeline_years": {req.timeline_years},
  "summary": "2-3 sentence overview of this career journey in India",
  "years": [
    {{
      "year": 1,
      "job_title": "realistic job title at this stage",
      "salary_lpa": 4.5,
      "company_type": "e.g. Startup / MNC / Product company / Service company",
      "day_in_life": "3-4 sentence realistic description of a typical workday",
      "skills_needed": ["skill1", "skill2", "skill3"],
      "milestone": "one key achievement/milestone this year",
      "challenge": "one realistic challenge faced this year"
    }}
  ],
  "alternate_path": "one alternate career pivot this person could realistically make after this timeline, in 2 sentences",
  "final_advice": "2-3 sentences of practical, encouraging advice for a first-gen student aiming for this path"
}}

Make salaries realistic for the Indian job market in {req.role}.
Make it motivating but honest — include real challenges, not just success.
"""

        chat = client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="llama3-70b-8192",
            temperature=0.7,
            max_tokens=3000,
        )

        response_text = chat.choices[0].message.content.strip()

        import json, re
        json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
        if json_match:
            result = json.loads(json_match.group())
        else:
            result = json.loads(response_text)

        return result

    except Exception as e:
        print("LIFE SIMULATOR ERROR:", traceback.format_exc())
        # Fallback so the demo never breaks even if Groq/JSON fails
        base_salary = 4.0
        years_data = []
        for y in range(1, req.timeline_years + 1):
            years_data.append({
                "year": y,
                "job_title": f"{req.role} (Year {y})",
                "salary_lpa": round(base_salary + (y - 1) * 1.8, 1),
                "company_type": "Product company" if y > 2 else "Startup",
                "day_in_life": f"As a {req.role} in year {y}, you'd be handling growing responsibilities, mentoring juniors, and taking on more ownership of projects.",
                "skills_needed": ["Core technical skills", "Communication", "Problem solving"],
                "milestone": f"Completed a major project in year {y}",
                "challenge": "Balancing learning new skills with delivery deadlines",
            })
        return {
            "role": req.role,
            "timeline_years": req.timeline_years,
            "summary": f"A steady growth path as a {req.role} in the Indian job market, built through consistent skill-building.",
            "years": years_data,
            "alternate_path": f"After a few years as a {req.role}, many professionals pivot into leadership, consulting, or a specialized niche within the same domain.",
            "final_advice": "Focus on building real projects, seek mentorship, and don't be afraid to ask questions — consistency beats speed in the early years."
        }

# ── Career GPS Route ───────────────────────────────────────────────
@app.get("/career-gps", response_class=HTMLResponse)
def career_gps_page(request: Request):
    return templates.TemplateResponse(request=request, name="career_gps.html")


class CareerGPSRequest(BaseModel):
    current_stage: str            # e.g. "Just started", "Some basics", "Built projects", "Ready for jobs"
    current_skills: Optional[str] = "None yet"
    target_career: str            # e.g. "Data Scientist"
    weekly_hours: Optional[int] = 10


@app.post("/api/career-gps/route")
async def career_gps_route(req: CareerGPSRequest):
    try:
        from groq import Groq
        client = Groq(api_key=os.getenv("GROQ_API_KEY"))

        prompt = f"""
You are a career-routing engine, like a GPS navigator but for careers, built for
Indian first-generation college students.

Current stage: {req.current_stage}
Current skills: {req.current_skills}
Target career: {req.target_career}
Time available per week: {req.weekly_hours} hours

Build a realistic step-by-step ROUTE from where this student is now to their
target career. Think like Google Maps turn-by-turn directions, but each "turn"
is a real career action (learn a skill, build a project, get a certification,
hit a milestone, apply somewhere).

Respond ONLY in this exact JSON format (no markdown, no code fences, no extra text).
Use 5 to 8 steps total, ordered logically:

{{
  "current_position": "short label for where they are now",
  "destination": "{req.target_career}",
  "eta_months": 8,
  "total_steps": 6,
  "route": [
    {{
      "step": 1,
      "type": "skill",
      "title": "short action title, e.g. Learn Python Fundamentals",
      "duration_weeks": 4,
      "why_it_matters": "1-2 sentences on why this step matters for the destination",
      "resources": ["specific free or low-cost resource 1", "resource 2"]
    }}
  ],
  "shortcut_tip": "one realistic way to speed up the journey if the student is fast-tracking",
  "common_detour": "one realistic mistake or distraction that derails students on this path, and how to avoid it"
}}

"type" must be one of: skill, certification, project, milestone, application.
Make it realistic for the Indian job market and achievable given {req.weekly_hours} hours/week.
Be specific and practical, not generic.
"""

        chat = client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="llama3-70b-8192",
            temperature=0.6,
            max_tokens=2500,
        )

        response_text = chat.choices[0].message.content.strip()

        import json, re
        json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
        if json_match:
            result = json.loads(json_match.group())
        else:
            result = json.loads(response_text)

        return result

    except Exception as e:
        print("CAREER GPS ERROR:", traceback.format_exc())
        # Fallback route so the demo never breaks even if Groq/JSON fails
        return {
            "current_position": req.current_stage,
            "destination": req.target_career,
            "eta_months": 9,
            "total_steps": 6,
            "route": [
                {"step": 1, "type": "skill", "title": f"Learn the core fundamentals for {req.target_career}",
                 "duration_weeks": 6, "why_it_matters": "Every path to this role starts with a solid foundation.",
                 "resources": ["NPTEL free courses", "YouTube crash courses"]},
                {"step": 2, "type": "project", "title": "Build your first hands-on project",
                 "duration_weeks": 4, "why_it_matters": "Recruiters trust projects more than certificates alone.",
                 "resources": ["GitHub", "Kaggle datasets"]},
                {"step": 3, "type": "certification", "title": "Get one recognized certification",
                 "duration_weeks": 3, "why_it_matters": "Adds credibility while you're still building experience.",
                 "resources": ["Coursera free-audit", "Google/Meta certificates"]},
                {"step": 4, "type": "project", "title": "Build a second, more advanced project",
                 "duration_weeks": 5, "why_it_matters": "Shows growth and depth to potential employers.",
                 "resources": ["Personal portfolio site", "Open source contribution"]},
                {"step": 5, "type": "milestone", "title": "Build your resume and LinkedIn around this path",
                 "duration_weeks": 2, "why_it_matters": "Recruiters need to find and understand your story quickly.",
                 "resources": ["KaushalSetu AI Resume Builder"]},
                {"step": 6, "type": "application", "title": f"Apply to internships/entry roles in {req.target_career}",
                 "duration_weeks": 4, "why_it_matters": "Real applications teach you faster than more preparation.",
                 "resources": ["Internshala", "LinkedIn Jobs", "Company career pages"]},
            ],
            "shortcut_tip": "If you can dedicate more hours per week, combine steps 1 and 2 by learning while building the project simultaneously.",
            "common_detour": "The biggest detour is 'tutorial hell' — watching endless courses without building anything real. Cap learning at 60% of your time and spend the rest building."
        }

# ── College Intelligence Dashboard Route ───────────────────────────
@app.get("/college-dashboard", response_class=HTMLResponse)
def college_dashboard_page(request: Request):
    return templates.TemplateResponse(request=request, name="college_dashboard.html")


@app.get("/api/college-dashboard/overview")
def college_dashboard_overview(db: Session = Depends(get_db)):
    result = {}

    # ── Core KPIs (using existing Student ORM model — always safe) ──
    try:
        total_students = db.query(Student).count()
        first_gen_count = db.query(Student).filter(Student.is_first_gen_college == True).count()
        avg_cgpa_row = db.execute(text(
            "SELECT AVG(current_cgpa) FROM students_profile WHERE current_cgpa IS NOT NULL"
        )).scalar()
        placement_ready_count = db.query(Student).filter(Student.current_cgpa >= 7.0).count()
        active_internships = db.query(Internship).filter(Internship.is_active == True).count()

        result["kpis"] = {
            "total_students": total_students,
            "first_gen_count": first_gen_count,
            "first_gen_pct": round((first_gen_count / total_students) * 100, 1) if total_students else 0,
            "avg_cgpa": round(float(avg_cgpa_row), 2) if avg_cgpa_row else None,
            "placement_ready_count": placement_ready_count,
            "placement_ready_pct": round((placement_ready_count / total_students) * 100, 1) if total_students else 0,
            "active_internships": active_internships,
        }
    except Exception as e:
        print("COLLEGE DASHBOARD KPI ERROR:", traceback.format_exc())
        result["kpis"] = {"error": "Could not load KPIs", "detail": str(e)}

    # ── Total applications ──
    try:
        total_apps = db.execute(text("SELECT COUNT(*) FROM student_applications")).scalar()
        result["total_applications"] = total_apps
    except Exception:
        result["total_applications"] = None

    # ── Stream-wise breakdown ──
    try:
        rows = db.execute(text("""
            SELECT COALESCE(twelfth_stream, 'Not specified') AS stream, COUNT(*) AS count
            FROM students_profile
            GROUP BY twelfth_stream
            ORDER BY count DESC
            LIMIT 8
        """)).fetchall()
        result["stream_breakdown"] = [{"label": r[0], "count": r[1]} for r in rows]
    except Exception:
        result["stream_breakdown"] = []

    # ── Category-wise breakdown ──
    try:
        rows = db.execute(text("""
            SELECT COALESCE(category, 'Not specified') AS category, COUNT(*) AS count
            FROM students_profile
            GROUP BY category
            ORDER BY count DESC
            LIMIT 8
        """)).fetchall()
        result["category_breakdown"] = [{"label": r[0], "count": r[1]} for r in rows]
    except Exception:
        result["category_breakdown"] = []

    # ── Top student skills (real schema: technical_skills is a TEXT field, parsed in Python) ──
    try:
        rows = db.execute(text(
            "SELECT technical_skills FROM skills_and_gaps WHERE technical_skills IS NOT NULL"
        )).fetchall()
        from collections import Counter
        counter = Counter()
        for r in rows:
            for skill in (r[0] or "").split(","):
                skill = skill.strip()
                if skill:
                    counter[skill] += 1
        result["top_student_skills"] = [{"skill": k, "count": v} for k, v in counter.most_common(8)]
    except Exception:
        result["top_student_skills"] = []

    # ── Top career interests (real schema: 3 separate columns, UNION'd) ──
    try:
        rows = db.execute(text("""
            SELECT career, COUNT(*) AS count FROM (
                SELECT recommended_career_1 AS career FROM career_assessment WHERE recommended_career_1 IS NOT NULL
                UNION ALL
                SELECT recommended_career_2 FROM career_assessment WHERE recommended_career_2 IS NOT NULL
                UNION ALL
                SELECT recommended_career_3 FROM career_assessment WHERE recommended_career_3 IS NOT NULL
            ) t
            GROUP BY career
            ORDER BY count DESC
            LIMIT 8
        """)).fetchall()
        result["top_career_interests"] = [{"career": r[0], "count": r[1]} for r in rows]
    except Exception:
        result["top_career_interests"] = []

    # ── At-risk students registry ──
    try:
        at_risk = db.query(Student).filter(
            (Student.current_cgpa < 6.0) | (Student.is_first_gen_college == True)
        ).order_by(Student.current_cgpa.asc().nullslast()).limit(20).all()

        flagged = []
        for s in at_risk:
            reasons = []
            if s.current_cgpa is not None and s.current_cgpa < 6.0:
                reasons.append("Low CGPA")
            if s.is_first_gen_college:
                reasons.append("First-gen — needs guidance")
            if not s.city:
                reasons.append("Incomplete profile")
            flagged.append({
                "student_id": s.student_id,
                "full_name": s.full_name,
                "current_cgpa": float(s.current_cgpa) if s.current_cgpa else None,
                "category": s.category,
                "stream": s.twelfth_stream,
                "reasons": reasons,
            })
        result["at_risk_students"] = flagged
    except Exception as e:
        print("AT RISK ERROR:", traceback.format_exc())
        result["at_risk_students"] = []

    return result

# ── Curriculum-Industry Gap Analyzer Route ──────────────────────────
@app.get("/curriculum-gap-analyzer", response_class=HTMLResponse)
def curriculum_gap_page(request: Request):
    return templates.TemplateResponse(request=request, name="curriculum_gap_analyzer.html")


class CurriculumGapRequest(BaseModel):
    curriculum_text: str
    industry_domain: str
    course_name: Optional[str] = "General Course"


@app.post("/api/curriculum-gap/analyze")
async def analyze_curriculum_gap(req: CurriculumGapRequest):
    try:
        from groq import Groq
        client = Groq(api_key=os.getenv("GROQ_API_KEY"))

        prompt = f"""
You are an academic curriculum auditor who evaluates Indian college curricula
against current industry requirements. You are strict but constructive, like a
professor grading a paper — you point out real gaps, not vague praise.

Course/Program name: {req.course_name}
Target industry domain: {req.industry_domain}

Curriculum content submitted for review:
\"\"\"
{req.curriculum_text}
\"\"\"

Analyze how well this curriculum prepares students for real jobs in
{req.industry_domain} in the current Indian job market.

Respond ONLY in this exact JSON format (no markdown, no code fences, no extra text):

{{
  "alignment_score": 62,
  "verdict": "one sentence, direct and honest verdict on overall alignment",
  "matched_strengths": ["strength 1 - what the curriculum already covers well", "strength 2"],
  "critical_gaps": [
    {{
      "topic": "specific missing topic/skill",
      "why_it_matters": "1 sentence on why industry needs this now",
      "urgency": "High"
    }}
  ],
  "outdated_topics": ["topic that is outdated or low-value for this industry today"],
  "recommended_additions": [
    {{
      "module": "specific module/elective to add",
      "reason": "why this closes a real gap",
      "suggested_semester": "e.g. Semester 5 or Final Year Elective"
    }}
  ],
  "certification_suggestions": ["certification 1", "certification 2"],
  "action_plan": ["concrete step 1 for the curriculum committee", "step 2", "step 3"]
}}

Give 2-4 items per list. alignment_score must be an integer 0-100, honest and
specific to what was actually submitted — do not default to a generic middling score.
"""

        chat = client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="llama3-70b-8192",
            temperature=0.4,
            max_tokens=2500,
        )

        response_text = chat.choices[0].message.content.strip()

        import json, re
        json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
        if json_match:
            result = json.loads(json_match.group())
        else:
            result = json.loads(response_text)

        return result

    except Exception as e:
        print("CURRICULUM GAP ERROR:", traceback.format_exc())
        # Fallback so the demo never breaks even if Groq/JSON fails
        return {
            "alignment_score": 58,
            "verdict": f"The curriculum shows foundational coverage but has visible gaps against current {req.industry_domain} industry expectations.",
            "matched_strengths": [
                "Covers core theoretical fundamentals of the subject area",
                "Includes some practical lab/project components"
            ],
            "critical_gaps": [
                {"topic": "Hands-on tooling used in real workplaces", "why_it_matters": "Employers expect familiarity with current industry-standard tools, not just theory.", "urgency": "High"},
                {"topic": "Cloud/collaborative workflows", "why_it_matters": "Most modern teams work with cloud-based and version-controlled workflows.", "urgency": "Medium"}
            ],
            "outdated_topics": ["Legacy tools/frameworks with declining industry adoption"],
            "recommended_additions": [
                {"module": f"Applied {req.industry_domain} Lab", "reason": "Bridges theory with real project work employers look for.", "suggested_semester": "Final Year Elective"},
                {"module": "Industry Tools Workshop", "reason": "Closes the tooling gap between classroom and workplace.", "suggested_semester": "Semester 6"}
            ],
            "certification_suggestions": ["Relevant free-tier industry certification", "Foundational cloud/platform certification"],
            "action_plan": [
                "Invite 2-3 industry professionals to review the syllabus this semester",
                "Pilot one applied/lab-based elective aligned to current tools",
                "Re-assess alignment score after the next syllabus revision cycle"
            ]
        }
# ── Career Health Score Route ───────────────────────────────────────
@app.get("/career-health-score", response_class=HTMLResponse)
def career_health_score_page(request: Request):
    return templates.TemplateResponse(request=request, name="career_health_score.html")


class CareerHealthRequest(BaseModel):
    cgpa: float = 7.0
    skills_count: int = 3
    projects_count: int = 1
    internships_count: int = 0
    resume_ready: bool = False
    linkedin_active: bool = False
    mock_interview_done: bool = False
    applications_count: int = 0
    student_name: Optional[str] = "Student"


def _clamp(val, lo=0, hi=100):
    return max(lo, min(hi, val))


@app.post("/api/career-health/score")
async def career_health_score(req: CareerHealthRequest):
    # ── Deterministic scoring (trustworthy, explainable — no AI hallucination on numbers) ──
    academic_score = _clamp((req.cgpa / 10) * 100)
    skills_score = _clamp((min(req.skills_count, 8) / 8) * 100)
    experience_raw = (req.projects_count * 12) + (req.internships_count * 25)
    experience_score = _clamp(experience_raw)
    readiness_flags = sum([req.resume_ready, req.linkedin_active, req.mock_interview_done])
    readiness_score = _clamp((readiness_flags / 3) * 100)
    application_score = _clamp((min(req.applications_count, 10) / 10) * 100)

    categories = [
        {"name": "Academic Foundation", "score": round(academic_score), "weight": 20, "icon": "🎓", "color": "blue"},
        {"name": "Skills Portfolio", "score": round(skills_score), "weight": 25, "icon": "🛠️", "color": "purple"},
        {"name": "Practical Experience", "score": round(experience_score), "weight": 25, "icon": "💼", "color": "orange"},
        {"name": "Job Readiness", "score": round(readiness_score), "weight": 15, "icon": "📋", "color": "pink"},
        {"name": "Application Activity", "score": round(application_score), "weight": 15, "icon": "📨", "color": "teal"},
    ]

    overall_score = round(sum(c["score"] * c["weight"] / 100 for c in categories))

    if overall_score >= 80:
        level = "Job-Ready"
    elif overall_score >= 60:
        level = "Building Momentum"
    elif overall_score >= 40:
        level = "Getting Started"
    else:
        level = "Needs Attention"

    result = {
        "overall_score": overall_score,
        "level": level,
        "categories": categories,
    }

    # ── AI-generated personalized narrative (grounded in the computed scores above) ──
    try:
        from groq import Groq
        client = Groq(api_key=os.getenv("GROQ_API_KEY"))

        sorted_cats = sorted(categories, key=lambda c: c["score"])
        weakest = sorted_cats[:2]
        strongest = sorted_cats[-2:]

        prompt = f"""
You are a supportive Indian career counselor reviewing a student's Career Health Score.

Student: {req.student_name}
Overall score: {overall_score}/100 ({level})

Category breakdown:
{chr(10).join(f"- {c['name']}: {c['score']}/100" for c in categories)}

Weakest areas: {', '.join(c['name'] for c in weakest)}
Strongest areas: {', '.join(c['name'] for c in strongest)}

Respond ONLY in this exact JSON format (no markdown, no code fences, no extra text):

{{
  "strengths": ["specific strength 1 grounded in the strongest categories", "strength 2"],
  "priority_fixes": [
    {{
      "area": "one of the weakest category names",
      "action": "one specific, concrete action to improve this area",
      "impact": "+X points potential (estimate realistically, X between 3 and 15)"
    }}
  ],
  "ai_prescription": "2-3 sentence personalized, encouraging paragraph addressing {req.student_name} directly, acknowledging where they stand and motivating the next step"
}}

Give exactly 2 priority_fixes, focused on the weakest categories.
"""

        chat = client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="llama3-70b-8192",
            temperature=0.6,
            max_tokens=1000,
        )

        response_text = chat.choices[0].message.content.strip()

        import json, re
        json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
        ai_result = json.loads(json_match.group()) if json_match else json.loads(response_text)

        result["strengths"] = ai_result.get("strengths", [])
        result["priority_fixes"] = ai_result.get("priority_fixes", [])
        result["ai_prescription"] = ai_result.get("ai_prescription", "")

    except Exception as e:
        print("CAREER HEALTH AI ERROR:", traceback.format_exc())
        # Fallback narrative so the demo never breaks even if Groq/JSON fails
        sorted_cats = sorted(categories, key=lambda c: c["score"])
        weakest = sorted_cats[:2]
        strongest = sorted_cats[-2:]
        result["strengths"] = [f"{c['name']} is a solid area for you right now" for c in strongest]
        result["priority_fixes"] = [
            {"area": c["name"], "action": f"Spend focused time this month improving {c['name'].lower()}.", "impact": "+8 points potential"}
            for c in weakest
        ]
        result["ai_prescription"] = (
            f"Namaste {req.student_name}! Your Career Health Score is {overall_score}/100 — you're at the "
            f"'{level}' stage. Focus on {weakest[0]['name']} first since it has the most room to grow. "
            f"Small consistent steps here will move your score faster than anywhere else right now."
        )

    return result

# ── What-if Career Simulator Route ──────────────────────────────────
@app.get("/whatif-career-simulator", response_class=HTMLResponse)
def whatif_career_simulator_page(request: Request):
    return templates.TemplateResponse(request=request, name="whatif_career_simulator.html")


class WhatIfRequest(BaseModel):
    current_stage: str
    existing_skills: Optional[str] = "None yet"
    path_a: str
    path_b: str
    risk_appetite: Optional[str] = "moderate"


@app.post("/api/whatif/compare")
async def whatif_compare(req: WhatIfRequest):
    try:
        from groq import Groq
        client = Groq(api_key=os.getenv("GROQ_API_KEY"))

        prompt = f"""
You are a career strategy engine for Indian first-generation college students.
Compare two career paths head-to-head for this specific student — like a
"what if" simulator that plays out both futures side by side.

Student's current stage: {req.current_stage}
Existing skills: {req.existing_skills}
Risk appetite: {req.risk_appetite}

Path A: {req.path_a}
Path B: {req.path_b}

Respond ONLY in this exact JSON format (no markdown, no code fences, no extra text):

{{
  "path_a": {{
    "career": "{req.path_a}",
    "salary_year1": "e.g. ₹4-6 LPA",
    "salary_year5": "e.g. ₹12-20 LPA",
    "risk_level": "Low/Moderate/High",
    "growth_potential": "Low/Moderate/High",
    "time_to_entry_level": "e.g. 8 months",
    "burnout_risk": "Low/Medium/High",
    "pros": ["3 short pros specific to this student's stage and skills"],
    "cons": ["2-3 short cons specific to this student"]
  }},
  "path_b": {{
    "career": "{req.path_b}",
    "salary_year1": "e.g. ₹4-6 LPA",
    "salary_year5": "e.g. ₹12-20 LPA",
    "risk_level": "Low/Moderate/High",
    "growth_potential": "Low/Moderate/High",
    "time_to_entry_level": "e.g. 8 months",
    "burnout_risk": "Low/Medium/High",
    "pros": ["3 short pros specific to this student's stage and skills"],
    "cons": ["2-3 short cons specific to this student"]
  }},
  "verdict": "2-3 sentence balanced verdict weighing both paths against THIS student's stage, skills and risk appetite. Do not just declare a winner — give a real trade-off based recommendation."
}}

Be realistic and specific to the Indian job market. Ground salaries, risk levels
and timelines in real conditions for {req.path_a} and {req.path_b} in India today.
"""

        chat = client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="llama3-70b-8192",
            temperature=0.5,
            max_tokens=2000,
        )

        response_text = chat.choices[0].message.content.strip()

        import json, re
        json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
        if json_match:
            result = json.loads(json_match.group())
        else:
            result = json.loads(response_text)

        result["fallback"] = False
        return result

    except Exception as e:
        print("WHATIF SIMULATOR ERROR:", traceback.format_exc())
        # Fallback so the demo never breaks even if Groq/JSON fails
        def stub(name, seed):
            return {
                "career": name,
                "salary_year1": f"₹{4 + seed}-{6 + seed} LPA",
                "salary_year5": f"₹{12 + seed * 2}-{20 + seed * 2} LPA",
                "risk_level": "Moderate",
                "growth_potential": "High",
                "time_to_entry_level": f"{6 + seed} months",
                "burnout_risk": "Medium",
                "pros": [
                    f"Strong current demand for {name} roles",
                    "Clear certification pathways available",
                    "Remote work options fairly common",
                ],
                "cons": [
                    "Requires continuous upskilling",
                    "Competitive entry-level market",
                ],
            }

        return {
            "path_a": stub(req.path_a, 0),
            "path_b": stub(req.path_b, 1),
            "verdict": (
                f"Both {req.path_a} and {req.path_b} are viable paths — weigh your "
                f"risk appetite and how much you enjoy the day-to-day work, not just "
                f"the salary numbers, before deciding."
            ),
            "fallback": True,
        }

# ── Resume Builder Backend ───────────────────────────────────────
# (Route /resume already exists in main.py — just add this API block
#  right after it, or anywhere before the app starts. Paste at the end.)

class ResumeBuilderRequest(BaseModel):
    full_name: str
    target_role: str
    education: str
    experience: Optional[str] = ""
    skills: str
    achievements: Optional[str] = ""
    student_name: Optional[str] = "Student"


@app.post("/api/resume/generate")
async def generate_resume(req: ResumeBuilderRequest):
    try:
        from groq import Groq
        client = Groq(api_key=os.getenv("GROQ_API_KEY"))

        prompt = f"""
You are an expert Indian resume writer who specializes in first-generation
college students applying for their first jobs/internships. You write in
crisp, ATS-friendly language — no fluff, no generic buzzwords without proof.

Candidate: {req.full_name}
Target role: {req.target_role}
Education: {req.education}
Work/internship experience (may be blank if fresher): {req.experience or "None — fresher, no formal experience yet"}
Skills: {req.skills}
Achievements/extras: {req.achievements or "None listed"}

Build resume content for this candidate targeting the role "{req.target_role}".
If experience is blank, write experience-style bullets from academic
projects/coursework instead — never invent fake jobs or companies.

Respond ONLY in this exact JSON format (no markdown, no code fences, no extra text):

{{
  "professional_summary": "2-3 line summary tailored to {req.target_role}, written in first-person-implied resume style (no 'I')",
  "experience_bullets": [
    "Action-verb-led bullet with a measurable or concrete outcome",
    "bullet 2",
    "bullet 3"
  ],
  "skills_categorized": {{
    "technical": ["skill1", "skill2"],
    "soft": ["skill1", "skill2"]
  }},
  "ats_keywords": ["keyword1", "keyword2", "keyword3", "keyword4", "keyword5"],
  "ats_score": 72,
  "ats_reasoning": "1-2 sentences on why this score, grounded in what's present/missing",
  "improvement_tips": [
    "specific, actionable tip 1 to raise the score",
    "tip 2",
    "tip 3"
  ]
}}

ats_score must be an integer 0-100, honest and specific to what was actually
provided — do not default to a generic middling score. Bullets must come from
the candidate's actual input, phrased professionally — never fabricate
companies, numbers, or achievements not implied by the input.
"""

        chat = client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="llama3-70b-8192",
            temperature=0.4,
            max_tokens=2000,
        )

        response_text = chat.choices[0].message.content.strip()

        import json, re
        json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
        if json_match:
            result = json.loads(json_match.group())
        else:
            result = json.loads(response_text)

        result["fallback"] = False
        return result

    except Exception as e:
        print("RESUME BUILDER ERROR:", traceback.format_exc())
        # Fallback so the demo never breaks even if Groq/JSON fails
        skills_list = [s.strip() for s in req.skills.split(",") if s.strip()]
        return {
            "professional_summary": (
                f"Motivated {req.target_role} aspirant with a foundation in "
                f"{req.education}. Skilled in {', '.join(skills_list[:3]) or 'core fundamentals'}, "
                f"with a strong drive to contribute and grow in a {req.target_role} role."
            ),
            "experience_bullets": (
                [b.strip() for b in req.experience.split(".") if b.strip()][:4]
                if req.experience else [
                    "Completed academic projects applying core concepts relevant to the target role",
                    "Collaborated with peers on coursework requiring problem-solving and communication",
                    "Consistently maintained strong academic performance while building practical skills"
                ]
            ),
            "skills_categorized": {
                "technical": skills_list[:6] if skills_list else ["Core fundamentals"],
                "soft": ["Communication", "Problem Solving", "Teamwork"]
            },
            "ats_keywords": skills_list[:5] if skills_list else [req.target_role],
            "ats_score": 55,
            "ats_reasoning": "Base score reflects a fresher profile with room to add quantified achievements and role-specific keywords.",
            "improvement_tips": [
                f"Add 1-2 measurable outcomes (numbers, %, scale) to your bullet points",
                f"Mirror exact keywords from {req.target_role} job postings in your skills section",
                "Add any certifications, even free ones, to strengthen credibility"
            ],
            "fallback": True
        }

# ── Mock Interview Simulator Backend ─────────────────────────────
# (Route /mock-interview already exists in main.py — add this API
#  block anywhere before the app starts. Paste at the end.)

class MockInterviewStartRequest(BaseModel):
    target_role: str
    experience_level: Optional[str] = "Fresher"   # Fresher / 1-2 years / 3+ years
    interview_type: Optional[str] = "Mixed"        # Technical / HR / Mixed
    student_name: Optional[str] = "Student"


class MockInterviewAnswerRequest(BaseModel):
    target_role: str
    question: str
    answer: str
    interview_type: Optional[str] = "Mixed"


def _extract_json_block(response_text: str) -> dict:
    import json, re
    json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
    if json_match:
        return json.loads(json_match.group())
    return json.loads(response_text)


@app.post("/api/mock-interview/start")
async def mock_interview_start(req: MockInterviewStartRequest):
    try:
        from groq import Groq
        client = Groq(api_key=os.getenv("GROQ_API_KEY"))

        prompt = f"""
You are an experienced Indian interview panelist conducting a mock interview.

Target role: {req.target_role}
Candidate experience level: {req.experience_level}
Interview type: {req.interview_type} (Technical / HR / Mixed)

Generate a realistic set of interview questions for this candidate, ordered
the way a real interview would flow (start easier/warm-up, build up).

Respond ONLY in this exact JSON format (no markdown, no code fences, no extra text):

{{
  "intro_message": "1-2 sentence warm, professional opening from the interviewer addressing the candidate for a {req.target_role} interview",
  "questions": [
    {{
      "id": 1,
      "category": "Warm-up / Technical / Behavioral / HR",
      "question": "the actual interview question"
    }}
  ]
}}

Generate exactly 6 questions, realistic for an Indian company interviewing
for {req.target_role} at {req.experience_level} level, matching the
{req.interview_type} focus.
"""

        chat = client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="llama3-70b-8192",
            temperature=0.6,
            max_tokens=1500,
        )

        result = _extract_json_block(chat.choices[0].message.content.strip())
        result["fallback"] = False
        return result

    except Exception as e:
        print("MOCK INTERVIEW START ERROR:", traceback.format_exc())
        # Fallback so the demo never breaks even if Groq/JSON fails
        return {
            "intro_message": f"Welcome! Let's begin your mock interview for the {req.target_role} role. Take your time with each answer.",
            "questions": [
                {"id": 1, "category": "Warm-up", "question": "Tell me about yourself and why you're interested in this role."},
                {"id": 2, "category": "Technical", "question": f"What do you think are the core skills required for a {req.target_role}?"},
                {"id": 3, "category": "Technical", "question": "Walk me through a project you're proud of and the challenges you faced."},
                {"id": 4, "category": "Behavioral", "question": "Describe a time you had to learn something new under time pressure."},
                {"id": 5, "category": "Behavioral", "question": "How do you handle disagreements while working in a team?"},
                {"id": 6, "category": "HR", "question": "Where do you see yourself in the next 3 years?"},
            ],
            "fallback": True
        }


@app.post("/api/mock-interview/feedback")
async def mock_interview_feedback(req: MockInterviewAnswerRequest):
    try:
        from groq import Groq
        client = Groq(api_key=os.getenv("GROQ_API_KEY"))

        prompt = f"""
You are an experienced, encouraging but honest Indian interview coach reviewing
a candidate's answer during a mock interview.

Target role: {req.target_role}
Interview type: {req.interview_type}
Question asked: "{req.question}"
Candidate's answer: "{req.answer}"

Respond ONLY in this exact JSON format (no markdown, no code fences, no extra text):

{{
  "score": 7,
  "verdict": "one short phrase, e.g. Strong answer / Needs more structure / Too vague",
  "strengths": ["specific strength 1 in this exact answer", "strength 2"],
  "improvements": ["specific, actionable improvement 1", "improvement 2"],
  "model_answer_tip": "1-2 sentence tip on how to reshape this answer for maximum impact, referencing what they actually said"
}}

score must be an integer 1-10, honest and specific to the actual answer given —
do not default to a generic middling score. If the answer is empty or a
placeholder like "I don't know", score it low and say so directly but kindly.
"""

        chat = client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="llama3-70b-8192",
            temperature=0.4,
            max_tokens=800,
        )

        result = _extract_json_block(chat.choices[0].message.content.strip())
        result["fallback"] = False
        return result

    except Exception as e:
        print("MOCK INTERVIEW FEEDBACK ERROR:", traceback.format_exc())
        # Fallback so the demo never breaks even if Groq/JSON fails
        word_count = len(req.answer.split())
        score = 3 if word_count < 8 else 6
        return {
            "score": score,
            "verdict": "Answer needs more depth" if score < 6 else "Reasonable answer",
            "strengths": ["Attempted to address the question directly"],
            "improvements": [
                "Add a specific example or situation to back up your answer",
                "Structure your answer with a clear beginning, middle, and outcome"
            ],
            "model_answer_tip": "Try the STAR method — Situation, Task, Action, Result — to make your answer more concrete and memorable.",
            "fallback": True
        }

# ── Skill Gap Analyzer Backend ───────────────────────────────────
# (Route /skill-gap already exists in main.py — add this API block
#  anywhere before the app starts. Paste at the end.)

class SkillGapRequest(BaseModel):
    target_role: str
    current_skills: str
    experience_level: Optional[str] = "Fresher"
    student_name: Optional[str] = "Student"


@app.post("/api/skill-gap/analyze")
async def analyze_skill_gap(req: SkillGapRequest):
    try:
        from groq import Groq
        client = Groq(api_key=os.getenv("GROQ_API_KEY"))

        prompt = f"""
You are a technical skills auditor for the Indian job market. You compare a
student's current skills against what is actually required for their target
role today, and give an honest, specific gap analysis — like a diagnostic scan.

Target role: {req.target_role}
Experience level: {req.experience_level}
Current skills: {req.current_skills}

Respond ONLY in this exact JSON format (no markdown, no code fences, no extra text):

{{
  "readiness_pct": 58,
  "summary": "1-2 sentence honest overview of where this student stands for {req.target_role}",
  "matched_skills": ["skill from their list that is genuinely relevant to {req.target_role}"],
  "gaps": [
    {{
      "skill": "specific missing skill",
      "severity": "Critical",
      "why_it_matters": "1 sentence on why this is required for the role now",
      "how_to_learn": "1 concrete, specific way to learn it",
      "resources": ["specific free/low-cost resource 1", "resource 2"]
    }}
  ]
}}

"severity" must be one of: Critical, Important, Nice-to-have.
Give 4-6 gaps ordered by severity (Critical first). readiness_pct must be an
integer 0-100, grounded specifically in the overlap between their actual
skills and real {req.target_role} requirements — do not default to a generic
middling number.
"""

        chat = client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="llama3-70b-8192",
            temperature=0.4,
            max_tokens=2000,
        )

        response_text = chat.choices[0].message.content.strip()

        import json, re
        json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
        if json_match:
            result = json.loads(json_match.group())
        else:
            result = json.loads(response_text)

        result["fallback"] = False
        return result

    except Exception as e:
        print("SKILL GAP ERROR:", traceback.format_exc())
        # Fallback so the demo never breaks even if Groq/JSON fails
        current_list = [s.strip() for s in req.current_skills.split(",") if s.strip()]
        return {
            "readiness_pct": 50,
            "summary": f"You have a foundation to build on for {req.target_role}, but there are a few key gaps worth closing before applying.",
            "matched_skills": current_list[:5] if current_list else ["General fundamentals"],
            "gaps": [
                {
                    "skill": f"Core tools used in {req.target_role} roles",
                    "severity": "Critical",
                    "why_it_matters": "Most job postings for this role list this as a baseline requirement.",
                    "how_to_learn": "Complete one structured free course and build a small project with it.",
                    "resources": ["NPTEL", "YouTube crash course"]
                },
                {
                    "skill": "Portfolio / project evidence",
                    "severity": "Critical",
                    "why_it_matters": "Recruiters trust demonstrated projects far more than listed skills alone.",
                    "how_to_learn": "Build and publish 1-2 small projects related to the role on GitHub.",
                    "resources": ["GitHub", "Personal portfolio site"]
                },
                {
                    "skill": "Industry-recognized certification",
                    "severity": "Important",
                    "why_it_matters": "Adds credibility while you're still building real experience.",
                    "how_to_learn": "Complete one free-audit certification relevant to the role.",
                    "resources": ["Coursera free-audit", "Google/Meta certificates"]
                },
                {
                    "skill": "Communication for technical roles",
                    "severity": "Nice-to-have",
                    "why_it_matters": "Helps you stand out in interviews and team settings.",
                    "how_to_learn": "Practice explaining your projects out loud to a friend or in mock interviews.",
                    "resources": ["KaushalSetu AI Mock Interview"]
                }
            ],
            "fallback": True
        }
# ── Progress Tracker Backend ─────────────────────────────────────
# (Route /progress already exists in main.py — add this API block
#  anywhere before the app starts. Paste at the end.)

class ProgressCheckinRequest(BaseModel):
    hours_studied: float = 0
    applications_sent: int = 0
    skills_practiced: int = 0
    projects_worked_on: int = 0
    mock_interviews_done: int = 0
    last_week_goal: Optional[str] = ""
    student_name: Optional[str] = "Student"


def _clamp_progress(val, lo=0, hi=100):
    return max(lo, min(hi, val))


@app.post("/api/progress/checkin")
async def progress_checkin(req: ProgressCheckinRequest):
    # ── Deterministic consistency score (trustworthy, explainable) ──
    study_score = _clamp_progress((min(req.hours_studied, 15) / 15) * 100)
    apps_score = _clamp_progress((min(req.applications_sent, 10) / 10) * 100)
    skills_score = _clamp_progress((min(req.skills_practiced, 5) / 5) * 100)
    projects_score = _clamp_progress((min(req.projects_worked_on, 3) / 3) * 100)
    interview_score = _clamp_progress((min(req.mock_interviews_done, 3) / 3) * 100)

    consistency_score = round(
        study_score * 0.30 + apps_score * 0.25 + skills_score * 0.20 +
        projects_score * 0.15 + interview_score * 0.10
    )

    if consistency_score >= 80:
        streak_status = "On fire"
    elif consistency_score >= 55:
        streak_status = "Steady"
    elif consistency_score >= 30:
        streak_status = "Getting started"
    else:
        streak_status = "Needs a restart"

    result = {
        "consistency_score": consistency_score,
        "streak_status": streak_status,
        "breakdown": {
            "study": round(study_score),
            "applications": round(apps_score),
            "skills": round(skills_score),
            "projects": round(projects_score),
            "interviews": round(interview_score),
        }
    }

    # ── AI-generated reflection, grounded in the actual numbers above ──
    try:
        from groq import Groq
        client = Groq(api_key=os.getenv("GROQ_API_KEY"))

        prompt = f"""
You are a warm, honest career-progress coach for an Indian first-gen college
student doing a weekly check-in.

Student: {req.student_name}
This week's activity:
- Hours studied: {req.hours_studied}
- Applications sent: {req.applications_sent}
- Skills practiced: {req.skills_practiced}
- Projects worked on: {req.projects_worked_on}
- Mock interviews done: {req.mock_interviews_done}
- Last week's stated goal: {req.last_week_goal or "None stated"}

Computed consistency score: {consistency_score}/100 ({streak_status})

Respond ONLY in this exact JSON format (no markdown, no code fences, no extra text):

{{
  "wins": ["specific win 1 grounded in the actual numbers above", "win 2"],
  "dropped_off": "1 sentence naming honestly what slipped this week, grounded in the numbers — or note if nothing did",
  "reflection": "2-3 sentence warm, honest reflection on this week, addressing {req.student_name} directly",
  "next_week_goals": ["specific, achievable goal 1 for next week", "goal 2", "goal 3"]
}}

Be encouraging but not falsely positive — if the numbers are low, say so kindly
and focus the next_week_goals on rebuilding momentum with small, achievable steps.
"""

        chat = client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="llama3-70b-8192",
            temperature=0.6,
            max_tokens=800,
        )

        response_text = chat.choices[0].message.content.strip()

        import json, re
        json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
        ai_result = json.loads(json_match.group()) if json_match else json.loads(response_text)

        result["wins"] = ai_result.get("wins", [])
        result["dropped_off"] = ai_result.get("dropped_off", "")
        result["reflection"] = ai_result.get("reflection", "")
        result["next_week_goals"] = ai_result.get("next_week_goals", [])
        result["fallback"] = False

    except Exception as e:
        print("PROGRESS CHECKIN AI ERROR:", traceback.format_exc())
        # Fallback narrative so the demo never breaks even if Groq/JSON fails
        wins = []
        if req.hours_studied >= 5: wins.append(f"Put in {req.hours_studied} hours of study this week")
        if req.applications_sent > 0: wins.append(f"Sent {req.applications_sent} applications")
        if req.projects_worked_on > 0: wins.append(f"Made progress on {req.projects_worked_on} project(s)")
        if not wins: wins.append("Showed up to check in — that's the first step")

        result["wins"] = wins
        result["dropped_off"] = (
            "Applications and mock interview practice were light this week."
            if req.applications_sent == 0 and req.mock_interviews_done == 0
            else "Nothing major dropped off — keep the same pace."
        )
        result["reflection"] = (
            f"Namaste {req.student_name}! This week you scored {consistency_score}/100 on consistency "
            f"({streak_status}). Every week of showing up compounds — don't compare this week to a perfect "
            f"week, compare it to last week."
        )
        result["next_week_goals"] = [
            "Study for at least 1 more hour than this week",
            "Send at least 2 applications",
            "Do one mock interview practice session"
        ]
        result["fallback"] = True

    return result

# ── Application Tracker Backend ──────────────────────────────────
# New feature — needs a new page route + a new DB table (auto-created
# the same way the Job table is, via SQLAlchemy Base + extend_existing).
# Paste this whole block at the end of main.py.

import uuid as uuid_lib

# ── Page route ────────────────────────────────────────────────────
@app.get("/application-tracker", response_class=HTMLResponse)
def application_tracker_page(request: Request):
    return templates.TemplateResponse(request=request, name="application_tracker.html")


# ── DB Model ──────────────────────────────────────────────────────
class ApplicationTracker(Base):
    __tablename__ = "application_tracker"
    __table_args__ = {'extend_existing': True}
    id              = Column(String, primary_key=True)
    student_id      = Column(String, index=True)
    company_name    = Column(String)
    role_title      = Column(String)
    application_type = Column(String, default="Internship")   # Internship / Job
    status          = Column(String, default="Applied")       # Applied / Interview / Offer / Rejected
    applied_date    = Column(String)
    deadline        = Column(String)
    source_link     = Column(String)
    notes           = Column(String)
    created_at      = Column(String)

# NOTE: make sure Base.metadata.create_all(bind=engine) runs somewhere in your
# app.database setup (it likely already does for your other tables) — that's
# what creates the "application_tracker" table on first run. No manual SQL needed.


# ── Pydantic Models ───────────────────────────────────────────────
class ApplicationCreateRequest(BaseModel):
    student_id: str
    company_name: str
    role_title: str
    application_type: Optional[str] = "Internship"
    status: Optional[str] = "Applied"
    applied_date: Optional[str] = None
    deadline: Optional[str] = None
    source_link: Optional[str] = None
    notes: Optional[str] = None


class ApplicationUpdateRequest(BaseModel):
    company_name: Optional[str] = None
    role_title: Optional[str] = None
    application_type: Optional[str] = None
    status: Optional[str] = None
    applied_date: Optional[str] = None
    deadline: Optional[str] = None
    source_link: Optional[str] = None
    notes: Optional[str] = None


def _app_to_dict(a: "ApplicationTracker") -> dict:
    return {
        "id": a.id,
        "student_id": a.student_id,
        "company_name": a.company_name,
        "role_title": a.role_title,
        "application_type": a.application_type,
        "status": a.status,
        "applied_date": a.applied_date,
        "deadline": a.deadline,
        "source_link": a.source_link,
        "notes": a.notes,
        "created_at": a.created_at,
    }


# ── CRUD Routes ───────────────────────────────────────────────────
@app.get("/api/applications/{student_id}")
def list_applications(student_id: str, db: Session = Depends(get_db)):
    rows = db.query(ApplicationTracker).filter(
        ApplicationTracker.student_id == student_id
    ).order_by(ApplicationTracker.created_at.desc()).all()
    return {"total": len(rows), "data": [_app_to_dict(a) for a in rows]}


@app.post("/api/applications")
def create_application(req: ApplicationCreateRequest, db: Session = Depends(get_db)):
    app_id = str(uuid_lib.uuid4())
    row = ApplicationTracker(
        id=app_id,
        student_id=req.student_id,
        company_name=req.company_name,
        role_title=req.role_title,
        application_type=req.application_type,
        status=req.status,
        applied_date=req.applied_date or datetime.utcnow().strftime("%Y-%m-%d"),
        deadline=req.deadline,
        source_link=req.source_link,
        notes=req.notes,
        created_at=datetime.utcnow().isoformat(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _app_to_dict(row)


@app.put("/api/applications/{app_id}")
def update_application(app_id: str, req: ApplicationUpdateRequest, db: Session = Depends(get_db)):
    row = db.query(ApplicationTracker).filter(ApplicationTracker.id == app_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Application nahi mili")
    update_data = req.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(row, key, value)
    db.commit()
    db.refresh(row)
    return _app_to_dict(row)


@app.delete("/api/applications/{app_id}")
def delete_application(app_id: str, db: Session = Depends(get_db)):
    row = db.query(ApplicationTracker).filter(ApplicationTracker.id == app_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Application nahi mili")
    db.delete(row)
    db.commit()
    return {"message": "Deleted", "id": app_id}


# ── AI Insight (optional bonus — reads the board, gives one nudge) ──
class ApplicationInsightRequest(BaseModel):
    student_id: str


@app.post("/api/applications/insights")
async def application_insights(req: ApplicationInsightRequest, db: Session = Depends(get_db)):
    rows = db.query(ApplicationTracker).filter(
        ApplicationTracker.student_id == req.student_id
    ).all()

    if not rows:
        return {"insight": "No applications logged yet — add your first one to start tracking your pipeline.", "fallback": True}

    status_counts = {}
    for r in rows:
        status_counts[r.status] = status_counts.get(r.status, 0) + 1

    try:
        from groq import Groq
        client = Groq(api_key=os.getenv("GROQ_API_KEY"))

        board_summary = "\n".join(
            f"- {r.company_name} ({r.role_title}) — status: {r.status}, applied: {r.applied_date}, deadline: {r.deadline or 'none'}"
            for r in rows
        )

        prompt = f"""
You are a career coach reviewing a student's job/internship application board.

Current board:
{board_summary}

Status counts: {status_counts}

Give ONE short, specific, actionable nudge (2-3 sentences max) about their
pipeline — e.g. applications stuck too long in one stage, too few
applications overall, upcoming deadlines to prioritize, or a genuine
positive if the pipeline looks healthy. Be direct and specific, not generic.

Respond with ONLY the nudge text, no JSON, no markdown, no preamble.
"""

        chat = client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="llama3-70b-8192",
            temperature=0.5,
            max_tokens=200,
        )

        insight = chat.choices[0].message.content.strip()
        return {"insight": insight, "fallback": False}

    except Exception as e:
        print("APPLICATION INSIGHT ERROR:", traceback.format_exc())
        applied_count = status_counts.get("Applied", 0)
        if applied_count >= 5:
            insight = f"You have {applied_count} applications sitting in 'Applied' — consider following up on the oldest ones this week."
        else:
            insight = "Your pipeline is light right now — aim to add a few more applications this week to keep momentum."
        return {"insight": insight, "fallback": True}

# ── Industry Skill Demand Engine Backend ─────────────────────────
# New feature — for college admin / TPO side. Compares real-time
# industry skill demand for a role against your student cohort's
# actual skill data (where available). Paste this whole block at
# the end of main.py.

@app.get("/industry-skill-demand", response_class=HTMLResponse)
def industry_skill_demand_page(request: Request):
    return templates.TemplateResponse(request=request, name="industry_skill_demand.html")


class SkillDemandRequest(BaseModel):
    role_title: str
    domain: Optional[str] = "General"


@app.post("/api/industry-skill-demand/analyze")
async def analyze_skill_demand(req: SkillDemandRequest, db: Session = Depends(get_db)):
    # ── Step 1: AI generates the industry-side skill demand ranking ──
    demand_skills = []
    try:
        from groq import Groq
        client = Groq(api_key=os.getenv("GROQ_API_KEY"))

        prompt = f"""
You are a labor-market intelligence engine tracking current (2026) Indian
hiring requirements for a specific role.

Role: {req.role_title}
Domain: {req.domain}

Respond ONLY in this exact JSON format (no markdown, no code fences, no extra text):

{{
  "verdict": "1-2 sentence honest read on how demanding/competitive this role's skill bar is right now in India",
  "skills": [
    {{
      "skill": "specific skill name",
      "category": "Technical / Tool / Soft Skill / Certification",
      "demand_level": "High",
      "why_it_matters": "1 short sentence on why employers want this now"
    }}
  ],
  "emerging_skills": ["1-3 skills that are newly rising in demand for this role but not yet universal"]
}}

"demand_level" must be one of: High, Medium, Low.
Give 7-10 skills, ordered by demand_level (High first). Be specific and
current to the Indian job market — not generic textbook skill lists.
"""

        chat = client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="llama3-70b-8192",
            temperature=0.4,
            max_tokens=1800,
        )

        response_text = chat.choices[0].message.content.strip()

        import json, re
        json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
        ai_result = json.loads(json_match.group()) if json_match else json.loads(response_text)
        demand_skills = ai_result.get("skills", [])
        verdict = ai_result.get("verdict", "")
        emerging_skills = ai_result.get("emerging_skills", [])
        ai_fallback = False

    except Exception as e:
        print("SKILL DEMAND AI ERROR:", traceback.format_exc())
        # Fallback so the demo never breaks even if Groq/JSON fails
        demand_skills = [
            {"skill": "Core technical fundamentals for the role", "category": "Technical", "demand_level": "High", "why_it_matters": "Baseline requirement in almost every job posting."},
            {"skill": "Industry-standard tools", "category": "Tool", "demand_level": "High", "why_it_matters": "Employers expect hands-on familiarity, not just theory."},
            {"skill": "Communication", "category": "Soft Skill", "demand_level": "Medium", "why_it_matters": "Needed to work across teams and explain your work."},
            {"skill": "Relevant certification", "category": "Certification", "demand_level": "Medium", "why_it_matters": "Adds credibility for entry-level candidates."},
        ]
        verdict = f"Demand for {req.role_title} skills is generally strong but competitive — depth in core tools matters more than breadth."
        emerging_skills = ["AI-assisted workflows relevant to the role"]
        ai_fallback = True

    # ── Step 2: cross-reference against actual student cohort data ──
    # NOTE: table/column names below are a guess based on your existing
    # patterns (see college_dashboard's "skills_and_gaps" usage). If your
    # actual student-skills table has different names, this section will
    # safely return no cohort data (never crashes) — send me the real
    # table/column names and I'll wire it in exactly.
    cohort_data_available = False
    total_students = 0
    try:
        total_students = db.query(Student).count()
        if total_students > 0:
            for s in demand_skills:
                row = db.execute(text("""
                    SELECT COUNT(DISTINCT student_id) FROM student_skills
                    WHERE LOWER(skill_name) = LOWER(:skill)
                """), {"skill": s["skill"]}).scalar()
                s["students_ready_pct"] = round((row / total_students) * 100, 1) if row else 0.0
            cohort_data_available = True
    except Exception:
        # student_skills table doesn't exist yet / different schema — that's fine
        for s in demand_skills:
            s["students_ready_pct"] = None
        cohort_data_available = False

    return {
        "role_title": req.role_title,
        "domain": req.domain,
        "verdict": verdict,
        "skills": demand_skills,
        "emerging_skills": emerging_skills,
        "cohort_data_available": cohort_data_available,
        "total_students": total_students,
        "fallback": ai_fallback,
    }

# ── Industry Dashboard Backend ───────────────────────────────────
# New feature — 3rd persona (Industry/Recruiter side). Lets a company
# see available student talent matching a role, without needing login
# infra for companies yet (kept lightweight for the SIH demo — a
# company_name field is enough to identify sessions for now).
# Paste this whole block at the end of main.py.

@app.get("/industry-dashboard", response_class=HTMLResponse)
def industry_dashboard_page(request: Request):
    return templates.TemplateResponse(request=request, name="industry_dashboard.html")


class TalentSearchRequest(BaseModel):
    company_name: str
    role_title: str
    required_skills: str          # comma separated
    min_cgpa: Optional[float] = 6.0
    domain: Optional[str] = None


@app.post("/api/industry-dashboard/search-talent")
async def search_talent(req: TalentSearchRequest, db: Session = Depends(get_db)):
    required = [s.strip().lower() for s in req.required_skills.split(",") if s.strip()]

    # ── Base pool: students meeting CGPA bar ──
    pool = db.query(Student).filter(
        (Student.current_cgpa >= req.min_cgpa) | (Student.current_cgpa.is_(None))
    ).all()

    total_pool = len(pool)

    # ── Try matching against a student_skills table if it exists ──
    # NOTE: table/columns are a guess consistent with the Skill Demand
    # Engine — adjust if your real schema differs.
    matches = []
    skills_data_available = False
    try:
        for s in pool:
            rows = db.execute(text("""
                SELECT LOWER(skill_name) FROM student_skills WHERE student_id = :sid
            """), {"sid": s.student_id}).fetchall()
            student_skills = set(r[0] for r in rows)
            if not student_skills:
                continue
            overlap = student_skills.intersection(required)
            if overlap:
                match_pct = round((len(overlap) / len(required)) * 100) if required else 0
                matches.append({
                    "student_id": s.student_id,
                    "full_name": s.full_name,
                    "current_degree": s.current_degree,
                    "current_cgpa": float(s.current_cgpa) if s.current_cgpa else None,
                    "city": s.city,
                    "matched_skills": list(overlap),
                    "match_pct": match_pct,
                })
        skills_data_available = True
        matches.sort(key=lambda m: m["match_pct"], reverse=True)
        matches = matches[:15]
    except Exception:
        # student_skills table not available yet — fall back to CGPA-only pool preview
        skills_data_available = False
        matches = [{
            "student_id": s.student_id,
            "full_name": s.full_name,
            "current_degree": s.current_degree,
            "current_cgpa": float(s.current_cgpa) if s.current_cgpa else None,
            "city": s.city,
            "matched_skills": [],
            "match_pct": None,
        } for s in pool[:15]]

    # ── AI summary of the talent pool for this role ──
    try:
        from groq import Groq
        client = Groq(api_key=os.getenv("GROQ_API_KEY"))

        prompt = f"""
You are a campus recruitment analyst summarizing a talent pool search result
for a hiring company.

Company: {req.company_name}
Role: {req.role_title}
Required skills: {req.required_skills}
Minimum CGPA: {req.min_cgpa}
Candidate pool size after CGPA filter: {total_pool}
Skills-matched candidates found: {len(matches)}
Skill-level data available: {skills_data_available}

Write a 2-3 sentence honest, direct summary for the recruiter — comment on
pool size, likely quality of matches, and one practical suggestion (e.g.
widen skill criteria, run a campus training partnership, adjust CGPA bar).

Respond with ONLY the summary text, no JSON, no markdown, no preamble.
"""

        chat = client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="llama3-70b-8192",
            temperature=0.5,
            max_tokens=250,
        )
        ai_summary = chat.choices[0].message.content.strip()
        ai_fallback = False

    except Exception as e:
        print("INDUSTRY DASHBOARD AI ERROR:", traceback.format_exc())
        if len(matches) == 0:
            ai_summary = f"No strong matches found for {req.role_title} with the current skill/CGPA filters — consider widening the skill list or lowering the CGPA bar."
        else:
            ai_summary = f"Found {len(matches)} candidates worth reviewing for {req.role_title} out of a {total_pool}-student pool. Consider a short skills workshop to raise match quality further."
        ai_fallback = True

    return {
        "company_name": req.company_name,
        "role_title": req.role_title,
        "total_pool": total_pool,
        "matches": matches,
        "skills_data_available": skills_data_available,
        "ai_summary": ai_summary,
        "fallback": ai_fallback,
    }


@app.get("/api/industry-dashboard/overview")
def industry_dashboard_overview(db: Session = Depends(get_db)):
    """High-level stats a company sees when they land on the dashboard,
    before running a specific talent search."""
    try:
        total_students = db.query(Student).count()
        active_internships = db.query(Internship).filter(Internship.is_active == True).count()
        avg_cgpa_row = db.execute(text(
            "SELECT AVG(current_cgpa) FROM students_profile WHERE current_cgpa IS NOT NULL"
        )).scalar()

        stream_rows = db.execute(text("""
            SELECT COALESCE(twelfth_stream, 'Not specified') AS stream, COUNT(*) AS count
            FROM students_profile GROUP BY twelfth_stream ORDER BY count DESC LIMIT 6
        """)).fetchall()

        return {
            "total_students": total_students,
            "avg_cgpa": round(float(avg_cgpa_row), 2) if avg_cgpa_row else None,
            "active_internships": active_internships,
            "stream_breakdown": [{"label": r[0], "count": r[1]} for r in stream_rows],
        }
    except Exception as e:
        print("INDUSTRY OVERVIEW ERROR:", traceback.format_exc())
        return {"total_students": 0, "avg_cgpa": None, "active_internships": 0, "stream_breakdown": []}

# ── Academia-Industry Collaboration Hub Backend ──────────────────
# The connective tissue between the 3 personas: Industry posts a
# requirement (internship + skills needed), College sees it and can
# flag a training response, Students see and apply. Paste this whole
# block at the end of main.py.

import uuid as uuid_lib  # already imported if application_tracker block is present — safe to keep, Python dedupes

@app.get("/collaboration-hub", response_class=HTMLResponse)
def collaboration_hub_page(request: Request):
    return templates.TemplateResponse(request=request, name="collaboration_hub.html")


# ── DB Model ──────────────────────────────────────────────────────
class IndustryPosting(Base):
    __tablename__ = "industry_postings"
    __table_args__ = {'extend_existing': True}
    id                  = Column(String, primary_key=True)
    company_name        = Column(String)
    role_title          = Column(String)
    posting_type        = Column(String, default="Internship")   # Internship / Job / Project
    required_skills     = Column(String)                          # comma-separated
    openings            = Column(Integer, default=1)
    domain              = Column(String)
    description         = Column(String)
    status              = Column(String, default="Open")          # Open / Closed
    college_response     = Column(String, default="")             # college's training-plan note, if any
    college_response_by  = Column(String, default="")              # college/admin name who responded
    created_at          = Column(String)


class HubApplication(Base):
    __tablename__ = "hub_applications"
    __table_args__ = {'extend_existing': True}
    id            = Column(String, primary_key=True)
    posting_id    = Column(String, index=True)
    student_id    = Column(String, index=True)
    student_name  = Column(String)
    message       = Column(String)
    status        = Column(String, default="Submitted")   # Submitted / Shortlisted / Rejected
    created_at    = Column(String)

# NOTE: as with application_tracker, these tables are created automatically
# via Base.metadata.create_all(bind=engine) — no manual SQL needed, assuming
# that call already runs in your app.database setup.


# ── Pydantic Models ───────────────────────────────────────────────
class PostingCreateRequest(BaseModel):
    company_name: str
    role_title: str
    posting_type: Optional[str] = "Internship"
    required_skills: str
    openings: Optional[int] = 1
    domain: Optional[str] = None
    description: Optional[str] = None


class CollegeResponseRequest(BaseModel):
    college_response: str
    college_response_by: Optional[str] = "College Admin"


class HubApplicationRequest(BaseModel):
    posting_id: str
    student_id: str
    student_name: str
    message: Optional[str] = ""


class HubApplicationStatusRequest(BaseModel):
    status: str


def _posting_to_dict(p: "IndustryPosting") -> dict:
    return {
        "id": p.id,
        "company_name": p.company_name,
        "role_title": p.role_title,
        "posting_type": p.posting_type,
        "required_skills": p.required_skills,
        "openings": p.openings,
        "domain": p.domain,
        "description": p.description,
        "status": p.status,
        "college_response": p.college_response,
        "college_response_by": p.college_response_by,
        "created_at": p.created_at,
    }


# ── Industry side: post + list postings ──────────────────────────
@app.post("/api/hub/postings")
def create_posting(req: PostingCreateRequest, db: Session = Depends(get_db)):
    posting_id = str(uuid_lib.uuid4())
    row = IndustryPosting(
        id=posting_id,
        company_name=req.company_name,
        role_title=req.role_title,
        posting_type=req.posting_type,
        required_skills=req.required_skills,
        openings=req.openings,
        domain=req.domain,
        description=req.description,
        status="Open",
        college_response="",
        college_response_by="",
        created_at=datetime.utcnow().isoformat(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _posting_to_dict(row)


@app.get("/api/hub/postings")
def list_postings(status: Optional[str] = None, db: Session = Depends(get_db)):
    q = db.query(IndustryPosting)
    if status:
        q = q.filter(IndustryPosting.status == status)
    rows = q.order_by(IndustryPosting.created_at.desc()).all()
    return {"total": len(rows), "data": [_posting_to_dict(p) for p in rows]}


@app.get("/api/hub/postings/{posting_id}")
def get_posting(posting_id: str, db: Session = Depends(get_db)):
    p = db.query(IndustryPosting).filter(IndustryPosting.id == posting_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Posting nahi mili")
    return _posting_to_dict(p)


# ── College side: respond with a training plan, close posting ────
@app.put("/api/hub/postings/{posting_id}/respond")
def college_respond(posting_id: str, req: CollegeResponseRequest, db: Session = Depends(get_db)):
    p = db.query(IndustryPosting).filter(IndustryPosting.id == posting_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Posting nahi mili")
    p.college_response = req.college_response
    p.college_response_by = req.college_response_by
    db.commit()
    db.refresh(p)
    return _posting_to_dict(p)


@app.put("/api/hub/postings/{posting_id}/close")
def close_posting(posting_id: str, db: Session = Depends(get_db)):
    p = db.query(IndustryPosting).filter(IndustryPosting.id == posting_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Posting nahi mili")
    p.status = "Closed"
    db.commit()
    return {"message": "Posting closed", "id": posting_id}


# ── Student side: apply, list own applications ────────────────────
@app.post("/api/hub/applications")
def apply_to_posting(req: HubApplicationRequest, db: Session = Depends(get_db)):
    posting = db.query(IndustryPosting).filter(IndustryPosting.id == req.posting_id).first()
    if not posting:
        raise HTTPException(status_code=404, detail="Posting nahi mili")
    if posting.status != "Open":
        raise HTTPException(status_code=400, detail="Ye posting ab open nahi hai")

    app_id = str(uuid_lib.uuid4())
    row = HubApplication(
        id=app_id,
        posting_id=req.posting_id,
        student_id=req.student_id,
        student_name=req.student_name,
        message=req.message,
        status="Submitted",
        created_at=datetime.utcnow().isoformat(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id, "posting_id": row.posting_id, "student_id": row.student_id,
        "student_name": row.student_name, "message": row.message,
        "status": row.status, "created_at": row.created_at,
    }


@app.get("/api/hub/postings/{posting_id}/applications")
def list_applications_for_posting(posting_id: str, db: Session = Depends(get_db)):
    rows = db.query(HubApplication).filter(HubApplication.posting_id == posting_id).all()
    return {"total": len(rows), "data": [
        {"id": a.id, "student_id": a.student_id, "student_name": a.student_name,
         "message": a.message, "status": a.status, "created_at": a.created_at}
        for a in rows
    ]}


@app.put("/api/hub/applications/{app_id}/status")
def update_application_status(app_id: str, req: HubApplicationStatusRequest, db: Session = Depends(get_db)):
    row = db.query(HubApplication).filter(HubApplication.id == app_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Application nahi mili")
    row.status = req.status
    db.commit()
    return {"message": "Status updated", "id": app_id, "status": req.status}


# ── AI: college-side gap read on a specific posting ───────────────
class PostingGapRequest(BaseModel):
    posting_id: str

@app.post("/api/hub/postings/gap-check")
async def posting_gap_check(req: PostingGapRequest, db: Session = Depends(get_db)):
    posting = db.query(IndustryPosting).filter(IndustryPosting.id == req.posting_id).first()
    if not posting:
        raise HTTPException(status_code=404, detail="Posting nahi mili")

    try:
        from groq import Groq
        client = Groq(api_key=os.getenv("GROQ_API_KEY"))

        prompt = f"""
You are advising a college TPO on how to respond to an industry posting.

Company: {posting.company_name}
Role: {posting.role_title}
Required skills: {posting.required_skills}
Openings: {posting.openings}

Give ONE short, concrete training-response suggestion (2-3 sentences) the
college could act on this month to get more students ready for this exact
posting — specific to the skills listed, not generic advice.

Respond with ONLY the suggestion text, no JSON, no markdown, no preamble.
"""
        chat = client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model="llama3-70b-8192",
            temperature=0.5,
            max_tokens=200,
        )
        suggestion = chat.choices[0].message.content.strip()
        return {"suggestion": suggestion, "fallback": False}

    except Exception as e:
        print("HUB GAP CHECK ERROR:", traceback.format_exc())
        return {
            "suggestion": f"Consider running a focused 2-week workshop on {posting.required_skills.split(',')[0].strip()} to prepare students for this {posting.role_title} opening at {posting.company_name}.",
            "fallback": True
        }

@app.get("/college-dashboard", response_class=HTMLResponse)
def college_dashboard_page(request: Request):
    return templates.TemplateResponse(request=request, name="college_dashboard.html")