"""One small agent for each job. The worker runs them one at a time, because the computer has 8 GB of RAM."""

# name, what it does, whether it uses the local AI model, the task kinds it runs in
AGENTS = [
    ("Job finder", "Searches Google Jobs once a day and reads your company career pages.", False, ("search", "source")),
    ("Match scorer", "Scores each job against your resume with fixed rules, and shows the reasons.", False,
     ("search", "source")),
    ("Job reader", "Reads a job description and lists the skills and duties it asks for.", True, ("prepare",)),
    ("Resume tailor", "Rewords and reorders your master resume for one job. The master is never changed.", True,
     ("prepare",)),
    ("Fact checker", "Rejects any reworded line that adds a skill, number or claim you did not write.", False,
     ("prepare",)),
    ("Application preparer", "Drafts the answers from your Profile and leaves unknown ones blank.", False, ("prepare",)),
    ("Form filler", "Fills in an approved Lever or Ashby form in a visible window. You press Submit.", False, ("fill",)),
    ("Tracker", "Records approvals, dates and follow-ups, and makes a daily backup.", False, ("backup",)),
]
