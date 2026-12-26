# Setup

## What you need

| Item | Used for |
|---|---|
| Python 3.10 or newer | Running the website |
| One AI model: Ollama, a Claude API key or an OpenAI API key | Reading job descriptions and rewording resume lines |
| A SerpApi key (optional) | The daily Google Jobs and Naukri search |
| Microsoft Edge or Google Chrome (optional) | Semi and Auto apply |

It was built on Windows 11 with 8 GB of RAM. With `qwen3:4b` in Ollama, one tailored resume takes about 45 to 80 seconds there.

## Start and stop

```powershell
python start.py
```

The first run makes a private Python environment in `.venv`, installs the packages and creates the database in `data`. If the Python you use already has the packages, it uses that one.

| Command | What it does |
|---|---|
| `python start.py` | Starts the website and opens it |
| `python start.py --no-browser` | Starts it without opening the browser |
| `python start.py --install-only` | Installs the packages only |
| `python start.py --stop` | Stops it |

On Windows, `Start AutoApply.bat` and `Stop AutoApply.bat` do the same. `Start with Windows.bat` turns automatic starting on or off.

## First opening

1. Choose a password of 10 characters or more. This works only on the computer itself.
2. Choose the AI model. The website tests it before it is saved.
3. Upload your resume. A Word file keeps its design. Copies of a PDF get a plain layout. A scanned PDF will not work.
4. Check your details, add the job titles and place you want, and choose Manual, Semi or Auto apply.
5. In Portals, connect companies by pasting a Greenhouse, Lever or Ashby career page address.

## Keys

Add keys on the website. They are saved in the `.env` file, which Git ignores. You can also copy `.env.example` to `.env` and fill it in.

| Name | Where to get it |
|---|---|
| `SERPAPI_KEY` | [serpapi.com](https://serpapi.com/manage-api-key) |
| `ANTHROPIC_API_KEY` | [platform.claude.com](https://platform.claude.com) |
| `OPENAI_API_KEY` | [platform.openai.com](https://platform.openai.com) |

Claude and ChatGPT API use is billed by those companies. A normal chat subscription is not the same as an API key.

Each search day uses one SerpApi search for each job title, and one for Naukri. Settings has a monthly limit.

## Control the agents through MCP

The Agents page shows the exact text to add to an MCP app, such as Claude Desktop. It looks like this:

```json
{"mcpServers": {"autoapply": {"command": "<python>", "args": ["<folder>/mcp_server/autoapply_mcp.py"]}}}
```

There are 17 tools, for finding jobs, checking spam, explaining a match, preparing an application, answering new questions, suggesting what to learn, tracking, and pausing agents. Approving, sending and turning on Auto apply are left out, so only you can do those. The app you connect can read your jobs, applications and answers.

## Update

```powershell
python start.py --stop
git pull
python start.py
```

Your data is kept. If the database changes, a copy is saved first as `data/before_upgrade_*.db`.

## Other settings

| Environment variable | Meaning |
|---|---|
| `AUTOAPPLY_HOME` | Another folder for `data`, `generated_resumes` and `.env`, useful for testing on a copy |
| `AUTOAPPLY_PORT` | Another port instead of 8501 |

A test copy also runs the daily search and uses real SerpApi searches. Pause it in Settings if you don't want that.

## Tests

```powershell
python -m unittest
```

Use the Python in `.venv` if `start.py` made one. The tests use temporary folders, a pretend model and pretend job forms. They never open a job site. The form tests need Edge or Chrome.

## Common problems

| Problem | What to do |
|---|---|
| "The background worker is not running" | Stop and start the website. Look in `data/logs/worker.log` |
| The Ollama test fails | Start Ollama and check that `ollama list` shows the model |
| Forgotten password | Run `python -m services.auth reset`, then open the website on the computer |
| "Unknown address" | Open http://localhost:8501, or save your private Tailscale address in Settings and restart |
| The website does not start | Look in `data/logs/app.out.log` and `data/logs/launcher.log` |
