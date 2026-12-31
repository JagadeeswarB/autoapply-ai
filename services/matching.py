"""Score a job against the resume and profile with fixed rules. No model is involved."""
import re
from functools import lru_cache

from services.resume_validator import has_term, stems

SKILLS = """Python;SQL;C++;Java;Scala;JavaScript;TypeScript;C#;MATLAB;SAS;SPSS;Machine Learning;Deep Learning;
Natural Language Processing;Computer Vision;Generative AI;Large Language Models;RAG;Prompt Engineering;Fine-tuning;
LangChain;LangGraph;LlamaIndex;Hugging Face;Transformers;BERT;OpenAI;Vector Database;Embeddings;Knowledge Graph;
TensorFlow;PyTorch;Keras;Scikit-learn;XGBoost;LightGBM;Pandas;NumPy;Matplotlib;NLTK;SpaCy;OpenCV;YOLO;OCR;
Image Segmentation;Object Detection;Speech Recognition;Recommendation;Time Series;Forecasting;A/B Testing;Statistics;
Causal Inference;Reinforcement Learning;Clustering;Regression;Classification;Feature Engineering;
Exploratory Data Analysis;Data Visualization;Tableau;Power BI;Looker;Excel;AWS;Azure;GCP;SageMaker;Vertex AI;
Databricks;Snowflake;BigQuery;Redshift;Spark;PySpark;Hadoop;Hive;Kafka;Airflow;dbt;ETL;Data Engineering;Docker;
Kubernetes;CI/CD;Git;GitHub;MLOps;MLflow;Kubeflow;Model Deployment;Flask;FastAPI;Django;REST API;PostgreSQL;MySQL;
MongoDB;Redis;Elasticsearch;Linux;Ollama;CUDA;React;Angular;Vue.js;Next.js;Node.js;Express.js;HTML;CSS;Tailwind;
GraphQL;Spring Boot;Hibernate;Microservices;Golang;Rust;Kotlin;Swift;Flutter;React Native;Android;iOS;PHP;Laravel;Ruby;
.NET;Terraform;Ansible;Jenkins;Selenium;Playwright;Cypress;JUnit;Postman;JIRA;Agile;Scrum;Figma;Salesforce;SAP;
Tally;GST;Accounts Payable;Financial Modelling;SEO;Google Analytics;Google Ads;Content Writing;AutoCAD;SolidWorks;
CRM;HubSpot;Zoho;Lead Generation;Cold Calling;Business Development;B2B Sales;Inside Sales;Field Sales;Account Management;
Client Acquisition;Upselling;Sales Forecasting;Negotiation;Market Research;Redux;jQuery;Bootstrap;SASS;Webpack;
Responsive Design;Web Accessibility;Material UI;Jest""".replace("\n", "").split(";")

TITLE_POINTS = [
    (100, r"data scien|machine learning|\bml\b|\bnlp\b|computer vision|applied scien|gen ?ai|generative ai|\bllm"),
    (80, r"\bai\b.*(engineer|developer|scien)|artificial intelligence|deep learning"),
    (50, r"data (analyst|engineer)|analytics|\bai\b"),
]
UNKNOWN = 55
OTHER_WORK = re.compile(r"\b(sales|account (director|executive|manager)|recruit|marketing|director|vice president|\bvp\b|"
                        r"head of|counsel|intern|internship|product manager|gtm)\b", re.I)
YEARS = re.compile(r"(\d{1,2})\s*(?:\+|plus)?\s*(?:(?:-|–|—|to)\s*(\d{1,2})\s*\+?)?\s*(?:years|yrs|year)\b", re.I)
INDIA = re.compile(r"india|chennai|bengaluru|bangalore|hyderabad|pune|mumbai|gurgaon|gurugram|noida|delhi|"
                   r"tamil nadu|karnataka|telangana|maharashtra|kochi|coimbatore|kolkata|ahmedabad", re.I)


DATA_ROLES = ["Data Scientist"]
LEVELS = {"senior", "junior", "lead", "staff", "principal", "associate", "sr", "jr", "i", "ii", "iii", "the", "of", "and"}


# Different words for the same work, and the words that only say what kind of post it is.
SAME_WORK = [(r"front[ -]?end", "frontend"), (r"back[ -]?end", "backend"), (r"full[ -]?stack", "fullstack"),
             (r"\b(react(?![ -]?native)|angular|vue|ui)(\.?js)?\b(?=.*\b(developer|engineer)\b)", r"\1 frontend"),
             (r"business development", "bizdev sales"), (r"\b(account executive|tele ?call\w*|telesales)\b", r"\1 sales")]
KINDS = [stems("engineer developer programmer"), stems("executive representative associate officer")]


def plain_title(title):
    title = title.lower()
    for rule, same in SAME_WORK:
        title = re.sub(rule, same, title)
    return title


def title_points(title, roles):
    """How close a job title is to the roles the user looks for, from 20 to 100."""
    title, roles = plain_title(title), [plain_title(role) for role in roles]
    best = 20
    if any(re.search(rule, role, re.I) for role in roles for points, rule in TITLE_POINTS if points >= 80):
        # Data and AI roles have many names, so they get their own rules.
        best = next((points for points, rule in TITLE_POINTS if re.search(rule, title, re.I)), 20)
    have = stems(title)
    for role in roles:
        wanted = stems(" ".join(word for word in role.lower().split() if word not in LEVELS))
        if wanted:
            share = len(wanted & have) / len(wanted)
            field = wanted.difference(*KINDS) or wanted
            same_kind = any(kind & wanted and kind & have for kind in KINDS)
            best = max(best, 100 if share == 1 or field <= have and same_kind else 60 if share >= 0.5 and field & have else 20)
    if OTHER_WORK.search(title) and not any(OTHER_WORK.search(role) for role in roles):
        best = min(best, 30)
    return best


def in_country(location, place):
    """Whether a job is in the country at the end of a search location such as "Chennai, Tamil Nadu, India"."""
    parts = [part.strip().lower() for part in (place or "India").split(",") if part.strip()]
    if not parts or INDIA.search(parts[-1]):  # "Chennai" alone also means India
        return bool(INDIA.search(location or ""))
    short = {"united states": ["usa", "u.s."], "united kingdom": ["uk", "england"]}.get(parts[-1], [])
    return any(re.search(rf"(?<![a-z]){re.escape(name)}(?![a-z])", (location or "").lower()) for name in parts + short)


def is_relevant(title, location, roles=DATA_ROLES, place="India"):
    """Whether a company page's job is worth saving: a matching role in the user's country."""
    return in_country(location, place) and title_points(title, roles) >= 50


def required_years(text):
    """The experience a description asks for, as (low, high). Company ages and similar numbers are ignored."""
    for match in YEARS.finditer(text):
        # Only the same sentence counts.
        around = re.split(r"[.;]\s", text[max(0, match.start() - 60):match.start()])[-1] + \
            re.split(r"[.;]\s", text[match.start():match.end() + 60])[0]
        around = around.lower()
        low = int(match.group(1))
        if low <= 25 and "experience" in around and not re.search(r"founded|history|over the last|past", around):
            return low, int(match.group(2)) if match.group(2) else None
    return None


@lru_cache(maxsize=4000)
def skills_in(text):
    """The known skills a text names. Cached, because pages ask for the same jobs again and again."""
    return tuple(skill for skill in SKILLS if has_term(text, skill))


def missing_skills(description, resume_text):
    """Skills a job names that the resume does not."""
    have = skills_in(resume_text)
    return [skill for skill in skills_in(description) if skill not in have] if resume_text else []


def score_job(title, location, description, resume_text, years=4.0, home="Chennai", roles=DATA_ROLES, place="India"):
    """Return (score 0-100, reasons). A part the job does not state counts as average, so a vague job never wins."""
    parts, reasons = [], []

    title_score = title_points(title, roles)
    parts.append((25, title_score))
    reasons.append(f"Role: {'close match' if title_score >= 80 else 'partial match' if title_score >= 50 else 'different kind of role'}")

    asked = skills_in(description)
    if len(asked) >= 3 and resume_text:
        have = [skill for skill in asked if has_term(resume_text, skill)]
        missing = [skill for skill in asked if skill not in have]
        parts.append((45, 100 * len(have) / len(asked)))
        reasons.append(f"Skills: {len(have)} of {len(asked)} found in your resume")
        if missing:
            reasons.append("Not in your resume: " + ", ".join(missing[:8]))
    else:
        parts.append((45, UNKNOWN))
        reasons.append("Skills: too few named to compare")

    needed = required_years(f"{title}\n{description}")
    if needed:
        low, high = needed
        gap = low - years
        parts.append((20, 100 if gap <= 0 and (high is None or years <= high + 1) else
                      70 if gap <= 1 else 35 if gap <= 2 else 0))
        reasons.append(f"Experience: asks for {low}{f' to {high}' if high else '+'} years, you have {years:g}")
    else:
        parts.append((20, UNKNOWN))
        reasons.append("Experience: not stated")

    place_text = (location or "").lower()
    if place_text:
        points = 100 if home and home.lower() in place_text else 85 if re.search(r"remote|anywhere", place_text) else \
            55 if in_country(location, place) else 10
        parts.append((10, points))
        reasons.append(f"Location: {location}")
    total = sum(weight for weight, _ in parts)
    score = sum(weight * points for weight, points in parts) / total
    if needed and needed[0] - years > 2:
        score *= 0.7  # far too senior, however well the skills fit
    return round(score), reasons
