# Demo

## Open the demo

```powershell
python start.py --demo
```

It opens http://localhost:8502 with a made-up person, Asha Example, and made-up jobs in data, sales and front-end work. It starts with the job title Data Scientist. Change the titles in Settings, for example to Sales Executive or Front End Engineer, and the list changes with them. It uses Ollama with `qwen3:4b`, and keeps its data in `data/demo`, apart from your own. **The search and the mailbox are off, so the demo never finds real jobs.** For those, run `python start.py` without `--demo`. The links of the jobs lead nowhere.

Open it in a private browser window. Otherwise signing in to the demo signs you out of your own website, because both are on `localhost`.

To stop it, run `python start.py --stop --demo`. To begin again, stop it and delete the folder `data/demo`.

## Before you record

1. Choose a password for the demo.
2. On **Jobs**, open **Data Scientist, Forecasting** at Fabrikam Foods and press **Prepare application**. It takes one to three minutes, so do this first.
3. Open **Mock interview**. If you want to speak your answers, press **Download and set up** once. You can also type them.
4. Start a mock interview for Fabrikam Foods with 3 questions, and leave the first question open in a second tab.
5. Make the browser window about 1280 by 800, hide the bookmarks, and turn off notifications.

## The script, about 55 seconds

| Time | Show | Say |
|---|---|---|
| 0 to 5 s | **Home**, the map of matches | "This is an AI job-search assistant that runs on my own laptop." |
| 5 to 13 s | **Jobs**: open Fabrikam Foods and show the score and skills | "It finds jobs, scores each one against my resume, and tells me why." |
| 13 to 18 s | The post by Quick Career Hub, with its warning | "It also catches scams, like this one asking for a registration fee." |
| 18 to 32 s | **Applications**: the old and new wording of a line, then the skills under **Learn** | "It rewrites my resume for the job, but a fact check stops it from inventing anything. Skills I don't have go to a learning list, not on my resume." |
| 32 to 36 s | The **Cover letter** tab | "The cover letter comes from my own lines too." |
| 36 to 50 s | **Mock interview**: give a short answer, press **Get feedback**, cut the wait, and show the mark | "Then it interviews me, gives a mark out of 10, and shows what would raise it." |
| 50 to 55 s | The GitHub page | "It's free for personal use, and you can read all the code. The link is below." |

An answer you can give in the mock interview, for a question about a problem at work:

> The planners ordered too much fresh food, so a lot of it was thrown away. I built a demand forecasting model for 120 stores and explained the results to them every week. In the end they used it for every order.

## After you record

- Cut the waiting times, and say in the text that they were cut.
- Add captions, because many people watch without sound.
- To put the video at the top of the README, edit `README.md` on GitHub, drag the file to the marked place, and save. GitHub limits the file size, so keep it short.
