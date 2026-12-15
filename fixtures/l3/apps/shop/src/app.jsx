import {boot} from '../../shared/react.jsx';

boot('shop', (h, m, c) => h('div', {},
  c.nav([['Catalog', 'browse'], ['Cart', 'cart'], ['Delivery', 'editor'], ['Payment and order', 'payment']]),
  m.page === 'browse' && h('section', {}, h('h2', {}, 'Equipment for the field'),
    h('p', {}, 'Build your kit. Select a color before adding equipment.'),
    c.search('Search products', 'Product results', row => h('article', {key: row.id, class: 'product-card'},
      h('div', {class: 'product-art', 'aria-hidden': 'true'}, row.id.toUpperCase()), h('h3', {}, row.name),
      h('p', {}, `$${(row.price / 100).toFixed(2)}`),
      h('label', {class: 'field'}, 'Color', h('select', {'aria-label': `Color for ${row.name}`,
        value: m.colors[row.id] || 'moss', onChange: e => {m.colors[row.id] = e.target.value; m.emit();}},
        h('option', {value: 'moss'}, 'Moss'), h('option', {value: 'slate'}, 'Slate'))),
      c.button(`Add ${row.name}`, () => m.add(row))), false)),
  m.page === 'cart' && h('section', {}, h('h2', {}, 'Your field kit'),
    ...Object.entries(m.server.cart).map(([id, item]) => {
      const row = m.records.find(p => p.id === id);
      return h('article', {key: id, class: 'cart-row'}, h('h3', {}, row.name), h('p', {}, item.color),
        h('label', {class: 'field'}, 'Quantity', h('select', {'aria-label': `Quantity for ${row.name}`,
          value: String(item.quantity), onChange: e => m.action('quantity', {id, quantity: Number(e.target.value)}, 'Cart synchronized')},
          ...Array.from({length: 9}, (_, i) => h('option', {value: String(i + 1), key: i}, String(i + 1))))),
        c.button(`Remove ${row.name}`, () => m.action('remove', {id}, 'Cart synchronized')));
    }), c.footer(c.button('Continue to delivery', () => m.navigate('editor')))),
  m.page === 'editor' && h('section', {}, h('h2', {}, 'Delivery details'),
    h('div', {class: 'form-grid'}, c.text('Customer name', 'customer'), c.text('Street address', 'address'),
      c.text('City', 'city'), c.select('Delivery method', 'delivery', [['standard', 'Standard'], ['express', 'Express']]),
      c.text('Coupon code', 'coupon'), c.text('Gift note', 'gift_note', {multiline: true})),
    c.save(), c.footer(c.button('Continue to payment', () => m.navigate('payment')))),
  m.page === 'payment' && h('section', {}, h('h2', {}, 'Review and pay'),
    h('p', {}, `${Object.keys(m.server.cart).length} product lines · ${m.form.delivery} delivery`),
    c.payment(), c.footer(c.review('Place order')))));
