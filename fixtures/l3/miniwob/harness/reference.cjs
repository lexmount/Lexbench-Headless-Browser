/* DOM-free seed-to-goal reference. No reward code or browser state is used. */
'use strict';
process.env.TZ = 'UTC';
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const freeze = require('./determinism.js');
const upstream = path.join(__dirname, '../upstream');

function reference(env, seed) {
  if (!/^[a-z0-9-]+$/.test(env)) throw new Error('Invalid environment');
  const context = vm.createContext({window: {location: {search: ''}}});
  for (const file of ['core/core.js', 'common/ui_utils.js']) {
    vm.runInContext(fs.readFileSync(path.join(upstream, file), 'utf8'), context);
  }
  const html = fs.readFileSync(path.join(upstream, 'miniwob', env + '.html'), 'utf8');
  for (const script of html.matchAll(/<script>([\s\S]*?)<\/script>/g)) {
    vm.runInContext(script[1], context);
  }
  if (env.startsWith('book-flight')) {
    vm.runInContext(fs.readFileSync(path.join(upstream, 'common/special/book-flight/domestic.js'), 'utf8'), context);
  }
  context.Math = vm.runInContext('Math', context);
  context.Math.random = freeze.random(seed);
  context.Date = freeze.freezeDate(Date);
  const c = context.core, u = context.ui_utils;
  let goal;
  if (env.startsWith('email-inbox')) {
    const emails = context.generateEmails();
    let email, action, reply, to;
    if (env.endsWith('nl-turk')) {
      const shuffled = c.shuffle(emails.slice());
      action = c.sample(context.EMAIL_ACTIONS); email = shuffled[0];
      if (action === 'reply') reply = u.generateWords(1, 5);
      if (action === 'forward') to = shuffled[1].name;
    } else if (env === 'email-inbox-forward-nl') {
      const shuffled = c.shuffle(emails.slice());
      action = 'forward'; email = shuffled[0];
      if (context.Math.random() < 0.0) to = c.sample(u.PEOPLE_NAMES);
      else to = shuffled[1].name;
    } else {
      email = emails[c.randi(0, emails.length)]; action = c.sample(context.EMAIL_ACTIONS);
      if (action === 'reply') reply = u.generateWords(1, 5);
      if (action === 'forward') to = c.sample(u.PEOPLE_NAMES);
    }
    goal = {kind: 'email', emails, sender: email.name, subject: email.subject,
      body: email.body, action, reply: reply || null, to: to || null};
  } else if (env.startsWith('social-media')) {
    context.totalResults = c.randi(env === 'social-media' ? 5 : 6, env === 'social-media' ? 10 : 12);
    const posts = context.generateMedia();
    const action = c.sample(Object.keys(context.ACTIONS));
    const index = c.randi(0, context.totalResults), user = posts[index].username;
    const count = posts.filter(p => p.username === user).length;
    const amount = env.endsWith('-some') ? c.randi(1, count + 1) : env.endsWith('-all') ? count : 1;
    goal = {kind: 'social', posts, action, actionName: context.ACTIONS[action], user, amount,
      toggle: env !== 'social-media'};
  } else if (env.startsWith('book-flight')) {
    const origin = c.sample(context.DOMESTIC_FLIGHTS);
    const split = text => text.replace(/(\s\()|(\))/g, '_').split('_').slice(0, 2);
    const from = c.sample(split(origin));
    const destination = c.sample(context.DOMESTIC_FLIGHTS), to = c.sample(split(destination));
    const date = u.toDateString(u.randomDate(context.START_DATE, context.END_DATE));
    const criterion = c.sample(context.DESIRED_FLIGHT);
    const flights = context.generateFlights(origin, to, date);
    const optimum = Math.min(...flights.map(f => criterion === 'cheapest' ? f.price : f.duration));
    const index = flights.findIndex(f => (criterion === 'cheapest' ? f.price : f.duration) === optimum);
    goal = {kind: 'flight', origin, destination, from, to, date, criterion, flights, index};
  } else if (env === 'search-engine') {
    const p = context.searchEngine();
    goal = {kind: 'search', query: p.expectedSearch, index: p.expectedIndex, results: p.results};
  } else if (env.startsWith('click-tab-2')) {
    let links = [], tabs;
    while (!links.length) {
      tabs = env.endsWith('-hard') ? c.randi(2, 7) : env.endsWith('-medium') ? 2 : env.endsWith('-easy') ? 1 : 3;
      for (let i = 1; i <= tabs; i++) {
        const words = u.generateWords(20).split(/\s/g);
        for (const word of words) if (context.Math.random() < 0.2) links.push({tab: i, text: word});
      }
    }
    const text = links[c.randi(0, links.length)].text;
    if (env.endsWith('-medium')) links = links.filter(l => l.tab === 1);
    goal = {kind: 'tabs', tabs, links, text,
      tab: links.find(l => l.text === text)?.tab || 2,
      absent: !links.some(l => l.text === text)};
  } else if (env.startsWith('choose-date') || env === 'enter-date') {
    goal = {kind: 'date', date: u.toDateString(u.randomDate(context.START_DATE, context.END_DATE))};
  } else if (env.startsWith('use-autocomplete')) {
    const item = u.COUNTRIES[c.randi(0, u.COUNTRIES.length)];
    const prefix = item.slice(0, c.randi(2, 5)), suffix = item.slice(-c.randi(2, 5));
    goal = {kind: 'autocomplete', item, prefix, suffix, matchEnd: c.randf(0, 1) < 0.75};
  } else if (env === 'terminal') {
    context.currentFiles = []; context.currentExtensions = []; context.generateFiles();
    const extension = c.sample(context.currentExtensions);
    goal = {kind: 'terminal', files: context.currentFiles, extension};
  } else if (env === 'form-sequence') {
    c.sample(['horizontal', 'vertical']);
    const initial = c.randi(-10, 11); c.randi(50, 115);
    goal = {kind: 'form-slider', initial, value: c.randi(-10, 11), checkbox: c.randi(1, 4)};
  } else if (env === 'form-sequence-2') {
    goal = {kind: 'form-radio', radio: c.randi(1, 4), value: c.randi(-10, 51), textbox: c.randi(1, 4)};
  } else if (env === 'form-sequence-3') {
    goal = {kind: 'form-dropdown', choice: c.sample(context.SELECT_OPTS.slice(1, -1)), button: c.sample(context.BUTTONS)};
  } else if (env.startsWith('login-user')) {
    goal = {kind: 'login', username: c.sample(u.FIFTY_NAMES).toLowerCase(), password: u.generateString(2, 6)};
    if (env.endsWith('-popup')) goal.popup = c.sample(['username', 'password', null, null]);
  } else if (env === 'order-food') {
    const mode = c.sample([0, 1]);
    if (mode === 0) {
      const items = [];
      while (items.length < context.EXPECTED_ANSWERS) {
        const item = c.sample(context.MENU);
        if (!items.some(i => i.id === item.id)) items.push(item);
      }
      goal = {kind: 'food', mode: 'names', menu: context.MENU, items};
    } else goal = {kind: 'food', mode: 'type', menu: context.MENU, amount: c.randi(2, 5), type: c.sample(context.FOOD_TYPES)};
  } else throw new Error('No reference for ' + env);
  return JSON.parse(JSON.stringify(goal));
}

module.exports = {reference};
if (require.main === module) {
  const requests = JSON.parse(fs.readFileSync(0, 'utf8'));
  process.stdout.write(JSON.stringify(requests.map(r => reference(r.env, r.seed))) + '\n');
}
