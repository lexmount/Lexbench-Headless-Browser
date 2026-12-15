import {createApp, h as vueH, shallowRef, onMounted, onUnmounted, Teleport} from 'vue';
import {Model} from './model.js';
import {shell} from './ui.js';

const h = (type, props, ...children) => {
  // React spells this onKeyDown; Vue's native event key is onKeydown.
  if (props?.onKeyDown) {
    const {onKeyDown, ...rest} = props;
    props = {...rest, onKeydown: onKeyDown};
  }
  return vueH(type, props, children.flat(Infinity).filter(x => x !== false && x != null));
};
export function boot(app, view) {
  const m = new Model(app);
  createApp({setup() {
    const tick = shallowRef(0);
    const unsubscribe = m.subscribe(() => tick.value++);
    onMounted(() => m.start());
    onUnmounted(() => {unsubscribe(); m.stop();});
    return () => {tick.value; return shell(h, m, view, child => vueH(Teleport, {to: 'body'}, child));};
  }}).mount(document.getElementById('app'));
}
