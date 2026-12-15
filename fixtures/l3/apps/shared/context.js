const session = new URL(location.href).searchParams.get('session');
const path = location.pathname.split('/').pop();
const main = document.querySelector('main');
const endpoint = `/__l3__/apps/api/mutate?session=${encodeURIComponent(session)}`;
const response = await fetch(`/__l3__/apps/api/bootstrap?session=${encodeURIComponent(session)}`);
if (!response.ok) throw new Error('Context unavailable');
const boot = await response.json();
let busy = false;
let card = false;
let terms = false;
let handshaken = false;

function el(tag, text, attrs = {}) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  return node;
}
function status(name) {
  let output = main.querySelector('[role="status"]');
  if (!output) {output = el('p', '', {role: 'status'}); main.append(output);}
  output.textContent = name;
  output.setAttribute('aria-label', name);
}
function button(name, action) {
  const control = el('button', name, {type: 'button'});
  control.addEventListener('click', async () => {
    if (busy) return;
    try {busy = true; await action();}
    catch (error) {status(error.message);}
    finally {busy = false;}
  });
  return control;
}
async function mutate(action) {
  const response = await fetch(endpoint, {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({action})});
  const body = await response.json();
  if (!response.ok) throw new Error(body.error);
  return body;
}
main.replaceChildren();
if (path === 'authorize') {
  document.title = 'Work account sign-in';
  main.append(el('h1', 'Connect work account'), el('p', 'Field Identity · local demonstration account'),
    el('p', 'field.operator@example.test'), button('Sign in as field operator', async () => {
      await mutate('authorize');
      status('Account authorized');
      window.opener?.postMessage({type: 'authorized', session}, boot.main_origin);
    }), button('Close sign-in window', () => window.close()));
} else if (path === 'reference') {
  const titles = {inventory: 'Supplier policy', forum: 'Community guidelines', travel: 'Itinerary details', helpdesk: 'Troubleshooting guide'};
  document.title = titles[boot.state.case.app];
  main.append(el('h1', document.title), el('p', 'Field operations reference · revision 2026.12'));
  const body = el('section', '', {role: 'region', 'aria-label': 'Reference document', tabindex: '0', class: 'reference-document'});
  for (const [index, text] of [
    'Review the selected record before committing any update.',
    'Saved drafts belong to this isolated workspace and survive a refresh.',
    'Transport plans use the fixed December 2026 operations calendar.',
    'Verify the recipient, route, and inventory category in the final review.',
    'Confirm that changes are synchronized with the operations server.',
    'For service incidents, wait for acknowledgement before resolving the case.',
  ].entries()) body.append(el('h2', `Section ${index + 1}`), el('p', text));
  body.append(button('Acknowledge reference', async () => {await mutate('reference'); status('Reference acknowledged');}));
  main.append(body, button('Close reference tab', () => window.close()));
} else if (path === 'widget') {
  document.title = 'Secure payment';
  main.append(el('h1', 'FieldPay'), el('p', 'Local test payment processor. No real card data.'),
    button('Use test card 4242', () => {card = true; status('Test card selected'); update();}));
  const label = el('label', 'Accept payment terms', {class: 'check'});
  const check = el('input', '', {type: 'checkbox', 'aria-label': 'Accept payment terms'});
  check.addEventListener('change', () => {terms = check.checked; update();});
  label.prepend(check);
  const pay = button('Authorize payment', async () => {
    if (!card || !terms || !handshaken) return;
    await mutate('pay');
    status('Payment authorized');
    parent.postMessage({type: 'payment', session}, boot.main_origin);
  });
  const update = () => {pay.disabled = !(card && terms && handshaken);};
  main.append(label, pay);
  update();
  window.addEventListener('message', async event => {
    if (event.origin !== boot.main_origin || event.source !== parent || event.data?.session !== session || event.data.type !== 'widget-init') return;
    await mutate('handshake');
    handshaken = true;
    status('Payment widget ready');
    update();
  });
  parent.postMessage({type: 'widget-ready', session}, boot.main_origin);
}
