"""
Run this: python setup_jobs_db.py
Creates jobs table and imports jobs.csv
"""
import os, sys
import pandas as pd
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    print("❌ DATABASE_URL not found in .env!")
    sys.exit(1)

engine = create_engine(DATABASE_URL)

print("Creating jobs table...")
with engine.connect() as conn:
    conn.execute(text("""
        DROP TABLE IF EXISTS jobs CASCADE;
        CREATE TABLE jobs (
            job_id          VARCHAR(20) PRIMARY KEY,
            title           VARCHAR(200) NOT NULL,
            company         VARCHAR(200) NOT NULL,
            domain          VARCHAR(100),
            location        VARCHAR(100),
            mode            VARCHAR(50),
            job_type        VARCHAR(50),
            exp_level       VARCHAR(50),
            salary_min_lpa  FLOAT,
            salary_max_lpa  FLOAT,
            skills_required TEXT,
            posted_date     VARCHAR(20),
            deadline        VARCHAR(20),
            is_active       BOOLEAN DEFAULT TRUE,
            description     TEXT,
            rating          FLOAT,
            openings        INTEGER
        );
    """))
    conn.commit()
    print("✅ Jobs table created!")

# Load CSV
csv_path = "data/jobs.csv"
if not os.path.exists(csv_path):
    print(f"❌ {csv_path} not found!")
    sys.exit(1)

df = pd.read_csv(csv_path)
print(f"CSV columns: {list(df.columns)}")

# Rename columns to match DB
df = df.rename(columns={
    'salary_min_lpa': 'salary_min_lpa',
    'salary_max_lpa': 'salary_max_lpa',
    'skills_required': 'skills_required',
})

# Select only needed columns
cols = ['job_id','title','company','domain','location','mode','job_type',
        'exp_level','salary_min_lpa','salary_max_lpa','skills_required',
        'posted_date','deadline','is_active','description','rating','openings']

# Keep only existing columns
cols = [c for c in cols if c in df.columns]
df = df[cols]
df['is_active'] = True
df['posted_date'] = df['posted_date'].astype(str)
df['deadline']    = df['deadline'].astype(str)

df.to_sql('jobs', engine, if_exists='append', index=False)
print(f"✅ {len(df)} jobs imported successfully!")

# Verify
with engine.connect() as conn:
    result = conn.execute(text("SELECT COUNT(*) FROM jobs"))
    count = result.scalar()
    print(f"✅ DB mein total jobs: {count}")
    
    sample = conn.execute(text("SELECT job_id, title, company, salary_min_lpa FROM jobs LIMIT 3"))
    print("\nSample data:")
    for row in sample:
        print(f"  {row[0]} | {row[1]} | {row[2]} | ₹{row[3]} LPA")