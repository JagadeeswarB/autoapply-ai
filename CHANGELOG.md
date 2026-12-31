# Changes

## v1.0.0

The first release of AutoApply AI, an AI job-search assistant that runs on your own computer. It is free for personal and other noncommercial use.

### What you can do

- **Find jobs** through Google Jobs, Naukri posts in Google, and the career pages of companies on Greenhouse, Lever and Ashby. Each job gets an ID, a match score, a scam check and its stated pay.
- **Change your job titles** at any time. A search for the new ones starts at once, and jobs that no longer match wait under Other roles.
- **Tailor your resume** for each job. A fact check rejects any line that adds a skill, number or claim you did not write, and you see the old and new wording side by side.
- **Write a cover letter** from lines of your own resume, and make a PDF in one of three designs.
- **Apply your way:** Manual (the default), Semi, which fills in the form and leaves Submit to you, or Auto, which you must turn on yourself. A browser extension fills in other company sites.
- **Track applications** from site confirmations and emails, with a reason and an undo button.
- **Prepare for the interview** with likely rounds and questions, and a mock interview by voice with marks out of 10 and a plan for your next try.
- **Get advice** on offers, salary talks and what to learn next.
- **Choose the AI:** Ollama on your computer (free and private), or your own Claude or ChatGPT key.
- **Try it with made-up data:** `python start.py --demo`

### Start it

```powershell
git clone https://github.com/JagadeeswarB/autoapply-ai.git
cd autoapply-ai
python start.py
```

You need Python 3.10 or newer, and Ollama or an API key. The daily Google search needs a SerpApi key. See [Setup](https://github.com/JagadeeswarB/autoapply-ai/blob/main/docs/SETUP.md).

### Good to know

- Business use, such as a paid website, needs permission. See [License and permission](https://github.com/JagadeeswarB/autoapply-ai#license-and-permission).
- It was built and tested on Windows 11. The code is written for macOS and Linux too, but has not been run there.
- LinkedIn, Naukri and Indeed restrict automation, so everything is prepared and you apply there yourself.
- Form filling was tested on made-up forms, not by submitting to a real company. Claude and ChatGPT were tested against a pretend server.
- The mock interview was tested with a computer voice, and its marks are practice guidance only.
- The full list is under [What has not been tested](https://github.com/JagadeeswarB/autoapply-ai#what-has-not-been-tested).
