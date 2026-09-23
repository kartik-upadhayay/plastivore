// A 60-line element builder. Not a framework.
//
// Everything the server sends goes in through textContent, never innerHTML, so
// a sequence, a caveat or a scaffold note cannot become markup.

export function h(tag, attrs, ...kids) {
  const node = document.createElement(tag);
  if (attrs && (typeof attrs !== 'object' || attrs instanceof Node || Array.isArray(attrs))) {
    kids.unshift(attrs);
    attrs = null;
  }
  // `value` IS APPLIED LAST, and that is not a style preference.
  //
  // An <input type=range> sanitises its value against whatever min, max and
  // step it has AT THE MOMENT the value is set. Attributes here arrive in
  // object order, so `{ type, value, min, max, step }` set the value while the
  // element still had the DEFAULTS - min 0, max 100, step 1 - and the browser
  // snapped it to that grid before the real bounds ever arrived.
  //
  // It was silent, and it was wrong in both directions. Every slider with a
  // fractional step drifted: 5.3 became 5, 8.3 became 8, 6.2 became 6.1, and
  // the polyester fraction defaulted to 1.0 in the model while its thumb sat
  // at 0.1 on screen. The number box beside it showed the true value, so the
  // screen disagreed with itself, and the run used a feedstock the slider was
  // not showing.
  let deferredValue;
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') node.className = v;
    else if (k === 'text') node.textContent = String(v);
    else if (k === 'html') node.innerHTML = v;             // literal markup only
    else if (k === 'value') deferredValue = v;
    else if (k.startsWith('on') && typeof v === 'function') {
      node.addEventListener(k.slice(2), v);
    } else if (k === 'style' && typeof v === 'object') Object.assign(node.style, v);
    else if (k === 'data') for (const [dk, dv] of Object.entries(v)) node.dataset[dk] = dv;
    else node.setAttribute(k, v === true ? '' : String(v));
  }
  if (deferredValue !== undefined) {
    node.setAttribute('value', String(deferredValue));
    // The ATTRIBUTE seeds the default; the PROPERTY is what a range input
    // actually renders its thumb from once it exists. Both, or a re-render
    // moves the thumb back to where the attribute alone put it.
    if ('value' in node) node.value = String(deferredValue);
  }
  add(node, kids);
  return node;
}

function add(node, kids) {
  for (const kid of kids) {
    if (kid === null || kid === undefined || kid === false) continue;
    if (Array.isArray(kid)) add(node, kid);
    else if (kid instanceof Node) node.appendChild(kid);
    else node.appendChild(document.createTextNode(String(kid)));
  }
}

const SVG_NS = 'http://www.w3.org/2000/svg';

export function s(tag, attrs, ...kids) {
  const node = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'text') { node.textContent = String(v); continue; }
    if (k.startsWith('on') && typeof v === 'function') {
      node.addEventListener(k.slice(2), v);
      continue;
    }
    node.setAttribute(k, String(v));
  }
  add(node, kids);
  return node;
}

/**
 * A collapsed section. The rigour stays; the reading stops being compulsory.
 *
 * The validation screen ran to four screens of scrolling, and somebody who is
 * not a specialist meets that wall and decides not to engage at all - which
 * costs us the very material the wall was built to show. Nothing here is
 * deleted, because a caveat reachable only by reading the source is not a
 * caveat. It moves one click away, behind a summary that says what is inside,
 * so the click is an informed one.
 *
 * `<details>` rather than a scripted accordion: keyboard reachable, findable
 * by the browser's own search, and it prints open.
 */
export function more(summary, ...kids) {
  const d = h('details', { class: 'more' }, h('summary', {}, summary));
  add(d, kids);
  return d;
}

export const el = (id) => document.getElementById(id);

export function fill(id, ...kids) {
  const node = typeof id === 'string' ? el(id) : id;
  if (!node) return null;
  node.replaceChildren();
  add(node, kids);
  return node;
}

/** A definition list from pairs; skips pairs whose value is null. */
export function kv(pairs, cls = 'kv') {
  const dl = h('dl', { class: cls });
  for (const [k, v] of pairs) {
    if (v === null || v === undefined) continue;
    dl.appendChild(h('dt', {}, k));
    dl.appendChild(h('dd', {}, v));
  }
  return dl;
}

/** A copy button that reports what it did rather than silently succeeding. */
export function copyButton(getText, label = 'copy') {
  const flag = h('span', { class: 'copied' });
  const btn = h('button', {
    class: 'small ghost copy',
    onclick: async () => {
      try {
        await navigator.clipboard.writeText(getText());
        flag.textContent = 'copied';
      } catch {
        // Clipboard is blocked on insecure origins in some browsers; select
        // the text instead of pretending the copy worked.
        flag.textContent = 'select it manually';
      }
      setTimeout(() => { flag.textContent = ''; }, 2200);
    },
  }, label);
  return [btn, flag];
}

export default { h, s, el, fill, kv, copyButton, more };
