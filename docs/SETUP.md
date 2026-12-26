# Setup

## Requirements

| Item | Used for |
|---|---|
| Windows 10 or 11 | The worker and the start files are written for Windows |
| Conda with Python 3.10 | Running the website |
| Ollama with `qwen3:4b` (2.5 GB) | Reading job descriptions and rewording resume lines |
| SerpApi key | The daily Google Jobs search, 4 searches a day by default |
| Microsoft Edge | Form filling, and the form filling tests |

It was built on a computer with 8 GB of RAM, where one tailored resume takes about 80 seconds.

## Install

1. Create the environment and install the packages, as in the [README](../README.md#quick-start).
2. Copy `.env.example` to `.env` and add your SerpApi key.
3. Save your resume in `data\default_resume` as `master_resume.docx` or `master_resume.pdf`. Tailored copies of a PDF get a plain layout. A Word file keeps its design. A scanned PDF will not work.
4. Start the website with `Start AutoApply.bat`.

The `.bat` files expect Python in `%USERPROFILE%\anaconda3\envs\Codes`. If yours is elsewhere, edit that path in them, or run `python launcher.py` in the activated environment.

## First opening

1. Choose a password of 10 characters or more. This works only on the computer itself.
2. Fill in your Profile. Blank details stay blank in applications.
3. Add companies in Connections by pasting a Greenhouse, Lever or Ashby career page address. None are connected in a new installation.
4. Check the job titles, location and search time in Settings. The defaults are data science jobs in Chennai at 07:00.

If the search time has already passed, the first daily search starts when the website starts.

## Environment variables

| Name | Meaning |
|---|---|
| `SERPAPI_KEY` | SerpApi key, normally in `.env` |
| `AUTOAPPLY_HOME` | Another folder for `data` and `generated_resumes`, useful for testing on a copy |
| `AUTOAPPLY_PORT` | Another port instead of 8501 |

A test copy also runs the daily search and uses real SerpApi searches. Pause it in Settings if you don't want that.

## Tests

```powershell
python -m unittest
```

The tests use temporary folders, a pretend model and no job sites. They need Edge for the form filling part.

## Common problems

| Problem | What to do |
|---|---|
| "The background worker is not running" | Run `Stop AutoApply.bat`, then `Start AutoApply.bat`. Look in `data\logs\worker.log` |
| "The local AI model did not answer" | Start Ollama and check that `ollama list` shows `qwen3:4b` |
| Forgotten password | Run `python -m services.auth reset`, then open the website on the computer |
| "Unknown address" | Open http://localhost:8501, or save your private Tailscale address in Settings and restart |
