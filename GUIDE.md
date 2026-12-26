# How to use AutoApply AI

## Open the website

Run `python start.py`, or double-click **Start AutoApply.bat** on Windows. The browser opens http://localhost:8501. To stop it, run `python start.py --stop` or double-click **Stop AutoApply.bat**.

The first time, five short steps ask for your AI model, resume, details, the jobs you want and how to apply. See [Setup](docs/SETUP.md) for keys and problems.

## Each day

1. At 07:00 the website looks for new jobs. If the computer was off, it does this at the next start.
2. It gives each job an ID, checks it for spam, scores it, and prepares the best ones up to your daily number. The number is 3 until you change it.
3. **Home** shows the most useful next step.
4. In **Applications**, read each changed resume line. Put back your own wording with one press. Fill in blank answers.
5. Approve and apply. An approval covers that exact resume and those answers, so any edit cancels it.
6. The **Tracker** finds any application by its job ID and reminds you to follow up after 7 days.

## Choose how to apply

Change this in **Settings**.

- **Manual apply:** open the job, attach the tailored resume, copy your answers, apply, then press **I have applied**.
- **Semi apply:** approve, then the form opens in a window and is filled in. Check it and press Submit yourself. Attaching the resume already sends the file to that site.
- **Auto apply:** strong matches on Lever and Ashby are approved and sent for you. You have 30 minutes to read or stop each one. Turning it off also stops the ones that are waiting.

If a site does not confirm that an application arrived, the website asks you to check. It never submits twice.

## Pages that help you improve

- **Questions** lists what job forms asked that your Profile does not answer. Answer once and it is remembered. Questions about one company, and consent boxes, are always left to you.
- **Learn** shows which missing skills appear in the most jobs that suit you, with a starting link and a study plan. They are never added to your resume. Add them yourself after you learn them.

## What each site allows

| Site | Jobs come from | Applying |
|---|---|---|
| Lever, Ashby | The company's public job list | Manual, Semi or Auto |
| Greenhouse | The company's public job list | Manual. The answers follow the form's own questions |
| Naukri | One Google search a day for Naukri posts, or a page you paste | Manual |
| LinkedIn, Indeed | Google Jobs, or a page you paste | Manual |
| Workday and others | Google Jobs, or a page you paste | Manual |

- **Naukri** limits automated reading of its pages, so the website never opens them. Google shows only a short summary of each post. To tailor a resume for one, open it, copy the description and paste it on that job.
- **Greenhouse** is not filled in because the [MyGreenhouse agreement](https://my.greenhouse.io/users/agreement) bars automated means. It is unclear whether that also covers company forms.
- **Lever and Ashby** publish terms for employers ([Lever](https://www.lever.co/legal/terms-of-service), [Ashby](https://www.ashbyhq.com/resources/terms)), and no rule for applicants was found. An employer can still have its own rule.

## Spam check

It looks for common signs of a fake job and shows the words it found. It can miss a scam, and it can be wrong. If you trust a flagged job, say so on that job. Never pay for a job. In India, you can report fraud at https://cybercrime.gov.in or call 1930.

## Use it from your iPhone

This has not been tested yet, and the helper file is for Windows.

1. Install [Tailscale](https://tailscale.com/download) on the computer and the iPhone. Sign in to both with the same account.
2. Double-click **Connect iPhone.bat**. Tailscale may show a link to allow HTTPS once.
3. Stop and start the website, then open the address it showed in Safari.

Never use router port forwarding or Tailscale Funnel. Both would put your resume on the public internet.

## Good to know

- Read every changed line. The fact check catches most added claims, but not every small change in meaning.
- A match score comes from fixed rules. It does not predict an interview.
- The website stops searching at 200 SerpApi searches a month. You can change that in Settings.
- Backups are saved each day in a folder named `AutoApply_backups`, next to the website's folder, and kept for 14 days.
