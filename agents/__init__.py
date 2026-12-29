"""One small agent for each job. The worker runs them one at a time, so an ordinary laptop is enough."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Agent:
    name: str
    text: str
    icon: str
    uses_model: bool = False
    kinds: tuple = ()    # the worker's task kinds it runs in
    switch: str = ""     # the task kind that pauses it, when it can be paused by itself
    tools: tuple = ()    # its MCP tools


AGENTS = [
    Agent("Job finder", "Searches Google Jobs and Naukri posts once a day and reads your company career pages.",
          "travel_explore", False, ("search", "source"), "search", ("find_jobs", "list_jobs", "get_job", "add_job")),
    Agent("Spam checker", "Flags posts that ask for money, bank details or a WhatsApp chat, and says why.",
          "shield", False, ("search", "source"), "", ("check_spam",)),
    Agent("Match scorer", "Scores each job against your resume with fixed rules, and shows the reasons.",
          "target", False, ("search", "source"), "", ("explain_match",)),
    Agent("Resume tailor", "Reads the job, then rewords and reorders a copy of your resume for its job ID.",
          "edit_document", True, ("prepare",), "prepare", ("prepare_application",)),
    Agent("Fact checker", "Rejects any reworded line that adds a skill, number or claim you did not write.",
          "fact_check", False, ("prepare",), "", ("get_application",)),
    Agent("Application preparer", "Drafts the answers from your Profile and saved answers, and never guesses.",
          "assignment", False, ("prepare",), "", ("get_application", "list_new_questions", "answer_question")),
    Agent("Cover letter writer", "Writes a letter for each job from lines of your resume, and checks every sentence.",
          "mail", True, ("prepare", "letter"), "letter", ("write_cover_letter",)),
    Agent("Form filler", "Fills in approved Lever, Ashby and Greenhouse forms. It presses Submit only in Auto apply.",
          "keyboard", False, ("fill",), "fill", ()),
    Agent("Learning coach", "Finds the skills your best matches ask for and plans how to learn them.",
          "school", True, ("learn",), "learn", ("suggest_learning", "make_study_plan")),
    Agent("Interview coach", "Shows likely rounds with their sources, prepares questions with examples from your own resume, and holds a practice interview.",
          "forum", True, ("interview", "rounds", "voice"), "interview",
          ("prepare_interview", "get_interview_questions", "get_interview_rounds")),
    Agent("Career adviser", "Answers questions about offers, salary and interviews from notes with sources. The sums are done by code.",
          "support_agent", True, (), "", ("ask_career_adviser",)),
    Agent("Reply reader", "Finds employers' answers and job alerts in your mailbox, read-only, and suggests the new status.",
          "mark_email_read", False, ("mail",), "mail", ("list_replies",)),
    Agent("Tracker", "Records approvals, dates and follow-ups, drafts messages for you to send, and makes a daily backup.",
          "checklist", False, ("backup",), "backup", ("list_applications", "update_status", "draft_message")),
]
