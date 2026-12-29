# How to use AutoApply AI

## Open the website

Run `python start.py`, or double-click **Start AutoApply.bat** on Windows. The browser opens http://localhost:8501. To stop it, run `python start.py --stop` or double-click **Stop AutoApply.bat**.

The first time, five short steps ask for your AI model, resume, details, the jobs you want and how to apply. See [Setup](docs/SETUP.md) for keys and problems.

## Each day

1. At 07:00 the website looks for new jobs. If the computer was off, it does this at the next start.
2. It gives each job an ID, checks it for spam, scores it, and prepares the best ones up to your daily number. The number is 3 until you change it.
3. **Home** shows a map of your open jobs. The nearer a dot is to you, the better the job fits your resume. Press a named job to open it. Below the map is the most useful next step.
4. In **Applications**, read the changed resume lines one at a time, and the cover letter. Put back your own wording with one press. Fill in blank answers. Choose the Word file or a PDF in **Design**.
5. Approve and apply. An approval covers that exact resume, design, letter and answers, so any edit cancels it.
6. The **Tracker** finds any application by its job ID and reminds you to follow up after 7 days. The message is ready under **Messages** on the application.

## Choose how to apply

Change this in **Settings**.

- **Manual apply:** open the job, attach the tailored resume, copy your answers, apply, then press **I have applied**.
- **Semi apply:** approve, then the Lever, Ashby or Greenhouse form opens in a window and is filled in. Check it and press Submit yourself. Attaching the resume already sends the file to that site.
- **Auto apply:** strong matches on Lever and Ashby are approved and sent for you. You have 30 minutes to read or stop each one. Turning it off also stops the ones that are waiting.

If a site does not confirm that an application arrived, the website asks you to check. It never submits twice.

## Tracking by itself

An approved application moves to Applied by itself in three cases:

- The Semi apply window or the browser extension filled in the form, and the site then shows a clear message that the application arrived.
- An email that arrives after your approval says the application was received, and it names the company and the job title. This needs a connected mailbox.
- Auto apply sent it, and the site confirmed it.

The application's page shows the reason, with a button to undo it. If you opened a form and nothing confirmed it, Home asks "Did you send this application?". On LinkedIn, Naukri and Indeed the website sees nothing, so press **I have applied** yourself or rely on the email. You can turn this off in Settings.

## Pay

Each job shows the pay that its post states, with the source and the amount for each month before tax. Most employers in India leave it out, and then the job says **Pay not disclosed**. Open **Pay, score and description** to see what similar posts in your own list pay, if at least four state it. That is a rough guide, not the employer's figure. On **Jobs** you can sort by pay or show only the posts that state it.

## Sort the job list

**Sort by** on **Jobs** has eleven choices: strong and new, best match, newest or oldest added, recently posted, highest or lowest pay, least experience needed, and company, job title or location from A to Z. "Added" is the day the website found the job. "Posted" is the day the job site gives. Jobs that do not state the pay, date or experience come last in those lists, and likely scams are always at the end.

## The browser extension

It fills in the job form on the page you have open. [Setup](docs/SETUP.md#browser-extension) shows how to add it.

1. Approve the application on the website.
2. Open the form in your browser. Sign in there if the site asks.
3. Press the AutoApply icon, check that the right application is chosen, and press **Fill in this page**.
4. Check everything, then press Next or Submit yourself. On a form with several steps, press the button again on each one.
5. When the site confirms it, the application moves to Applied by itself. If it does not, press **I have applied**.

It can also save the job you are reading, so you don't need to paste it. If a form sits inside another page, open it in its own tab first. It does not work on LinkedIn, Naukri and Indeed.

## Replies from employers

**Replies** reads your inbox every three hours once you connect it. It shows emails from companies you applied to, with a guess such as Interview or Rejected. Press the button to move the application, or keep its status. It can miss an email that does not name the company, and its guess can be wrong.

It also adds suitable jobs from the job-alert emails that LinkedIn, Naukri, Indeed, Foundit and Glassdoor send you. Turn on alerts on those sites first. The links in the emails are never opened. An alert has no full description, so paste that on the job before you prepare it. You can turn this off in Settings.

## Prepare for an interview

When an application moves to Applied, **Interview** shows the likely rounds in two separate parts:

- **Reported for this company** lists pages found with one Google search, each with its site, link and date. The rounds named there are counted by fixed rules. They may be about another role, city or year, so open the links. If nothing is found, it says so. The website does not open the pages itself, because sites such as Glassdoor and AmbitionBox restrict automated reading.
- **Typical rounds** come from a published guide for that kind of role. They are not about the company.

The search is done once for each company, and only if the month still has searches to spare after finding jobs. You can also press **Look it up** yourself, with a better known name if the post uses an unusual one.

The page also gets likely questions, short advice and a matching line of your resume. Write your own short answers and practise them. The questions are guesses by the AI model.

## Practise in a mock interview

1. Open **Mock interview**, choose a job, a round and the number of questions, and press **Start the interview**.
2. Your browser reads the question aloud, with a voice that is on your device.
3. Press the microphone and answer, or type. The first time, press **Download and set up** to get the free speech model. You can delete it on the same page.
4. Correct any word that was heard wrongly, then press **Get feedback**.
5. Go to the next question, answer the follow-up, or try again. At the end you see a summary.

The website counts length, pace and filler words itself. The AI model comments on the content, and can be wrong about technical points. It is told not to judge your accent. 

**Marks.** Each answer gets a mark out of 10. A fixed guide says what counts:

| Question | What gives points |
|---|---|
| A story from work | Answers the question 3, the situation 1, what you did 2, the result 2, length 1, easy to follow 1 |
| Technical | Answers the question 3, real use 2, how or why 2, result or limit 1, length 1, easy to follow 1 |
| About you | Answers the question 3, your background 2, link to this job 2, your aim 1, length 1, easy to follow 1 |
| A fact, such as notice period | Answers the question 3, a clear answer 4, reason or room to move 1, length 1, easy to follow 1 |

An answer that only partly answers the question gets 6 at most, and one that misses it gets 2 at most. The page shows the sentence that earned each point, what would raise the mark, and a plan for your next try. The marks show how complete an answer is. They do not check if a technical point is correct, and they cannot predict a real interview.

A recording is held in memory only while you are on its question, and is never saved. Your answers are kept as text until you delete them under **Earlier practice**. Use headphones or a quiet room for better results.

## Get hired faster

This page brings four things together:

- **Do these first:** follow-ups that are due, applications without a referral request, and strong matches posted in the last 3 days.
- **Messages:** a referral request, a note to the recruiter, a follow-up, a question about the rounds, and a thank-you. They use your Profile and one line of your resume. You fill in the [blanks] and send them yourself. Press **I sent it** to keep a record.
- **What gets you interviews:** compares job sites, roles and match scores, once 10 applications have an answer or are 14 days old.
- **Your LinkedIn profile:** a headline and About text from your resume. Copy them into LinkedIn yourself.

## Ask the Adviser

Choose a job under **About** first if your question is about one job. The website compares the post with your resume by fixed rules for questions such as "What skills do I need?", "Give me a study plan for 3 days", "Is this a good fit?", "How can I improve my resume?" and "What will they ask me?". It counts words, so it can miss a skill that is described in another way. A study plan gives each day two topics at most, tasks, and something to have ready at the end. The AI model suggests the tasks. Ask for a message to a recruiter, and you get a draft to send yourself.

For other questions, such as "How do I ask for more?" or "What do I say when HR asks my expected salary?", **Adviser** looks up short notes based on published career guides, adds your own facts, and gives both to your AI model. Each answer links to the guides.

For an offer, open **Check an offer** and type what they offer, what you want and the lowest you would accept. The website does the sums and says whether to accept, ask or wait, looking at pay only. It does not know market salaries, so look those up yourself. For interview stories it gives a frame with blanks, because a model would invent one. The model can still be wrong, and it is not legal or tax advice.

## Pages that help you improve

- **Questions** lists what job forms asked that your Profile does not answer. Answer once and it is remembered. Questions about one company, and consent boxes, are always left to you.
- **Learn** shows which missing skills appear in the most jobs that suit you, with a starting link and a study plan. They are never added to your resume. Add them yourself after you learn them.

## What each site allows

| Site | Jobs come from | Applying | Extension |
|---|---|---|---|
| Lever, Ashby | The company's public job list | Manual, Semi or Auto | Yes |
| Greenhouse | The company's public job list | Manual or Semi | Yes |
| Workday and others | Google Jobs, the extension, or a page you paste | Manual | Yes |
| Naukri | One Google search a day for Naukri posts, or a page you paste | Manual | No |
| LinkedIn, Indeed | Google Jobs, or a page you paste | Manual | No |

- **Naukri** limits automated reading of its pages, so the website never opens them. Google shows only a short summary of each post. To tailor a resume for one, open it, copy the description and paste it on that job.
- **LinkedIn** [does not permit](https://www.linkedin.com/help/linkedin/answer/a1341387) browser extensions or bots that copy data or automate activity, and it can restrict accounts.
- **Greenhouse** bars automated means in its [MyGreenhouse agreement](https://my.greenhouse.io/users/agreement). That covers MyGreenhouse accounts and does not mention the companies' own forms. So forms are filled in while you watch, but never sent without you.
- **Workday** needs a separate account at each company, so the website never opens it. Workday's [terms](https://www.workday.com/en-us/legal/site-terms.html) for its own sites bar outside applications without consent. It is unclear whether that covers company career sites, so the extension only fills in a page when you press its button.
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
- No study was found that shows applying early raises your chances. New posts come first because a post can close.
- The website stops searching at 200 SerpApi searches a month. You can change that in Settings.
- Backups are saved each day in a folder named `AutoApply_backups`, next to the website's folder, and kept for 14 days.
