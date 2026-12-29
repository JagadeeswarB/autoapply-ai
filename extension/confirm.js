// Finds a job site's own message that an application arrived. The website's form window uses this file too.
// Only plain function declarations, because the file can be loaded into the same page more than once.
function autoapplyConfirmed() {
  const seen = box => box.offsetParent !== null || box.getClientRects().length > 0;
  const boxes = [...document.querySelectorAll('input, textarea, select')].filter(box =>
    seen(box) && !['hidden', 'button', 'submit', 'search'].includes(box.type));
  const send = [...document.querySelectorAll('button, input[type=submit], [role=button]')].some(button =>
    seen(button) && /^\s*(submit|send)( your| my)?( application)?\s*$/i.test(button.innerText || button.value || ''));
  // While the form is still there, nothing was sent, whatever the text around it says.
  if (boxes.length > 2 || send) return '';
  // A list of all applications at one company also says "received" beside each of them.
  if (/userhome|\/(dashboard|my-?applications)\b/i.test(location.pathname)) return '';
  const words = /(your )?application (has been |was |is )(now )?(successfully )?(submitted|received|sent)\b|^application (submitted|received|sent)\b|thank(s| you) for (applying|submitting your application)|we(’|'| ha)ve received your application/i;
  const line = (document.body ? document.body.innerText : '').slice(0, 20000).split('\n').map(text => text.trim())
    .find(text => text.length < 300 && words.test(text) && !/\b(if|once|after|when|until|not|before)\b[^.]*\bapplication (has|was|is)/i.test(text));
  if (line) return line.slice(0, 160);
  return /\/(thanks|thank-you|thank_you|confirmation)\/?$/i.test(location.pathname) ? 'its thank-you page' : '';
}
