"""What to learn next: skills that suitable jobs ask for and the resume does not show.

Nothing here is ever added to a resume. The user adds a skill to the master resume after really learning it.
"""
from collections import Counter
from urllib.parse import quote_plus

from sqlalchemy import select

from services import db, job_store, profile
from services.llm import ask_json
from services.matching import missing_skills

# Free official places to start. Other skills get a search link.
START = {
    "Python": "https://docs.python.org/3/tutorial/", "SQL": "https://www.postgresql.org/docs/current/tutorial.html",
    "Machine Learning": "https://developers.google.com/machine-learning/crash-course",
    "Deep Learning": "https://course.fast.ai/", "Natural Language Processing": "https://huggingface.co/learn/llm-course/chapter1/1",
    "Large Language Models": "https://huggingface.co/learn/llm-course/chapter1/1",
    "Transformers": "https://huggingface.co/docs/transformers/index", "Hugging Face": "https://huggingface.co/learn",
    "LangChain": "https://docs.langchain.com/oss/python/langchain/overview",
    "LangGraph": "https://docs.langchain.com/oss/python/langgraph/overview",
    "LlamaIndex": "https://developers.llamaindex.ai/python/framework/",
    "TensorFlow": "https://www.tensorflow.org/tutorials", "PyTorch": "https://docs.pytorch.org/tutorials/",
    "Keras": "https://keras.io/getting_started/", "Scikit-learn": "https://scikit-learn.org/stable/getting_started.html",
    "XGBoost": "https://xgboost.readthedocs.io/en/stable/get_started.html",
    "LightGBM": "https://lightgbm.readthedocs.io/en/stable/Python-Intro.html",
    "Pandas": "https://pandas.pydata.org/docs/getting_started/index.html", "NumPy": "https://numpy.org/learn/",
    "SpaCy": "https://course.spacy.io/en/", "OpenCV": "https://docs.opencv.org/4.x/d9/df8/tutorial_root.html",
    "Tableau": "https://www.tableau.com/learn/training", "Power BI": "https://learn.microsoft.com/en-us/training/powerplatform/power-bi",
    "AWS": "https://skillbuilder.aws/", "Azure": "https://learn.microsoft.com/en-us/training/azure/",
    "GCP": "https://www.skills.google/", "SageMaker": "https://docs.aws.amazon.com/sagemaker/latest/dg/whatis.html",
    "Vertex AI": "https://docs.cloud.google.com/gemini/platform/machine-learning",
    "Databricks": "https://docs.databricks.com/aws/en/getting-started/", "Snowflake": "https://docs.snowflake.com/en/user-guide-getting-started",
    "BigQuery": "https://cloud.google.com/bigquery/docs/quickstarts", "Spark": "https://spark.apache.org/docs/latest/quick-start.html",
    "PySpark": "https://spark.apache.org/docs/latest/api/python/getting_started/index.html",
    "Kafka": "https://kafka.apache.org/quickstart", "Airflow": "https://airflow.apache.org/docs/apache-airflow/stable/tutorial/index.html",
    "dbt": "https://docs.getdbt.com/guides", "Docker": "https://docs.docker.com/learn/",
    "Kubernetes": "https://kubernetes.io/docs/tutorials/kubernetes-basics/", "Git": "https://git-scm.com/book/en/v2",
    "GitHub": "https://docs.github.com/en/get-started", "CI/CD": "https://docs.github.com/en/actions/get-started/quickstart",
    "MLflow": "https://mlflow.org/docs/latest/", "Kubeflow": "https://www.kubeflow.org/docs/started/introduction/",
    "Flask": "https://flask.palletsprojects.com/en/stable/tutorial/", "FastAPI": "https://fastapi.tiangolo.com/tutorial/",
    "Django": "https://docs.djangoproject.com/en/stable/intro/tutorial01/", "PostgreSQL": "https://www.postgresql.org/docs/current/tutorial.html",
    "MongoDB": "https://learn.mongodb.com/", "Redis": "https://redis.io/docs/latest/develop/get-started/",
    "Java": "https://dev.java/learn/", "JavaScript": "https://developer.mozilla.org/en-US/docs/Learn_web_development",
    "TypeScript": "https://www.typescriptlang.org/docs/handbook/intro.html", "React": "https://react.dev/learn",
    "Angular": "https://angular.dev/tutorials", "Node.js": "https://nodejs.org/en/learn/getting-started/introduction-to-nodejs",
    "HTML": "https://developer.mozilla.org/en-US/docs/Learn_web_development", "CSS": "https://developer.mozilla.org/en-US/docs/Learn_web_development",
    "Spring Boot": "https://spring.io/quickstart", "Golang": "https://go.dev/learn/", "Rust": "https://doc.rust-lang.org/book/",
    "Kotlin": "https://kotlinlang.org/docs/getting-started.html", "Terraform": "https://developer.hashicorp.com/terraform/tutorials",
    "Selenium": "https://www.selenium.dev/documentation/webdriver/getting_started/", "Playwright": "https://playwright.dev/docs/intro",
}
PLAN_SCHEMA = {"type": "object", "required": ["steps"], "properties": {
    "steps": {"type": "array", "minItems": 4, "maxItems": 6, "items": {"type": "object", "properties": {
        "title": {"type": "string"}, "practice": {"type": "string"}}, "required": ["title", "practice"]}}}}
_cache = {}


def missing_for(job):
    """Skills this job names that the resume does not."""
    resume = profile.resume_text()
    key = (job.id, len(job.description), hash(resume))
    if key not in _cache:
        _cache[key] = missing_skills(job.description, resume)
    return _cache[key]


def link(skill):
    """Return (label, address) of a place to start."""
    if skill in START:
        return "Free course or guide", START[skill]
    return "Find a course", f"https://www.google.com/search?q={quote_plus(skill + ' free course for beginners')}"


def suggestions(limit=12):
    """Return [(skill, number of jobs, example jobs)] for open jobs that otherwise suit the user, most asked first."""
    least = db.get_setting("auto_prepare_min_score") - 15
    with db.session() as s:
        jobs = list(s.scalars(select(db.Job).where(
            db.Job.closed.is_(False), db.Job.state != "hidden", db.Job.score >= least).order_by(db.Job.score.desc())))
        done = set(s.scalars(select(db.Learning.skill)))
    counts, examples = Counter(), {}
    for job in job_store.fitting(jobs):
        if job.suspicious == "scam":
            continue
        for skill in missing_for(job):
            counts[skill] += 1
            examples.setdefault(skill, []).append(job)
    rows = [(skill, count, examples[skill][:3]) for skill, count in counts.most_common() if skill not in done]
    return rows[:limit]


def start(skill):
    with db.session() as s:
        if s.get(db.Learning, skill) is None:
            s.add(db.Learning(skill=skill))


def set_state(skill, state):
    with db.session() as s:
        row = s.get(db.Learning, skill)
        if row and state == "stop":
            s.delete(row)
        elif row:
            row.state = state


def chosen():
    with db.session() as s:
        return list(s.scalars(select(db.Learning).order_by(db.Learning.state, db.Learning.skill)))


def make_plan(skill, progress=lambda text: None):
    """Ask the AI model for a short study plan. Links are not asked for, because models make them up."""
    progress(f"Learning coach: planning {skill}")
    roles = ", ".join(db.get_setting("search_queries")[:3])
    found = ask_json(
        "You are a practical career coach. Give a short study plan for one skill, in plain words. Each step has a title "
        "of at most 8 words and one hands-on practice task of at most 30 words. Go from basics to a small project that "
        "can be shown in an interview. Never include links, prices or promises.",
        f"Skill: {skill}. Target roles: {roles}. Give 4 to 6 steps.", PLAN_SCHEMA, 900, 0.4)
    steps = [{"title": step["title"].strip()[:120], "practice": step["practice"].strip()[:400]}
             for step in found["steps"] if step.get("title") and step.get("practice")][:6]
    if not steps:
        raise ValueError("The model gave no plan. Try again.")
    with db.session() as s:
        row = s.get(db.Learning, skill) or db.Learning(skill=skill)
        row.plan = steps
        s.add(row)
    return f"Study plan for {skill} is ready"
