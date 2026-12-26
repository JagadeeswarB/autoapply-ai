# AutoApply AI

AutoApply AI is a job-search assistant that runs on your own computer. It finds jobs, shows how well each one matches your resume, and makes a tailored copy of your resume for the best matches and any job you choose. It also drafts your answers and keeps track of where you applied.

**You stay in control.** It never sends an application. You review and approve each one, then press Apply yourself.

Built with Python, Streamlit and Ollama.

## What it does

- **Finds jobs** once a day through Google Jobs (SerpApi), and from the public career pages of companies that use Greenhouse, Lever or Ashby. You can also paste a job.
- **Scores each job** with fixed rules and shows the reasons.
- **Tailors your resume** with a local model (`qwen3:4b` in Ollama). A fact check rejects lines that add skills, numbers or claims you did not write. The master resume is never changed.
- **Drafts answers** from your Profile only. Unknown answers stay blank.
- **Records your approval** of one exact resume and set of answers. Any later edit cancels it.
- **Fills in Lever and Ashby forms**, if you turn it on, and stops before Submit.
- **Tracks applications** and follow-up dates, and makes a daily backup.

## Quick start

You need Windows, Conda, [Ollama](https://ollama.com), a [SerpApi](https://serpapi.com) key and Microsoft Edge (for form filling only).

```powershell
conda create -n Codes python=3.10
conda activate Codes
pip install -r requirements.txt
ollama pull qwen3:4b
copy .env.example .env
```

1. Put your key in `.env`.
2. Save your resume as `data\default_resume\master_resume.docx` or `.pdf`.
3. Double-click `Start AutoApply.bat` and choose a password at http://localhost:8501.

[Setup](docs/SETUP.md) has the details, including what to do if Conda is in another folder.

## Documentation

| Document | What it covers |
|---|---|
| [GUIDE.md](GUIDE.md) | Daily use, iPhone access, and what each job site allows |
| [docs/SETUP.md](docs/SETUP.md) | Installation, settings, tests and common problems |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | How the parts work together, the data, and the safety rules |

## Current limits

- LinkedIn, Naukri, Indeed and Workday cannot be connected or auto-applied. The website prepares the application and you apply there.
- Form filling was tested on a made-up form only. On real sites, only the field labels were read.
- iPhone access through Tailscale has not been tested.
- Submitting after approval and reading job-alert emails are not built.
- The website runs on Windows only.

## Privacy

Your resume, jobs database, generated resumes, password hash and API key stay on your computer. `.gitignore` keeps `.env`, `data/` and `generated_resumes/` out of this repository. Searches send only the job titles and location to SerpApi.
