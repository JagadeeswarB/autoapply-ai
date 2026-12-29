// Reads the visible fields of a job form with their questions. Nothing on the page is changed, except a number on each
// field so that it can be found again. The website's form filler and the browser extension both use this file.
globalThis.autoapplyFields = () => {
  const seen = el => { const b = el.getBoundingClientRect(), s = getComputedStyle(el);
    // Some lists add a second, hidden box only to show an error. Nobody can type there.
    if (el.getAttribute('aria-hidden') === 'true' || el.tabIndex < 0 && !['radio', 'checkbox'].includes(el.type)) return false;
    return b.width > 1 && b.height > 1 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const text = el => (el ? el.innerText || el.textContent || '' : '').replace(/\s+/g, ' ').trim();
  const label = el => {
    // Lever writes the question beside the field. The field's own label is only "Yes" or "Type your response".
    const question = el.closest('.application-question');
    const own = question && text(question.querySelector('.application-label'));
    if (own) return own;
    if (['radio', 'checkbox'].includes(el.type)) {
      const group = el.closest('fieldset, [role=group], [role=radiogroup], [class*=fieldEntry]');
      const name = group && text(group.querySelector('legend, label'));
      if (name) return name;
    }
    if (el.labels && el.labels.length) return text(el.labels[0]);
    const by = el.getAttribute('aria-labelledby');
    if (by) return by.split(' ').map(id => text(document.getElementById(id))).join(' ').trim();
    if (el.getAttribute('aria-label')) return el.getAttribute('aria-label');
    const box = el.closest('.application-question, .application-field, [class*=fieldEntry], [data-automation-id^=formField], fieldset');
    return text(box && box.querySelector('.application-label, label, legend')) || el.placeholder || '';
  };
  // A list that opens on a click: an input with the combobox role (Greenhouse), or a button (Workday).
  const opens = el => el.tagName === 'BUTTON' || el.getAttribute('role') === 'combobox';
  const chosen = el => {
    if (el.tagName === 'BUTTON') return !/^(select one|select|choose|none selected)?$/i.test(text(el));
    if (el.getAttribute('role') !== 'combobox') return !!el.value;
    const control = el.closest('[class*=control]');
    return !!el.value || !!(control && control.querySelector('[class*=single-value], [class*=multi-value]'));
  };
  return [...document.querySelectorAll('input, textarea, select, button[aria-haspopup=listbox]')].map((el, index) => {
    el.setAttribute('data-autoapply', index);
    const name = label(el);
    return {index, tag: el.tagName.toLowerCase(), type: opens(el) ? 'list' : (el.type || '').toLowerCase(),
            name: el.name || el.id || '', label: name.replace(/[*✱]/g, '').trim(), filled: chosen(el), visible: seen(el),
            checked: !!el.checked,
            option: ['radio', 'checkbox'].includes(el.type) ? text(el.labels && el.labels[0]) || el.value : '',
            options: el.tagName === 'SELECT' ? [...el.options].map(o => o.text.trim()).filter(Boolean) : [],
            required: el.required || el.getAttribute('aria-required') === 'true' || /[*✱]\s*$/.test(name)};
  });
};

// Every question the form marks as required, including ones built without an ordinary field.
globalThis.autoapplyRequired = () => [...document.querySelectorAll('label, legend, .application-label')].filter(el => {
  const b = el.getBoundingClientRect();
  return b.width > 1 && b.height > 1 && (/[*✱]\s*$/.test(el.innerText || '') || /required/i.test(String(el.className)));
}).map(el => el.innerText.replace(/[*✱]/g, '').replace(/\s+/g, ' ').trim()).filter(Boolean);
