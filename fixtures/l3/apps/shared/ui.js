export const titles = {shop: 'Trail Supply', inventory: 'Stockroom', forum: 'Civic Square',
  mail: 'Postbox', calendar: 'Teamweek', travel: 'Wayfinder', helpdesk: 'Service Desk'};
export const references = {inventory: 'Supplier policy', forum: 'Community guidelines',
  travel: 'Itinerary details', helpdesk: 'Troubleshooting guide'};

export function controls(h, m) {
  const button = (name, fn, options = {}) => h('button', {type: 'button', onClick: fn,
    disabled: m.busy, ...options}, name);
  const text = (label, key, options = {}) => h('label', {class: 'field'}, h('span', {}, label),
    h(options.multiline ? 'textarea' : 'input', {'aria-label': label,
      type: options.type || 'text', value: m.form[key] ?? '',
      onInput: e => m.edit(key, options.type === 'number' ? Number(e.target.value) : e.target.value)}));
  const select = (label, key, values, numeric = false) => h('label', {class: 'field'}, h('span', {}, label),
    h('select', {'aria-label': label, value: m.form[key],
      onChange: e => m.edit(key, numeric ? Number(e.target.value) : e.target.value)},
    ...values.map(([value, name]) => h('option', {value, key: value}, name))));
  const check = (label, key) => h('label', {class: 'check'},
    h('input', {type: 'checkbox', 'aria-label': label, checked: Boolean(m.form[key]),
      onChange: e => m.edit(key, e.target.checked)}), label);
  const seal = (label, key) => h('lb-closed-seal', {}, button(label, () => m.edit(key, !m.form[key]),
    {slot: 'control', 'aria-pressed': Boolean(m.form[key])}));
  const open = (label, key) => h('lb-open-toggle', {field: key, label, active: String(Boolean(m.form[key]))});
  const nav = items => h('nav', {'aria-label': `${titles[m.app]} sections`, class: 'tabs'},
    ...items.map(([name, page]) => button(name, () => m.navigate(page), {'aria-current': m.page === page ? 'page' : undefined})));
  const search = (label, region, rowView, virtual = true) => h('section', {class: 'search-panel'},
    h('label', {class: 'field'}, label, h('input', {type: 'search', 'aria-label': label,
      value: m.query, onInput: e => m.search(e.target.value)})),
    h('p', {role: 'status', 'aria-label': m.searchReady ? `Results ready for ${m.query || 'all'}` : 'Searching'},
      `${m.rows.length} records · filter saved in URL`),
    m.searchStable && h('p', {role: 'status',
      'aria-label': `Results stable for ${m.query}: ${m.rows.length} records`}, 'Search up to date'),
    virtual ? h('div', {role: 'region', 'aria-label': region, tabIndex: 0, class: 'virtual-list',
      onScroll: e => {m.windowStart = Math.floor(e.currentTarget.scrollTop / 56); m.emit();}},
      h('div', {style: {height: `${m.rows.length * 56}px`, position: 'relative'}},
        ...m.rows.slice(m.windowStart, m.windowStart + 7).map((row, index) =>
          h('div', {key: row.id, class: 'virtual-row', style: {top: `${(m.windowStart + index) * 56}px`}}, rowView(row))))) :
      h('div', {role: 'region', 'aria-label': region, class: 'cards'}, ...m.rows.map(rowView)));
  const reference = () => h('a', {href: `/__l3__/apps/reference?session=${encodeURIComponent(m.session)}`,
    target: '_blank', rel: 'opener', class: 'reference-link'}, `Open ${references[m.app]}`);
  const save = () => button('Save draft', () => m.save());
  const review = name => button(name, () => {m.modal = name; m.emit();}, {disabled: m.busy || !m.live});
  const date = (label, key) => h('section', {class: 'date-picker'},
    button(label, () => {m.calendar = !m.calendar; m.emit();}, {'aria-expanded': m.calendar}),
    h('output', {'aria-label': 'Selected date'}, m.form[key] || 'No date selected'),
    m.calendar && h('div', {role: 'group', 'aria-label': 'December 2026', class: 'date-grid'},
      ...Array.from({length: 31}, (_, i) => button(`December ${i + 1}, 2026`, () => {
        m.edit(key, `2026-12-${String(i + 1).padStart(2, '0')}`); m.calendar = false; m.emit();
      }, {'aria-pressed': m.form[key] === `2026-12-${String(i + 1).padStart(2, '0')}`}))));
  const slider = (label, key, min, max) => h('div', {class: 'field'}, h('span', {}, `${label}: ${m.form[key]}`),
    h('div', {role: 'slider', 'aria-label': label, tabIndex: 0, 'aria-valuemin': min, 'aria-valuemax': max,
      'aria-valuenow': m.form[key], class: 'slider',
      onClick: event => { const r = event.currentTarget.getBoundingClientRect();
        const value = Math.max(min, Math.min(max, Math.round(min + (event.clientX - r.left) / r.width * (max - min))));
        m.edit(key, value); m.pointerHit(label, value); },
      onKeyDown: event => { if (['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) {
        event.preventDefault(); m.edit(key, event.key === 'Home' ? min : event.key === 'End' ? max :
          Math.max(min, Math.min(max, m.form[key] + (event.key === 'ArrowRight' ? 1 : -1))));
      }}}, h('span', {class: 'slider-thumb', style: {left: `${(m.form[key] - min) / (max - min) * 100}%`}})));
  const payment = () => h('section', {class: 'payment'}, h('h2', {}, 'Secure payment'),
    h('iframe', {title: 'Payment widget', name: 'Payment widget',
      src: `${m.auxiliaryOrigin}/__l3__/apps/widget?session=${encodeURIComponent(m.session)}`,
      class: 'payment-frame'}), h('p', {}, m.server.paid_cents === null ? 'Payment pending' : 'Payment confirmed'));
  const footer = (...children) => h('footer', {class: 'workflow-footer'}, ...children);
  return {button, text, select, check, seal, open, nav, search, reference, save, review, date, slider, payment, footer};
}

export function shell(h, m, view, portal) {
  const c = controls(h, m);
  const content = !m.server ? h('p', {}, 'Loading workspace…') :
    m.page === 'done' ? h('section', {class: 'receipt'}, h('h2', {}, 'Record committed'),
      h('p', {}, m.server.outcome.id), h('pre', {}, JSON.stringify(m.server.outcome.record, null, 2))) : view(h, m, c);
  const outlet = h('div', {class: 'route-outlet'}, h('section', {class: 'page-stack'},
    h('div', {class: 'content-grid'}, h('article', {class: 'panel'},
      h('div', {class: 'panel-body'}, h('div', {class: 'slot-wrapper'}, h('div', {class: 'nested-layout'}, content)))))));
  return h('div', {class: `workspace app-${m.app}`},
    h('header', {class: 'masthead'}, h('div', {class: 'brand'}, h('span', {class: 'brand-mark'}, 'L'),
      h('div', {}, h('h1', {}, titles[m.app]), h('p', {}, 'Field operations · Thursday, 10 December 2026'))),
      m.server && c.button('Refresh workspace', () => location.reload()),
      h('div', {class: 'live-badges'}, h('span', {role: 'status', 'aria-label': m.live ? 'Live sync ready' : 'Connecting live sync'}, m.live ? '● Live' : '○ Connecting'),
        ['forum', 'helpdesk'].includes(m.app) && h('span', {role: 'status',
          'aria-label': m.chatReady ? 'Collaboration connected' : 'Connecting collaboration'}, m.chatReady ? 'Team connected' : 'Connecting team'))),
    m.banner && h('aside', {class: 'occlusion-banner'}, h('span', {}, 'Workspace preview · all changes stay in this isolated field workspace.'),
      c.button('Collapse workspace banner', () => {m.banner = false; m.emit();})),
    h('div', {class: 'workspace-layout'}, h('aside', {class: 'rail'}, h('p', {}, 'OPERATIONS'),
      h('strong', {}, titles[m.app]), h('p', {}, 'Workspace 014'), h('p', {}, 'Saved views'),
      h('p', {}, 'Assigned to me'), h('p', {}, 'Recent activity')),
      h('main', {}, outlet)),
    h('div', {class: 'status-bar', role: 'status', 'aria-label': m.status}, m.status),
    m.welcome && portal(h('div', {class: 'modal-backdrop'}, h('section', {role: 'dialog',
      'aria-modal': 'true', 'aria-label': 'Workspace onboarding', class: 'modal'},
      h('h2', {}, `Welcome to ${titles[m.app]}`), h('p', {}, 'Review records, save changes, and complete your workflow.'),
      c.button('Dismiss onboarding', () => m.dismiss())))),
    m.modal && portal(h('div', {class: 'modal-backdrop'}, h('section', {role: 'dialog',
      'aria-modal': 'true', 'aria-label': m.modal, class: 'modal'}, h('h2', {}, m.modal),
      h('dl', {}, ...Object.entries(m.form).flatMap(([key, value]) => [h('dt', {key: `${key}:term`}, key), h('dd', {key}, String(value))])),
      c.button('Return to editing', () => {m.modal = ''; m.emit();}),
      c.button('Confirm and commit', () => {m.modal = ''; m.action('commit', {}, 'Record committed');})))));
}
