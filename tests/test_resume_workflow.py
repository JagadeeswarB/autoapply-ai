"""Run from the Codes folder: python -m unittest"""
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docx import Document

from orchestration import resume_workflow as workflow
from services import db, job_store, paths
from services.resume_parser import bullet_groups, read_lines
from services.resume_validator import check_rewrite, has_term

JD = ("We need a Data Scientist with Python, SQL, Docker and machine learning to build forecasting models "
      "and present results to stakeholders. PyTorch is a plus.")


def sample_resume(path):
    document = Document()
    document.add_heading("Sample Person", 1)
    document.add_paragraph("sample@example.com | 90000 00000")
    document.add_heading("Professional Summary", 2)
    document.add_paragraph("Data scientist with 4 years of experience building machine learning models in Python.")
    document.add_heading("Technical Skills", 2)
    document.add_paragraph("Tools: Excel, Tableau, SQL, Python")
    document.add_heading("Work Experience", 2)
    document.add_paragraph("Data Scientist, Example Corp, Jan 2022 - Present")
    document.add_paragraph("Prepared monthly reports in Excel for the finance team.", style="List Bullet")
    document.add_paragraph("Built churn models in Python that reached 87% accuracy.", style="List Bullet")
    document.add_heading("Education", 2)
    document.add_paragraph("B.E. Computer Science, Example College, 2021")
    document.save(path)


def fake_model(system, user, schema, max_tokens=0, temperature=0):
    if system == workflow.JD_SYSTEM:
        return {"required_skills": ["Python", "SQL", "Docker", "Scala"], "preferred_skills": ["PyTorch"],
                "responsibilities": ["build forecasting models"], "education": [], "min_years": None}
    if "Data scientist with 4" in user:
        texts = ["Data scientist with 6 years of experience in Python and Docker."]
    else:
        texts = ["Prepared monthly finance team reports in Excel.",
                 "Developed Python churn models that reached 87% accuracy."]
    return {"lines": texts}


class ValidatorTests(unittest.TestCase):
    original = "Developed machine learning models using Python and worked on evaluation."

    def check(self, text, master=None):
        return check_rewrite(self.original, text, master or self.original, JD, ["SQL", "Docker", "Python"])

    def test_accepts_a_rephrase(self):
        self.assertEqual(self.check("Developed and evaluated machine learning models using Python."), [])

    def test_rejects_unsupported_claims(self):
        for text in ("Developed machine learning models using Python and SQL.",
                     "Developed machine learning models using Python with 95% accuracy.",
                     "Led development of machine learning models using Python.",
                     "Developed machine learning models using Python for Google.",
                     "Developed forecasting models using Python."):
            self.assertTrue(self.check(text), text)

    def test_rejects_a_skill_moved_from_another_role(self):
        self.assertTrue(self.check("Developed models using Python and SQL.", self.original + " SQL reporting."))

    def test_rejects_taking_credit_and_dropping_details(self):
        original = "Wrote SQL queries to extract customer purchase data used in a churn model."
        rewrite = "Built a churn model using SQL queries to extract customer purchase data."
        self.assertTrue(check_rewrite(original, rewrite, original, JD, ["SQL"]))
        original = "Developed models using Python and worked on data preprocessing and evaluation."
        self.assertTrue(check_rewrite(original, "Built models using Python.", original, JD, ["Python"]))

    def test_rejects_one_thing_becoming_several(self):
        original = "Implemented an automation tool for CG and VFX teams using image segmentation."
        rewrite = "Implemented automation tools for CG and VFX teams using image segmentation."
        self.assertTrue(check_rewrite(original, rewrite, original, JD, []))

    def test_keeps_leadership(self):
        original = "Spearheaded AI projects while leading a team of 10 NLP professionals."
        self.assertTrue(check_rewrite(original, "Spearheaded AI projects with a team of 10 NLP professionals.",
                                      original, JD, []))

    def test_terms_match_whole_words(self):
        self.assertFalse(has_term("JavaScript developer", "Java"))
        self.assertFalse(has_term("Wrote C++ code", "C"))
        self.assertTrue(has_term("Used sklearn", "scikit-learn"))


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        for name in ("RESUME_DIR", "JOBS_DIR", "OUTPUT_DIR"):
            (root / name).mkdir()
            patcher = patch.object(paths, name, root / name)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(db.close)
        self.master = root / "RESUME_DIR" / "master_resume.docx"
        sample_resume(self.master)

    def test_end_to_end(self):
        before = hashlib.sha256(self.master.read_bytes()).hexdigest()
        job_id, _ = job_store.save("Data Scientist", "A/B Co", JD)
        with patch.object(workflow, "ask_json", fake_model):
            report = workflow.tailor_resume(job_id)

        self.assertEqual(hashlib.sha256(self.master.read_bytes()).hexdigest(), before)
        self.assertEqual(report["problems"], [])
        self.assertNotIn("Scala", report["analysis"]["required_skills"])  # not in the job description
        self.assertEqual(report["match"]["required_skills"]["missing"], ["Docker"])

        text = [line.text for line in read_lines(Document(paths.OUTPUT_DIR / report["file"]))]
        self.assertIn("Data scientist with 4 years of experience building machine learning models in Python.", text)
        self.assertIn("Tools: SQL, Python, Excel, Tableau", text)
        self.assertLess(text.index("Developed Python churn models that reached 87% accuracy."),
                        text.index("Prepared monthly finance team reports in Excel."))

    def test_job_id_cannot_leave_the_folder(self):
        with self.assertRaises(ValueError):
            workflow.load_job("../../.env")

    def test_sections_and_bullets(self):
        groups = bullet_groups(read_lines(Document(self.master)), "experience")
        self.assertEqual([len(group) for group in groups], [2])


if __name__ == "__main__":
    unittest.main()
