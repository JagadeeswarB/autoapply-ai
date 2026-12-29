// The extension's window. It touches a page only after a button is pressed, and talks only to the website on this computer.
// After it fills in a form, background.js follows that one tab until the site confirms the application.
const $ = id => document.getElementById(id);
let tab, state;

function show(text, points = [], warn = false) {
  const box = $('result');
  box.replaceChildren();
  const line = document.createElement('p');
  line.textContent = text;
  if (warn) line.className = 'warn';
  box.append(line);
  if (points.length) {
    const list = document.createElement('ul');
    for (const point of points) list.append(Object.assign(document.createElement('li'), {textContent: point}));
    box.append(list);
  }
}

async function ask(action, data = {}) {
  const {code, address} = await chrome.storage.local.get(['code', 'address']);
  let answer;
  try {
    answer = await fetch(`${address}/extension/${action}`, {method: 'POST', body: JSON.stringify({url: tab.url || '', ...data}),
      headers: {'Content-Type': 'application/json', 'X-AutoApply-Code': code || ''}});
  } catch (error) {
    throw new Error('The website is not running. Start AutoApply AI, then open this again.');
  }
  if (answer.status === 401) {
    await chrome.storage.local.remove('code');
    $('connect').hidden = false;
    $('work').hidden = true;
    throw new Error('The connection code is not valid any more. Make a new one on the Portals page.');
  }
  const body = await answer.json().catch(() => ({error: 'The website gave an unexpected answer.'}));
  if (body.error) throw new Error(body.error);
  return body;
}

async function run(func, args = []) {
  try {
    const [found] = await chrome.scripting.executeScript({target: {tabId: tab.id}, func, args});
    return found.result;
  } catch (error) {
    throw new Error('This page cannot be read. Open the job form in a normal tab.');
  }
}

async function load(scripts) {
  try {
    await chrome.scripting.executeScript({target: {tabId: tab.id}, files: scripts});
  } catch (error) {
    throw new Error('This page cannot be read. Open the job form in a normal tab.');
  }
}

function describe() {
  const item = state.applications.find(row => String(row.id) === $('application').value);
  $('applied').hidden = !item || !item.approved;
  $('fill').disabled = !!state.blocked || !!item && !item.approved;
  $('save').disabled = !!state.blocked;
  $('about').textContent = state.blocked ? state.blocked : !item ? 'Uses your Profile and saved answers. No resume is attached.'
    : item.approved ? 'Uses the resume and answers you approved.' : 'Not approved yet. Review and approve it on the website first.';
}

async function start() {
  [tab] = await chrome.tabs.query({active: true, currentWindow: true});
  const saved = await chrome.storage.local.get(['code', 'address']);
  if (saved.address) $('address').value = saved.address;
  if (!saved.code) { $('connect').hidden = false; return; }
  state = await ask('status', {url: tab.url || ''});
  const list = $('application');
  list.replaceChildren(new Option('Only my Profile details', '0'),
    ...state.applications.map(row => new Option(`${row.code} ${row.title}, ${row.company}`, row.id)));
  list.value = String(state.match || 0);
  $('connect').hidden = true;
  $('work').hidden = false;
  describe();
}

async function fill() {
  const application = Number($('application').value);
  show('Reading the form…');
  await load(['fields.js', 'fill.js']);
  const read = () => ({fields: autoapplyFields(), required: autoapplyRequired(), password: !!document.querySelector('input[type=password]')});
  let page = await run(read);
  const uploads = page.fields.filter(field => field.type === 'file');
  if (application && uploads.length) {
    const files = await ask('files', {application, uploads});
    for (const file of files.files) await run((index, item) => autoapplyAttach(index, item), [file.index, file]);
    // Some sites read the resume and fill in fields themselves.
    if (files.files.length) { show('Attaching your resume…'); await new Promise(done => setTimeout(done, 4000)); page = await run(read); }
  }
  const plan = await ask('answers', {application, fields: page.fields, required: page.required});
  show('Filling in the form…');
  if (application) await chrome.storage.session.set({watch: {tab: tab.id, application, until: Date.now() + 2 * 60 * 60 * 1000}});
  const failed = await run(actions => autoapplyFill(actions), [plan.actions]);
  if (application) await load(['confirm.js', 'watch.js']);
  const missed = plan.actions.filter(item => failed.includes(item.index)).map(item => item.label);
  const left = [...new Set([...plan.left, ...missed])];
  const count = plan.actions.length - missed.length;
  if (!count && !uploads.length && page.password) return show('This looks like a sign-in page. Sign in yourself, then try again on the form.', [], true);
  show(`Filled in ${count} ${count === 1 ? 'field' : 'fields'}. Check everything, then press Submit or Next yourself.`
       + (application ? ' When the site confirms it, it is marked as applied.' : '')
       + (left.length ? ' Still needs you:' : ''), left.slice(0, 12));
}

async function save() {
  show('Saving this job…');
  const page = await run(() => ({title: document.title, text: (document.querySelector('main') || document.body).innerText.slice(0, 40000)}));
  const saved = await ask('save', {url: tab.url, title: page.title, text: page.text});
  show(saved.message);
}

async function applied() {
  const answer = await ask('applied', {application: Number($('application').value)});
  show(answer.message);
  $('applied').hidden = true;
}

for (const [id, work] of [['fill', fill], ['save', save], ['applied', applied]]) {
  $(id).addEventListener('click', async () => {
    $(id).disabled = true;
    try { await work(); } catch (error) { show(error.message, [], true); }
    $(id).disabled = false;
  });
}
$('application').addEventListener('change', describe);
$('connect').addEventListener('submit', async event => {
  event.preventDefault();
  const address = $('address').value.trim().replace(/\/+$/, '');
  if (!/^http:\/\/localhost(:\d+)?$/.test(address)) return show('The address must look like http://localhost:8501.', [], true);
  await chrome.storage.local.set({code: $('code').value.trim(), address});
  $('result').replaceChildren();
  start().catch(error => show(error.message, [], true));
});
start().catch(error => show(error.message, [], true));
