"""A test case with its own empty data folder, so tests never touch real jobs or resumes."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services import db, paths


class TempHome(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "Codes"
        for name, place in (("RESUME_DIR", "data/default_resume"), ("JOBS_DIR", "data/jobs"),
                            ("OUTPUT_DIR", "generated_resumes")):
            (self.root / place).mkdir(parents=True)
            patcher = patch.object(paths, name, self.root / place)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(db.close)
