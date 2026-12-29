# AutoApply AI

AutoApply AI is a job-search assistant that runs on your own computer. It finds jobs, checks them for spam, scores them against your resume, makes a tailored resume and cover letter for each one, helps you apply and keep track, and prepares you for the interview.

![Home page with a map of your matches, where nearer dots fit you better](docs/images/home.png)

*All names, companies and jobs in the pictures are made up.*

## What it does

- **Finds jobs** each day through Google Jobs, Naukri posts in Google, and the public career pages of companies on Greenhouse, Lever or Ashby. You can also paste a job from any site.
- **Gives every job an ID**, such as `AA-0012`. Its tailored resume, answers and progress are kept under that ID.
- **Checks for spam**, such as fees, bank details or a job without an interview, and shows the reasons.
- **Shows the pay** that a post states, or says "Pay not disclosed". It never guesses.
- **Tailors your resume** for the best matches, up to the daily number you choose. A fact check rejects lines that add skills, numbers or claims you did not write. Your own resume file is never changed.
- **Writes a cover letter** for each job from lines of your own resume. Every sentence is checked against its line.
- **Makes PDFs** in three designs, or keeps the Word file in your own design.
- **Shows the likely interview rounds** after you apply. What pages report about that company, with links and dates, is kept apart from what is typical for the role. If nothing is found, it says so.
- **Prepares you for interviews** with likely questions, advice and matching lines from your resume.
- **Holds a mock interview.** It asks a question aloud, you answer by speaking or typing, and it gives a mark out of 10 with the reason for every point, a plan for your next try, and a follow-up question. Speech becomes text on your computer.
- **Helps you get hired faster.** It puts new, strong matches first, drafts referral requests and follow-ups for you to send, writes LinkedIn profile text from your resume, and shows which sites and roles get you interviews.
- **Tracks applications by itself** when a job site or an email clearly confirms them. If it is not sure, it asks you.
- **Finds employers' replies and job alerts** in Gmail or another mailbox, read-only. It suggests the new status, such as Interview, and adds suitable jobs from alert emails.
- **Answers career questions.** Skills to learn, day-by-day study plans and whether a job fits you are worked out from the post and your resume. Offers, salary talks and interviews use notes with sources. The sums are done by code, not by the AI.
- **Fills in forms in your browser** with a small [extension](docs/SETUP.md#browser-extension) for Chrome and Edge. You press Submit.
- **Suggests what to learn** from the skills that suitable jobs ask for and your resume lacks. It never adds them to your resume.
- **Asks once** when a form has a new question, then remembers your answer.
- **Lets you choose the AI**: Ollama on your computer (free and private), or your own Claude or ChatGPT API key.
- **Has thirteen agents**, one for each task. You can pause them on the website or control them from another AI app through [MCP](docs/SETUP.md#control-the-agents-through-mcp).

## Three ways to apply

| Mode | What happens |
|---|---|
| **Manual apply** (default) | The website prepares everything. You apply on the job's site |
| **Semi apply** | After you approve, it fills in Lever, Ashby and Greenhouse forms in a window. You check and press Submit |
| **Auto apply** | It also approves and submits strong matches on Lever and Ashby, up to your daily number |

Auto apply sends applications in your name without you reading them first, so you must turn it on yourself. It waits 30 minutes before each one. It leaves an application to you if there is a spam warning, a blank required answer, a consent box, a login or a CAPTCHA.

For Workday and other company sites, you sign in there yourself and the browser extension fills in each page when you press its button. LinkedIn, Naukri and Indeed restrict automation in their terms, so everything is prepared and you apply there yourself. The website never asks for your password on any job site.

## Start it

You need [Python](https://www.python.org/downloads/) 3.10 or newer and [Git](https://git-scm.com/downloads).

```powershell
git clone https://github.com/JagadeeswarB/autoapply-ai.git
cd autoapply-ai
python start.py
```

The first start installs the packages, creates the database and opens http://localhost:8501. It takes a few minutes. After that, use the same command, or double-click `Start AutoApply.bat` on Windows.

The website then asks for five things: your AI model, your resume, your details, the jobs you want, and how to apply. To use Ollama, [install it](https://ollama.com/download) and run `ollama pull qwen3:4b` first. The daily Google and Naukri search needs a [SerpApi](https://serpapi.com) key.

## How it works

```mermaid
flowchart LR
  A[Find jobs] --> B[Check for spam]
  B --> C[Score the match]
  C --> D[Tailor the resume]
  D --> E[Check the facts]
  E --> F[Write the letter and answers]
  F --> G{Apply}
  G -->|Manual or Semi| H[You review and submit]
  G -->|Auto| I[Sent on Lever or Ashby]
  H --> J[Track and find replies]
  I --> J
  J --> L[Prepare the interview]
  J --> M[Advise on the offer]
  C --> K[Suggest what to learn]
```

It is built with Python, Streamlit, SQLite, SQLAlchemy, Playwright and MCP. [Architecture](docs/ARCHITECTURE.md) explains the parts.

| Jobs | A tailored resume to review |
|---|---|
| ![Job list with match scores, and the chosen job beside it](docs/images/jobs.png) | ![One changed resume line with the original above it](docs/images/applications.png) |

| A PDF design | Interview questions |
|---|---|
| ![A tailored resume as a PDF in the Modern design](docs/images/design.png) | ![Likely interview questions with a line from the resume](docs/images/interview.png) |

| Checking an offer | What to learn next |
|---|---|
| ![The adviser's sums and advice for an offer](docs/images/adviser.png) | ![Study plan for a missing skill](docs/images/learn.png) |

| Mock interview | On a phone |
|---|---|
| ![Feedback on an answer in the mock interview](docs/images/mock.png) | <img src="docs/images/phone.png" alt="Home on a phone with the nearest jobs as a list" width="260"> |

## Documentation

- [Guide](GUIDE.md): daily use, what each job site allows, and iPhone access
- [Setup](docs/SETUP.md): requirements, keys, MCP, tests and common problems
- [Architecture](docs/ARCHITECTURE.md): the agents, data and safety rules

## What has not been tested

- Submitting on a real company's form. Semi and Auto apply and the extension were tested on made-up forms, and so was noticing a site's confirmation. Choosing from lists was also tried on a real Greenhouse form, without sending it.
- The marks of the mock interview against marks from real interviewers. They were checked with about 30 made-up answers only.
- The mock interview with a real person's voice. It was tested with a computer voice, so it may mishear accents or a noisy room more often.
- The extension on a real Workday page, because that needs an account.
- A real mailbox. Reading replies and job alerts was tested against a pretend mail server and made-up emails. Real alert emails may be laid out differently, and then their jobs are left out.
- Claude and ChatGPT with a real key. They were tested against a pretend server. Ollama was tested for real.
- macOS and Linux. The code is written for them, but it was only run on Windows 11.
- iPhone access through Tailscale.

## Privacy

Your resume, jobs, answers, password hash and keys stay on your computer, and `.gitignore` keeps them out of Git. Searches send your job titles and location to SerpApi, and looking up interview rounds sends a company name and a role. With Claude or ChatGPT, job texts and resume lines go to that company. So do your questions to the Adviser, and your salary figures only if you allow it. With Ollama they do not leave your computer. In Semi and Auto apply, and with the extension, your resume and answers go to the job site whose form is filled in. In the mock interview, recordings stay on your computer and are never saved. The text of your answers goes to the AI you chose. Emails are read directly from your mail server, sorted by fixed rules, and never sent to an AI company.

## License

[MIT](LICENSE). One package it uses, PyMuPDF, has its own license (AGPL or commercial), which matters if you distribute a product that includes it. The font Instrument Sans is under the [SIL Open Font License](website/static/OFL.txt).
