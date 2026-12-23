// Keep each draft inside its own tab. Only readiness crosses the network.
(() => {
  const base = new URL('.', document.currentScript.src);
  const id = base.pathname.split('/').at(-2);
  let dirty = false, locked = false, closed = false, composing = false, dialog, draft;
  function changed(event) {
    if (!locked && !dialog?.contains(event.target)) dirty = true;
  }
  for (const name of ['input','change','compositionstart','paste','drop','pointerdown','keydown'])
    window.addEventListener(name, changed, true);
  window.addEventListener('compositionstart', () => composing = true, true);
  window.addEventListener('compositionend', () => composing = false, true);

  // The document outlives the process. Keep the actual controls, selected files,
  // listeners and in-memory editor models together, including partially typed numbers.
  function capture() {
    const focus = document.activeElement;
    const fields = [];
    for (const node of document.querySelectorAll('input, textarea, select')) {
      if (['hidden','file','password','button','submit','reset'].includes(node.type) ||
          /password|secret|token|one-time-code|api.?key|cc-/i.test([node.name,node.id,node.autocomplete].join(' '))) continue;
      if (node.validity.badInput) continue;
      if (node.multiple && node.options) {
        for (const option of node.options) fields.push([option, 'selected', option.selected]);
      } else {
        const key = ['checkbox','radio'].includes(node.type) ? 'checked' : 'value';
        fields.push([node, key, node[key]]);
      }
    }
    return {fields, focus, start:focus?.selectionStart, end:focus?.selectionEnd};
  }
  function restore() {
    // Never replay clicks, change events or submissions. Never match by position
    // against newly rendered rows belonging to a different record.
    for (const [node, key, value] of draft.fields) {
      if (node.isConnected && node[key] !== value) node[key] = value;
    }
    const {focus, start, end} = draft;
    if (focus?.isConnected) {
      focus.focus({preventScroll:true});
      if (start != null) focus.setSelectionRange(start, end);
    }
  }
  function unlock() {
    dialog?.remove();
    locked = false;
    if (draft) restore();
    draft = null;
  }
  async function send(action) {
    const response = await fetch(new URL(action, base), {
      method:'POST', cache:'no-store', credentials:'same-origin', redirect:'error',
      headers:{'X-Suite-Page':id}
    });
    return response.ok ? response.text() : '';
  }
  async function poll() {
    if (closed) return;
    let delay = 2000;
    try {
      const ready = () => document.readyState === 'complete' && !composing && !window.suiteEditor?.busy();
      const status = await send(locked ? 'locked' : ready() ? 'idle' : 'editing');
      if (closed) return;
      if (status === 'restarted') {
        if (locked && !draft) { closed = true; location.reload(); return; }
        if (await send('resume') !== 'resumed' || closed) return;
        unlock();
        window.dispatchEvent(new Event('suite-reconnected'));
        return;
      }
      if (status === 'prepare' && !locked && ready()) {
        // A failed capture must never acknowledge the update.
        draft = dirty || document.querySelector('dialog[open],input:focus,textarea:focus,select:focus') ? capture() : null;
        dialog = document.createElement('dialog');
        dialog.textContent = 'Applying update. Your work will reopen automatically.';
        dialog.addEventListener('cancel', e => e.preventDefault());
        document.body.prepend(dialog);
        dialog.showModal();
        locked = true;
        delay = 500;
      } else if (locked && (status === 'waiting' || status === 'running')) {
        unlock();
      }
    } catch { /* Keep the document intact and retry during server handoff. */ }
    finally { if (!closed) setTimeout(poll, delay); }
  }
  window.addEventListener('pagehide', event => {
    if (event.persisted) return;
    closed = true;
    navigator.sendBeacon(new URL('closed', base));
  });
  poll();
})();
