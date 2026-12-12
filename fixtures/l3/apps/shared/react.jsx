import React, {useEffect, useSyncExternalStore} from 'react';
import {createRoot} from 'react-dom/client';
import {createPortal} from 'react-dom';
import {Model} from './model.js';
import {shell} from './ui.js';

const h = (type, props, ...children) => {
  if (props?.class) { props = {...props, className: props.class}; delete props.class; }
  return React.createElement(type, props, ...children.flat(Infinity).filter(x => x !== false && x != null));
};
export function boot(app, view) {
  const m = new Model(app);
  function App() {
    useSyncExternalStore(m.subscribe, m.snapshot);
    useEffect(() => { m.start(); return () => m.stop(); }, []);
    return shell(h, m, view, child => createPortal(child, document.body));
  }
  createRoot(document.getElementById('app')).render(h(App));
}
