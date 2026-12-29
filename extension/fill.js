// Puts answers into the fields that fields.js numbered. It never presses Submit, Next, Save or any other button of a form.
// The only things it clicks are lists and their choices, and the user's own approved choices.
globalThis.autoapplyWait = ms => new Promise(done => setTimeout(done, ms));

globalThis.autoapplyType = (el, value) => {
  const kind = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement : el.tagName === 'SELECT' ? HTMLSelectElement : HTMLInputElement;
  el.focus();
  Object.getOwnPropertyDescriptor(kind.prototype, 'value').set.call(el, value);
  for (const name of ['input', 'change']) el.dispatchEvent(new Event(name, {bubbles: true}));
};

globalThis.autoapplyPress = el => {
  for (const [kind, name] of [[PointerEvent, 'pointerdown'], [MouseEvent, 'mousedown'], [PointerEvent, 'pointerup'], [MouseEvent, 'mouseup']])
    el.dispatchEvent(new kind(name, {bubbles: true, cancelable: true, button: 0}));
  el.click();
};

// Open a list and pick the choice that is exactly the answer. A list without that choice is left as it was.
globalThis.autoapplyChoose = async (index, value) => {
  const el = document.querySelector(`[data-autoapply="${index}"]`);
  if (!el) return false;
  const wanted = value.trim().toLowerCase();
  const visible = node => { const b = node.getBoundingClientRect(); return b.width > 1 && b.height > 1; };
  const before = new Set([...document.querySelectorAll('[role=option]')].filter(visible));
  const typed = el.tagName === 'INPUT';
  autoapplyPress(typed ? el.closest('[class*=control]') || el : el);
  if (typed) { el.focus(); autoapplyType(el, value); }
  for (let turn = 0; turn < 12; turn++) {
    await autoapplyWait(150);
    const options = [...document.querySelectorAll('[role=option]')].filter(node => visible(node) && !before.has(node));
    const match = options.find(node => {
      const text = (node.innerText || '').replace(/\s+/g, ' ').trim().toLowerCase();
      return text === wanted || text.startsWith(wanted + ' +') || text.startsWith(wanted + '+');  // "India +91"
    });
    if (match) { autoapplyPress(match); await autoapplyWait(150); return true; }
  }
  if (typed) autoapplyType(el, '');
  el.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', code: 'Escape', keyCode: 27, bubbles: true}));
  el.blur();
  return false;
};

globalThis.autoapplyAttach = (index, file) => {
  const el = document.querySelector(`[data-autoapply="${index}"]`);
  const bytes = Uint8Array.from(atob(file.data), sign => sign.charCodeAt(0));
  const box = new DataTransfer();
  box.items.add(new File([bytes], file.name, {type: file.type}));
  el.files = box.files;
  for (const name of ['input', 'change']) el.dispatchEvent(new Event(name, {bubbles: true}));
};

// Returns the numbers of the fields that could not be filled in.
globalThis.autoapplyFill = async actions => {
  const failed = [];
  for (const {index, act, value} of actions) {
    const el = document.querySelector(`[data-autoapply="${index}"]`);
    try {
      if (act === 'text') autoapplyType(el, value);
      else if (act === 'select') autoapplyType(el, [...el.options].find(option => option.text.trim() === value).value);
      else if (act === 'check') { if (!el.checked) el.click(); }
      else if (act === 'list' && !await autoapplyChoose(index, value)) failed.push(index);
    } catch (error) { failed.push(index); }
  }
  return failed;
};
