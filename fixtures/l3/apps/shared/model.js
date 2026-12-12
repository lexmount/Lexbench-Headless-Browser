// All app clocks and PRNG draws are frozen before framework startup.
const NativeDate = globalThis.Date;
const epoch = NativeDate.parse('2026-12-10T12:00:00.000Z');
globalThis.Date = class extends NativeDate {
  constructor(...args) { super(...(args.length ? args : [epoch])); }
  static now() { return epoch; }
};
let seed = 1729;
Math.random = () => ((seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296);

const defaults = (app, c) => ({
  shop: {customer: '', address: '', city: '', delivery: 'standard', coupon: '', gift_note: ''},
  inventory: {id: '', stock: 0, price: 0, category: 'general', reason: '', published: false},
  forum: {id: '', title: '', body: '', tag: 'general', subscribed: false, bookmarked: false,
    pinned: false, locked: false, approved: false},
  mail: {id: c.mode === 'reply' ? '' : 'new', to: '', subject: '', body: '', attachment: '',
    label: 'inbox', encrypted: false, starred: false, delivery: 'now'},
  calendar: {id: c.mode === 'reschedule' ? '' : 'new', title: '', date: '', hour: 8, duration: 30,
    attendee: '', room: 'oak', reminder: '0', video: false, confirmed: false},
  travel: {destination: '', date: '', traveler: '', seat: '', bags: 0, hotel: 'none',
    fare: 'saver', insurance: false, note: ''},
  helpdesk: {id: '', assignee: 'unassigned', priority: 'low', tag: 'general', note: '',
    reply: '', notify: false, status: 'open'},
}[app]);

class OpenToggle extends HTMLElement {
  static observedAttributes = ['active', 'label'];
  connectedCallback() {
    if (this.shadowRoot) return;
    const root = this.attachShadow({mode: 'open'});
    const style = document.createElement('style');
    style.textContent = 'button{font:inherit;padding:10px 16px;border:1px solid #42637b;border-radius:7px;background:#eef5fa;color:#14354c;cursor:pointer}';
    const button = document.createElement('button');
    button.type = 'button';
    button.addEventListener('click', () => this.dispatchEvent(new CustomEvent('fixture-toggle',
      {bubbles: true, composed: true, detail: {field: this.getAttribute('field')}})));
    root.append(style, button);
    this.attributeChangedCallback();
  }
  attributeChangedCallback() {
    const button = this.shadowRoot?.querySelector('button');
    if (button) {
      button.textContent = this.getAttribute('label');
      button.setAttribute('aria-pressed', String(this.getAttribute('active') === 'true'));
    }
  }
}
class ClosedSeal extends HTMLElement {
  connectedCallback() {
    if (this.ready) return;
    this.ready = true;
    const root = this.attachShadow({mode: 'closed'});
    const mark = document.createElement('span');
    mark.textContent = ' ◈ ';
    mark.setAttribute('aria-hidden', 'true');
    const slot = document.createElement('slot');
    slot.name = 'control';
    root.append(mark, slot);
    // The slotted native button is the public, accessible proxy to the closed component.
    this.addEventListener('click', () => { mark.textContent = ' ◆ '; });
  }
}
customElements.define('lb-open-toggle', OpenToggle);
customElements.define('lb-closed-seal', ClosedSeal);

export class Model {
  constructor(app) {
    this.app = app;
    this.listeners = new Set();
    this.version = 0;
    this.session = new URL(location.href).searchParams.get('session') || `demo-${app}`;
    this.storageKey = `l3:${app}:${this.session}`;
    this.page = 'browse';
    this.query = new URL(location.href).searchParams.get('q') || '';
    this.records = [];
    this.rows = [];
    this.form = {};
    this.colors = {};
    this.pointerHits = [];
    this.server = null;
    this.busy = false;
    this.status = 'Loading workspace';
    this.live = false;
    this.chatReady = false;
    this.chatAck = false;
    this.banner = true;
    this.welcome = !sessionStorage.getItem(`${this.storageKey}:welcome`);
    this.modal = '';
    this.selected = null;
    this.windowStart = 0;
    this.searchGeneration = 0;
    this.searchReady = false;
    this.searchStable = false;
    this.searchRace = !new URL(location.href).searchParams.has('q');
    this.calendar = false;
    this.onToggle = e => this.edit(e.detail.field, !this.form[e.detail.field]);
    this.onMessage = async e => {
      if (e.origin !== this.auxiliaryOrigin || e.data?.session !== this.session) return;
      if (e.data.type === 'widget-ready') {
        e.source.postMessage({type: 'widget-init', session: this.session}, e.origin);
      }
      if (['authorized', 'payment'].includes(e.data.type)) {
        const boot = await this.get('bootstrap');
        this.server = boot.state;
        this.status = e.data.type === 'authorized' ? 'Account connected' : 'Payment confirmed';
        this.emit();
      }
    };
  }
  subscribe = callback => { this.listeners.add(callback); return () => this.listeners.delete(callback); };
  snapshot = () => this.version;
  emit() { this.version += 1; this.listeners.forEach(fn => fn()); }
  path(endpoint) { return `/__l3__/apps/api/${endpoint}?session=${encodeURIComponent(this.session)}`; }
  async get(endpoint) {
    const response = await fetch(this.path(endpoint));
    if (!response.ok) throw new Error(`Request failed (${response.status})`);
    return response.json();
  }
  async start() {
    try {
      const boot = await this.get('bootstrap');
      this.server = boot.state;
      this.c = this.server.case;
      this.auxiliaryOrigin = boot.auxiliary_origin;
      this.records = boot.records;
      this.rows = boot.records;
      let local = {};
      try { local = JSON.parse(localStorage.getItem(this.storageKey) || '{}'); } catch { /* empty draft */ }
      this.form = {...defaults(this.app, this.c), ...this.server.draft, ...local.form};
      this.pointerHits = local.pointerHits || this.server.pointer_hits;
      this.selected = boot.records.find(row => row.id === this.form.id) || null;
      this.page = this.server.outcome ? 'done' : local.page || 'browse';
      this.status = this.server.outcome ? 'Record committed' : 'Workspace ready';
      document.addEventListener('fixture-toggle', this.onToggle);
      window.addEventListener('message', this.onMessage);
      this.events = new EventSource(this.path('events'));
      this.events.onmessage = event => {
        const data = JSON.parse(event.data);
        if (data.state === 'ready') {
          this.live = true;
          this.events.close();
          this.emit();
        }
      };
      if (['forum', 'helpdesk'].includes(this.app)) {
        this.socket = new WebSocket(`${location.origin.replace('http', 'ws')}${this.path('chat')}`);
        this.socket.onmessage = event => {
          const data = JSON.parse(event.data);
          if (data.type === 'joined') this.chatReady = true;
          if (data.type === 'ack') {
            this.chatAck = true;
            this.status = 'Reply acknowledged';
          }
          this.emit();
        };
        this.socket.onclose = () => {
          this.chatReady = false;
          this.emit();
        };
      }
      this.emit();
      this.search(this.query, true);
    } catch (error) { this.status = error.message; this.emit(); }
  }
  stop() {
    this.events?.close(); this.socket?.close();
    document.removeEventListener('fixture-toggle', this.onToggle);
    window.removeEventListener('message', this.onMessage);
  }
  persist() { localStorage.setItem(this.storageKey, JSON.stringify({form: this.form, page: this.page, pointerHits: this.pointerHits})); }
  pointerHit(control, value) {
    this.pointerHits = this.pointerHits.filter(hit => hit.control !== control).concat({control, value});
    this.persist();
  }
  edit(key, value) { this.form[key] = value; this.persist(); this.emit(); }
  navigate(page) { this.page = page; this.persist(); this.emit(); }
  dismiss() { this.welcome = false; sessionStorage.setItem(`${this.storageKey}:welcome`, '1'); this.emit(); }
  async search(term, initial = false) {
    this.query = term;
    this.searchReady = false;
    this.searchStable = false;
    const url = new URL(location.href);
    url.searchParams.set('q', term);
    history.replaceState(null, '', url);
    const generation = ++this.searchGeneration;
    this.emit();
    const phase = this.searchRace ? (initial ? 'broad' : 'narrow') : '';
    const endpoint = `${this.path('search')}&q=${encodeURIComponent(term)}&phase=${phase}`;
    try {
      // Two independent implementations exercise XHR and fetch in real production builds.
      const data = ['inventory', 'mail'].includes(this.app) ? await new Promise((resolve, reject) => {
        const xhr = new XMLHttpRequest();
        xhr.open('GET', endpoint);
        xhr.responseType = 'json';
        xhr.onload = () => xhr.status === 200 ? resolve(xhr.response) : reject(new Error('Search failed'));
        xhr.onerror = () => reject(new Error('Search disconnected'));
        xhr.send();
      }) : await fetch(endpoint).then(response => response.json());
      if (generation !== this.searchGeneration) {
        if (data.phase === 'broad' && this.searchReady) {
          this.searchRace = false;
          this.searchStable = true;
          this.emit();
        }
        return;
      }
      this.rows = data.records;
      this.windowStart = 0;
      this.searchReady = true;
      this.searchStable = !this.searchRace;
      this.emit();
      if (data.phase === 'narrow') {
        const response = await fetch(this.path('search-applied'), {method: 'POST',
          headers: {'Content-Type': 'application/json'}, body: JSON.stringify({query: term})});
        if (!response.ok) throw new Error('Search acknowledgement failed');
      }
    } catch (error) { this.status = error.message; this.emit(); }
  }
  select(row) {
    this.selected = row;
    if ('id' in this.form) this.form.id = row.id;
    if (this.app === 'inventory') Object.assign(this.form, {stock: row.stock, price: row.price});
    if (this.app === 'travel') this.form.destination = row.name;
    this.navigate('editor');
  }
  async action(action, extra = {}, status = 'Changes synchronized') {
    if (this.busy) return;
    this.busy = true;
    this.status = 'Saving changes';
    this.emit();
    try {
      const response = await fetch(this.path('mutate'), {method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({action, revision: this.server.revision, ...extra})});
      const state = await response.json();
      if (!response.ok) throw new Error(state.error);
      this.server = state;
      this.status = status;
      if (action === 'commit') this.navigate('done');
    } catch (error) { this.status = error.message; }
    finally { this.busy = false; this.emit(); }
  }
  save() { return this.action('save', {record: this.form, pointer_hits: this.pointerHits}, 'Draft saved'); }
  add(row) {
    // Paint optimistically, then replace with the server's authoritative cart.
    const current = this.server.cart[row.id] || {quantity: 0, color: this.colors[row.id] || 'moss'};
    const old = JSON.parse(JSON.stringify(this.server.cart));
    this.server.cart[row.id] = {...current, quantity: current.quantity + 1};
    return this.action('add', {id: row.id, color: this.colors[row.id] || 'moss'}, 'Cart synchronized').then(() => {
      if (this.status !== 'Cart synchronized') { this.server.cart = old; this.emit(); }
    });
  }
  connect() {
    window.open(`${this.auxiliaryOrigin}/__l3__/apps/authorize?session=${encodeURIComponent(this.session)}`,
      'Work account sign-in', 'popup,width=540,height=640');
  }
  sendReply() {
    if (this.socket?.readyState !== WebSocket.OPEN) {
      this.chatReady = false;
      this.status = 'Collaboration disconnected; refresh workspace';
      this.emit();
      return;
    }
    this.chatAck = false;
    this.status = 'Sending reply';
    this.socket.send(JSON.stringify({message: this.form.reply}));
    this.emit();
  }
}
