# Architecture

## The parts

```mermaid
flowchart LR
  You[Your browser] --> App[app.py: login and web server]
  App --> Pages[website/: pages]
  Pages --> DB[(SQLite database)]
  Launcher[launcher.py] --> App
  Launcher --> Worker[worker.py]
  Worker --> DB
  Worker --> Agents[agents/]
  Agents --> Search[SerpApi and career pages]
  Agents --> Model[Ollama on this computer]
```

- **`launcher.py`** starts the web server and worker, and restarts either one if it stops.
- **`app.py`** serves Streamlit behind its own login. Pages, files and the live connection all need a valid session.
- **`worker.py`** runs one task at a time from a list in the database, so closing the page does not stop work. It also starts the daily search and backup.
- **`website/`** shows the data and records decisions. Slow work goes to the worker.
- **`services/`** holds the shared code: database, login, scoring, approvals, resume reading and fact checking.
- **`mcp_server/`** offers the resume tools to an MCP client such as Hermes. The website does not use it.

## The agents

| Agent | Code | Local model |
|---|---|---|
| Job finder | `agents/finder.py`, `agents/boards.py`, `job_search.py` | No |
| Match scorer | `services/matching.py` | No |
| Job reader | `analyse_job` in `orchestration/resume_workflow.py` | Yes |
| Resume tailor | `orchestration/resume_workflow.py`, `agents/tailor.py` | Yes |
| Fact checker | `services/resume_validator.py` | No |
| Application preparer | `agents/preparer.py` | No |
| Form filler | `agents/filler.py` | No |
| Tracker | `services/applications.py`, `services/backup.py` | No |

## From job to application

1. The finder saves jobs. Copies of one job from several sites become one job with several links.
2. The scorer compares it with the resume: skills 45%, role 25%, experience 20%, location 10%. Unstated skills or experience count as average. A job that asks for over 2 years more than you have loses 30% of its score.
3. The best matches are queued each day (two by default), or you choose a job.
4. The model extracts the job's skills and rewords summary, experience and project lines. Employers, dates, education and contact details are never sent for rewriting.
5. Each line is checked. A failed line is retried once, then your original is kept.
6. Answers are drafted from the Profile. Greenhouse jobs use the form's own questions.
7. You review, edit and approve. Then you apply and record it.

Statuses: Ready for review, Approved, Applied, Interview, Offer, Rejected, Withdrawn.

## Approval

An approval stores a SHA-256 fingerprint of the job, the resume file and the answers. It counts only while all three are unchanged, even if the file is changed outside the website. Form filling and "I have applied" both need a valid approval. Jobs applied to elsewhere can be recorded separately.

## Data

Everything is in `data/autoapply.db`. The tables are `jobs`, `job_links`, `sources`, `resumes`, `applications`, `application_events`, `tasks`, `settings` and `login_sessions`. The Profile is one entry in `settings`. SQLAlchemy is used, so moving to PostgreSQL later is possible.

After a restart, an interrupted search or resume task runs again once. Finished search queries are not repeated. Form filling never restarts by itself.

## Safety

- The server listens only on `127.0.0.1` and refuses unknown host names.
- The password is stored as a salted scrypt hash. Sessions last 14 days, use an HttpOnly cookie, and only their hashes are stored. Repeated wrong passwords are slowed down.
- The SerpApi key is kept out of error messages and logs.
- Job text is shown as plain text, and the model is told to ignore instructions in it. Python checks its output.
- Only `http` and `https` job links are saved.
- The form filler opens only Lever's and Ashby's own addresses. It presses no buttons, leaves choices and consent boxes to you, and stops at a login or CAPTCHA.

The fact check compares words, so it can miss a small change in meaning. That is why every changed line is shown for review.
