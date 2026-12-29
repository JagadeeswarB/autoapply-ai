# Architecture

## The parts

```mermaid
flowchart LR
  You[Your browser] --> App[app.py: login and web server]
  App --> Pages[website/: pages]
  Pages --> DB[(SQLite database)]
  Mcp[MCP app] --> Tools[mcp_server/autoapply_mcp.py]
  Tools --> DB
  Launcher[launcher.py] --> App
  Launcher --> Worker[worker.py]
  Worker --> DB
  Worker --> Agents[agents/]
  Agents --> Search[SerpApi and career pages]
  Agents --> Model[Ollama, Claude or ChatGPT]
  Agents --> Forms[Lever, Ashby and Greenhouse forms]
  Agents --> Mail[Your mailbox, read-only]
  Extension[extension/: browser extension] --> App
```

- **`start.py`** installs what is missing and starts the launcher.
- **`launcher.py`** creates or upgrades the database, starts the web server and worker, and restarts either one if it stops.
- **`app.py`** serves Streamlit behind its own login. Pages, files and the live connection all need a valid session.
- **`worker.py`** runs one task at a time from a list in the database, so closing the page does not stop work. It also starts the daily search, the backup and Auto apply.
- **`website/`** shows the data and records decisions. Slow work goes to the worker.
- **`services/`** holds the shared code: database, login, keys, AI models, scoring, spam rules, approvals and resume reading.
- **`extension/`** is the browser extension. The form filler uses its `fields.js`, `fill.js` and `confirm.js` too, so both read forms and confirmations in the same way.
- **`knowledge/`** holds the adviser's notes and the typical interview rounds, each with its source.
- **`mcp_server/`** offers the agents to an MCP app. `resume_mcp.py` is an older, smaller set of resume tools.

## The agents

| Agent | Code | Uses the AI model |
|---|---|---|
| Job finder | `agents/finder.py`, `agents/boards.py`, `agents/naukri.py` | Only to read the title of a pasted page |
| Spam checker | `services/spam.py` | No |
| Match scorer | `services/matching.py` | No |
| Resume tailor | `orchestration/resume_workflow.py`, `agents/tailor.py` | Yes |
| Fact checker | `services/resume_validator.py` | No |
| Application preparer | `agents/preparer.py`, `services/questions.py` | No |
| Cover letter writer | `agents/letter.py` | Yes |
| Form filler | `agents/filler.py`, `agents/form_answers.py`, `services/autopilot.py` | No |
| Learning coach | `services/learning.py` | Yes, for study plans |
| Interview coach | `services/interview.py`, `services/rounds.py`, `services/mock.py`, `services/marks.py`, `services/voice.py` | Yes, but not for the rounds |
| Career adviser | `services/adviser.py`, `services/direct.py`, `services/gaps.py`, `services/pay.py` | Yes, but not for the sums |
| Reply reader | `services/mail.py`, `services/alerts.py` | No |
| Tracker | `services/applications.py`, `services/outreach.py`, `services/insights.py`, `services/backup.py` | No |

## From job to application

1. The finder saves jobs and gives each an ID. Copies of one job from several sites become one job with several links.
2. Spam rules look for signs such as fees, bank details and WhatsApp contacts. A flagged job is never prepared by itself until you say you trust it.
3. The scorer compares the job with the resume: skills 45%, role 25%, experience 20%, location 10%. Unstated skills or experience count as average.
4. The best matches are queued each day, up to your daily number, or you choose a job.
5. The model extracts the job's skills and rewords summary, experience and project lines. Employers, dates, education and contact details are never sent for rewriting.
6. Each line is checked. A failed line is retried once, then your original is kept.
7. Answers are drafted from the Profile and saved answers. Greenhouse jobs use the form's own questions. Unknown ones stay blank and appear under Questions.
8. The letter writer retells up to three resume lines. A sentence that adds anything to its line is rejected, and your own line is used instead.
9. You approve, or Auto apply does if you turned it on. Then it is sent and recorded.

Statuses: Ready for review, Approved, Applied, Interview, Offer, Rejected, Withdrawn.

## Approval and sending

An approval stores a SHA-256 fingerprint of the job, the resume file, its design, the letter and the answers. It counts only while all of them are unchanged. A PDF is made from the approved Word file, and its text is read back to check that no word is missing.

Auto apply sends an application only if all of these are true:

- Auto apply is on, and the application was prepared after you turned it on.
- 30 minutes have passed since its last change, and the daily number is not used up.
- The match is at least the score you set, and the job is open with no spam warning.
- The form is on Lever or Ashby, and you have not set that company to manual.
- Every required answer is filled in, and the resume passed its checks.
- The form shows no consent box to tick, login, CAPTCHA or unknown required question.

Before pressing Submit, it writes to the database that it is sending. If the site's confirmation is not recognised, or the program stops at that moment, the application is marked as unclear and you are asked to check. It is never submitted a second time.

## Tracking and advice

`extension/confirm.js` decides whether a page confirms an application. The form must be gone, and the page must say so in clear words or have a thank-you address. After the extension fills in a form, it watches that one tab for up to two hours, and only while it stays on the same site. The result counts only for an application with a valid approval whose form was filled in. An email counts only if it came after the approval and names one job title at that company.

Interview rounds come from titles and snippets of Google results that name the company and mention an interview. Fixed rules find round names in them. No model is used, so no round is invented. Each company is looked up once by itself, and only when the monthly limit still covers the daily job search. Messages and LinkedIn text are put together from the Profile and resume lines without a model.

The adviser answers some questions without asking the model for facts (`services/direct.py`): skills, study plans, fit, strengths, the resume, the interview ahead and messages. `services/gaps.py` finds the skills, topics and years a post asks for, and puts what is required before what is nice to have. For a study plan the model only writes the tasks.

For other questions, the adviser finds notes by shared words, where rare words count more. It needs no embedding model, so it runs on a small computer. Only the best notes, the user's own facts and the finished sums go to the model. Python then removes sentences with a figure that was not given, and words to say that claim something the resume does not show. Questions that ask for a personal story never reach the model.

## The look

One dark look called Night radar. The colours are in `.streamlit/config.toml` and `website/common.py`. `website/radar.py` draws the map on Home: distance is the match score, and the angle only keeps the names apart. On a phone a list replaces it.

## The mock interview

`services/voice.py` starts `services/hear.py` in a process of its own for each recording, so the speech model and the language model do not stay in memory together for long. The sound goes in through a pipe and is not written to the disk. `services/mock.py` counts length, pace and filler words with code. The model's comments are checked: praise must name something that was said, figures must come from the answer, and comments about voice, accent or personality are dropped. `services/marks.py` gives the marks. The model never picks a number: it says whether the answer is on the question and which numbered sentence shows each part of a fixed guide, and code adds up the points. The question is spoken by the browser, only with a voice that is on the device.

## Data

Everything is in `data/autoapply.db`. Main tables: `jobs`, `job_links`, `sources`, `resumes`, `applications`, `application_events`, `saved_answers`, `learning`, `interview_prep`, `company_rounds`, `mock_interviews`, `replies`, `advice`, `tasks`, `settings` and `login_sessions`. SQLAlchemy is used, so moving to PostgreSQL later is possible.

After a restart, an interrupted search or resume task runs again once. Form filling never restarts by itself.

## Safety

- The server listens only on `127.0.0.1` and refuses unknown host names.
- The password is stored as a salted scrypt hash. Sessions last 14 days, use an HttpOnly cookie, and only their hashes are stored. Repeated wrong passwords are slowed down.
- API keys are kept in `.env`, not in the database, and are left out of error messages.
- Job text is shown as plain text, and the model is told to ignore instructions in it. Python checks its output.
- The form filler opens only Lever's, Ashby's and Greenhouse's own addresses. Greenhouse forms are never submitted by it.
- The extension has access to a page only after you press its icon. After it fills in a form, it watches that tab for the site's confirmation. Its requests need a connection code, and only the code's hash is stored. It gets answers only for applications you approved, and nothing on LinkedIn, Naukri or Indeed.
- The mailbox is opened read-only. From job alerts only the jobs are kept, their tracking codes are removed, and their links are never opened. Otherwise only emails that match an application are kept, and a status changes only when you agree, except for the clear receipts described above.
- MCP has no tool to approve, send or turn on Auto apply.

The fact check compares words, so it can miss a small change in meaning. That is why every changed line is shown for review.
