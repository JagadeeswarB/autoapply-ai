# AutoApply AI

AutoApply AI is a job-search assistant that runs on your own computer. It finds jobs, checks them for spam, scores them against your resume, makes a tailored resume and cover letter for each one, helps you apply and keep track, and prepares you for the interview.

![Home page with the next step, progress and best matches](docs/images/home.png)

*All names, companies and jobs in the pictures are made up.*

## What it does

- **Finds jobs** each day through Google Jobs, Naukri posts in Google, and the public career pages of companies on Greenhouse, Lever or Ashby. You can also paste a job from any site.
- **Gives every job an ID**, such as `AA-0012`. Its tailored resume, answers and progress are kept under that ID.
- **Checks for spam**, such as fees, bank details or a job without an interview, and shows the reasons.
- **Shows the pay** that a post states, or says "Pay not disclosed". It never guesses.
- **Tailors your resume** for the best matches, up to the daily number you choose. A fact check rejects lines that add skills, numbers or claims you did not write. Your own resume file is never changed.
- **Writes a cover letter** for each job from lines of your own resume. Every sentence is checked against its line.
- **Makes PDFs** in three designs, or keeps the Word file in your own design.
- **Prepares you for interviews** with likely questions, advice and matching lines from your resume.
- **Tracks applications by itself** when a job site or an email clearly confirms them. If it is not sure, it asks you.
- **Finds employers' replies** in Gmail or another mailbox, read-only, and suggests the new status, such as Interview.
- **Answers career questions** about offers, salary talks and interviews, from notes with sources. The sums are done by code, not by the AI.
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
| ![Job list with IDs, match scores and skills](docs/images/jobs.png) | ![Changed resume lines beside the originals](docs/images/applications.png) |

| A PDF design | Interview questions |
|---|---|
| ![A tailored resume as a PDF in the Modern design](docs/images/design.png) | ![Likely interview questions with a line from the resume](docs/images/interview.png) |

| Checking an offer | What to learn next |
|---|---|
| ![The adviser's sums and advice for an offer](docs/images/adviser.png) | ![Study plan for a missing skill](docs/images/learn.png) |

| On a phone |
|---|
| <img src="docs/images/phone.png" alt="Job list on a phone in dark mode" width="260"> |

## Documentation

- [Guide](GUIDE.md): daily use, what each job site allows, and iPhone access
- [Setup](docs/SETUP.md): requirements, keys, MCP, tests and common problems
- [Architecture](docs/ARCHITECTURE.md): the agents, data and safety rules

## What has not been tested

- Submitting on a real company's form. Semi and Auto apply and the extension were tested on made-up forms, and so was noticing a site's confirmation. Choosing from lists was also tried on a real Greenhouse form, without sending it.
- The extension on a real Workday page, because that needs an account.
- A real mailbox. Reading replies was tested against a pretend mail server.
- Claude and ChatGPT with a real key. They were tested against a pretend server. Ollama was tested for real.
- macOS and Linux. The code is written for them, but it was only run on Windows 11.
- iPhone access through Tailscale.

## Privacy

Your resume, jobs, answers, password hash and keys stay on your computer, and `.gitignore` keeps them out of Git. Searches send your job titles and location to SerpApi. With Claude or ChatGPT, job texts and resume lines go to that company. So do your questions to the Adviser, and your salary figures only if you allow it. With Ollama they do not leave your computer. In Semi and Auto apply, and with the extension, your resume and answers go to the job site whose form is filled in. Emails are read directly from your mail server, sorted by fixed rules, and never sent to an AI company.

## License

[MIT](LICENSE). One package it uses, PyMuPDF, has its own license (AGPL or commercial), which matters if you distribute a product that includes it.
