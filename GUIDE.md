# AutoApply AI: how to use it

## Open the website

1. Double-click **Start AutoApply.bat** in the `Codes` folder.
2. The browser opens http://localhost:8501. The first time, choose a password of 10 characters or more.
3. To stop the website, double-click **Stop AutoApply.bat**.

**Start with Windows.bat** turns automatic starting on. Run it again to turn it off.

Forgot the password? Open a terminal in the `Codes` folder and run the line below. Your jobs and applications are kept.

    %USERPROFILE%\anaconda3\envs\Codes\python.exe -m services.auth reset

## Each day

1. At 07:00 the website searches once and reads your company career pages. If the computer was off, it does this at the next start.
2. It scores every job against your resume and prepares the best two. Change both in Settings.
3. In **Applications**, read each changed resume line. Put back your own wording with one press.
4. Fill in blank answers, then approve. Approval covers that exact resume and those answers. Any edit cancels it.
5. Open the job from its link, apply, then press **I have applied**. The Tracker reminds you after 7 days.

**Nothing is ever sent by this website.** You press Apply or Submit on the employer's or portal's page.

## Finish your Profile

Notice period, current company, city, relocation and salary answers are blank until you fill them in. The website never guesses them.

## What each site allows

| Site | Jobs come from | Applying |
|---|---|---|
| LinkedIn, Naukri, Indeed | The daily Google Jobs search, or links you paste | Prepared here, you apply on their site. Their terms restrict automation |
| Greenhouse | The company's public job list | Prepared here with the form's own questions, you apply |
| Lever, Ashby | The company's public job list | Prepared, or filled in for you to check and submit |
| Workday | The daily search, or links you paste | Prepared here, you apply on their site |

- **Greenhouse is not filled in** because the [MyGreenhouse agreement](https://my.greenhouse.io/users/agreement) bars automated means. It is written for the MyGreenhouse portal, and it is unclear whether it also covers company forms.
- **Lever and Ashby:** their published terms ([Lever](https://www.lever.co/legal/terms-of-service), [Ashby](https://www.ashbyhq.com/resources/terms)) are for employers, and no rule for applicants was found. An employer can still have its own rule.
- **Filling in forms is off** until you turn it on for a company in Connections. Attaching your resume in the form sends the file to that site before you press Submit. While the form window is open, for up to 30 minutes, other work waits.

## Use it from your iPhone

1. Install [Tailscale](https://tailscale.com/download) on the computer and the iPhone. Sign in to both with the same account.
2. Double-click **Connect iPhone.bat**. Tailscale may show a link to allow HTTPS once.
3. Stop and start the website, then open the address it showed in Safari.

Never use router port forwarding or Tailscale Funnel. Both would put your resume on the public internet.

## The agents

Each job has its own agent: job finder, match scorer, job reader, resume tailor, fact checker, application preparer, form filler and tracker. Python runs them one at a time. Only the job reader and resume tailor use the local model. Hermes is not used.

## Good to know

- Read every changed line. The fact check catches most added claims, but not every small change in meaning.
- A match score comes from fixed rules. It does not predict an interview.
- Each search day uses 4 of your SerpApi searches. The website stops at 200 a month.
- Backups are saved each day in `AutoApply_backups`, next to `Codes`, and kept for 14 days.
- Your resume, database and `.env` file are never added to Git.

## For developers

`app.py` is the login and web server, `website/` the pages, `worker.py` the background work, `agents/` the agents, and `services/` the shared parts. Run the tests with `python -m unittest` in the Conda environment `Codes`. Logs are in `data/logs`.
