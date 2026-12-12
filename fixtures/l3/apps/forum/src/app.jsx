import {boot} from '../../shared/react.jsx';

boot('forum', (h, m, c) => h('div', {},
  c.nav([['Discussions', 'browse'], ['Draft post', 'editor'], ['Publishing desk', 'review']]),
  m.page === 'browse' && h('section', {}, h('h2', {}, 'Transit and public space'),
    c.search('Search discussions', 'Discussion results', row => h('div', {class: 'thread-row'},
      h('div', {}, h('strong', {}, row.name), h('small', {}, 'Community planning · 12 replies')),
      c.button(`Open ${row.name}`, () => m.select(row))))),
  m.page === 'editor' && h('section', {}, h('h2', {}, m.selected?.name || 'Discussion draft'),
    h('blockquote', {}, m.selected?.body || 'Write an update for your community.'),
    c.text('Post title', 'title'), c.text('Post body', 'body', {multiline: true}),
    c.select('Topic tag', 'tag', [['general', 'General'], ['transport', 'Transport']]),
    h('div', {class: 'toggle-row'}, c.open('Subscribe to thread', 'subscribed'), c.check('Bookmark discussion', 'bookmarked')),
    m.c.mode === 'moderate' && h('div', {class: 'toggle-row'}, c.check('Pin discussion', 'pinned'), c.check('Lock discussion', 'locked')),
    c.seal('Approve community policy', 'approved'), c.save(),
    c.footer(c.reference(), c.button('Review discussion', () => m.navigate('review')))),
  m.page === 'review' && h('section', {}, h('h2', {}, 'Community publishing desk'),
    h('h3', {}, m.form.title), h('p', {}, m.form.body),
    c.button('Edit discussion draft', () => m.navigate('editor')), c.footer(c.review('Publish discussion')))));
