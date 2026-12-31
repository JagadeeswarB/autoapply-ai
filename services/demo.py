"""Made-up data for a demo or a video: python start.py --demo

It lives in data/demo with its own database, so a real resume and real jobs never appear in it. The search and the mailbox are off.
"""
import io
from datetime import date

from docx import Document

RESUME = [
    ("Summary", [("", ["Data scientist with 4 years of experience building machine learning models and reports for retail and finance teams."])]),
    ("Skills", [("", ["Languages: Python, SQL, R", "Machine Learning: Scikit-learn, XGBoost, Pandas, NumPy", "Tools: Git, Power BI, AWS"])]),
    ("Experience", [
        ("Data Scientist, Northwind Retail, 2023 to present", [
            "Built a demand forecasting model in Python and XGBoost that covers 120 stores.",
            "Wrote SQL pipelines that prepare sales data for weekly reports.",
            "Presented churn analysis to the marketing team and tracked results in Power BI."]),
        ("Data Analyst, Contoso Finance, 2022 to 2023", [
            "Automated monthly risk reports with Python and Pandas.",
            "Checked data quality across 8 source tables with SQL tests."])]),
    ("Projects", [("Support ticket classifier", ["Trained a text classification model with Scikit-learn on 20,000 public tickets."])]),
    ("Education", [("", ["BSc Statistics, Example University, 2022"])]),
]
PROFILE = {"full_name": "Asha Example", "email": "asha@example.com", "phone": "+91 90000 00000", "current_title": "Data Scientist",
           "current_company": "Northwind Retail", "current_city": "Pune", "country": "India", "years_experience": "4",
           "notice_period": "30 days", "relocate": "Yes"}
JOBS = [
    ("Data Scientist, Forecasting", "Fabrikam Foods", "Pune, Maharashtra, India", "₹20 lakh to ₹28 lakh a year",
     "Fabrikam Foods runs 300 grocery stores and needs better demand plans.\n\nWhat you will do\n- Build time series forecasting models in Python and XGBoost\n"
     "- Write SQL pipelines with the data team\n- Present results to store planners in Power BI\n\nWhat we look for\n- 3 to 5 years of experience\n"
     "- Python, SQL, Pandas and Scikit-learn\n- Statistics and A/B testing\n\nNice to have\n- Docker, MLflow and AWS"),
    ("Machine Learning Engineer", "Tailspin Travel", "Bengaluru, Karnataka, India", "₹18 lakh to ₹26 lakh a year",
     "Tailspin Travel helps people find quiet train routes.\n\nWhat you will do\n- Build machine learning models in Python and put them into production\n"
     "- Work with Docker, Kubernetes and AWS\n- Watch model quality after a launch\n\nWhat we look for\n- 3 years of experience\n- Scikit-learn, SQL and Git\n\n"
     "Nice to have\n- PyTorch and Airflow"),
    ("Data Scientist", "Wingtip Health", "Remote, India", "",
     "Wingtip Health makes scheduling software for clinics.\n\nWhat you will do\n- Study patient scheduling data with SQL, Python and Pandas\n"
     "- Plan A/B testing with the product team\n\nWhat we look for\n- 2 to 5 years of experience\n- Statistics and Scikit-learn\n- Clear writing\n\nNice to have\n- Docker and Azure"),
    ("Data Analyst, Growth", "Alpine Ski House", "Remote, India", "₹12 lakh to ₹16 lakh a year",
     "Alpine Ski House sells holidays in the snow.\n\nWhat you will do\n- Build Power BI reports for the marketing team\n- Answer questions with SQL and Python\n\n"
     "What we look for\n- 2 years of experience\n- SQL, Power BI and Excel\n- Experience with churn analysis"),
    ("Applied Scientist", "Relecloud", "Hyderabad, Telangana, India", "",
     "Relecloud sorts support messages for large companies.\n\nWhat you will do\n- Train NLP and text classification models\n- Test them with real users\n\n"
     "What we look for\n- 4 years of experience\n- Python, PyTorch and Transformers\n- Scikit-learn and SQL"),
    ("Data Science Engineer", "Adatum Retail", "Chennai, Tamil Nadu, India", "₹15 lakh to ₹22 lakh a year",
     "Adatum Retail builds tools for small shops.\n\nWhat you will do\n- Build data pipelines with Python, SQL and Airflow\n- Turn notebooks into services with FastAPI and Docker\n\n"
     "What we look for\n- 3 years of experience\n- Pandas, Git and AWS"),
    ("Senior Data Scientist", "Woodgrove Bank", "Mumbai, Maharashtra, India", "₹35 lakh to ₹45 lakh a year",
     "Woodgrove Bank wants fairer credit decisions.\n\nWhat you will do\n- Lead credit risk models in Python, XGBoost and Spark\n- Guide three data scientists\n\n"
     "What we look for\n- 8 years of experience\n- Databricks, MLflow and SQL"),
    ("Data Scientist, Work From Home", "Quick Career Hub", "India", "",
     "Data scientist with Python wanted. No interview, direct joining. A refundable registration fee of Rs 1,500 is payable before joining. "
     "Contact our HR on WhatsApp to confirm your seat today. Freshers and experienced people can both apply for this work from home role."),
]


def resume():
    document = Document()
    document.add_heading(PROFILE["full_name"], 1)
    document.add_paragraph(f"Data Scientist | Pune, India | {PROFILE['email']} | {PROFILE['phone']}")
    for heading, groups in RESUME:
        document.add_heading(heading, 2)
        for title, lines in groups:
            if title:
                document.add_paragraph().add_run(title).bold = True
            for line in lines:
                document.add_paragraph(line, style="List Bullet" if title else None)
    data = io.BytesIO()
    document.save(data)
    return data.getvalue()


def fill():
    """Fill an empty database with the made-up person and jobs. Does nothing when a resume is already there."""
    from services import db, job_store, paths, profile
    if paths.get_master_file() or db.get_setting("setup_done"):
        return False
    profile.save_master(resume(), "demo.docx")
    profile.save(PROFILE)
    today = date.today().isoformat()
    for name, value in {"ai_provider": "ollama", "setup_checked": True, "setup_done": True, "agents_off": ["search", "mail"], "auto_rounds": False,
                        "search_queries": ["Data Scientist"], "search_location": "Pune, Maharashtra, India",
                        "last_daily_search": today, "last_backup": today}.items():
        db.set_setting(name, value)
    for number, (title, company, place, pay, text) in enumerate(JOBS):
        job_store.save(title, company, text, place, [(f"{company} careers", f"https://careers.example.com/{number}")], external_id=str(number), salary=pay)
    return True


if __name__ == "__main__":
    print("The demo data is ready." if fill() else "The demo data is already there.")
