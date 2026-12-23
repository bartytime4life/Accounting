// One registration per rendered page. Never transmit or store form values.
(() => {
  const base = new URL('.', document.currentScript.src);
  let dirty = false, locked = false, closed = false, dialog, noted = false;
  function changed(event) {
    if (!locked && !dialog?.contains(event.target)) dirty = true;
  }
  for (const name of ['input', 'change', 'compositionstart', 'paste', 'drop', 'pointerdown', 'keydown'])
    window.addEventListener(name, changed, true);

  function message(text, modal) {
    dialog?.remove();
    dialog = document.createElement('dialog');
    dialog.setAttribute('role', 'status');
    dialog.textContent = text + ' ';
    dialog.addEventListener('cancel', e => e.preventDefault());
    document.body.prepend(dialog);
    if (modal) dialog.showModal();
    else {
      const ready = document.createElement('button');
      ready.type = 'button';
      ready.textContent = 'I saved my work';
      ready.onclick = event => {
        if (!event.isTrusted) return;
        dirty = false;
        noted = false;
        dialog.remove();
      };
      dialog.append(ready);
      dialog.show();
    }
  }

  async function poll() {
    if (closed) return;
    let delay = 3000;
    try {
      const action = dirty ? 'editing' : locked ? 'locked' : 'idle';
      const response = await fetch(new URL(action, base), {
        method: 'POST', cache: 'no-store', credentials: 'same-origin', redirect: 'error'
      });
      const status = await response.text();
      if (closed || !response.ok) return;
      if (status === 'restarted') {
        if (!dirty && locked) { closed = true; location.reload(); }
        return;
      }
      if (status === 'running' || !document.body || document.readyState !== 'complete') return;
      delay = 1000;
      if (dirty && (!noted || !dialog?.isConnected)) {
        noted = true;
        message('Update ready. Save your changes here, then confirm or close this tab. You may need to sign in to the app again.', false);
      } else if (!dirty && status === 'prepare' && !locked) {
        message('Applying an update. This page will reopen automatically.', true);
        locked = true;
      } else if (locked && status === 'waiting') {
        locked = false;
        dialog?.remove();
      }
    } catch { /* Keep the document intact through the server handoff. */ }
    finally { if (!closed) setTimeout(poll, delay); }
  }
  window.addEventListener('pagehide', event => {
    if (event.persisted) return;
    closed = true;
    navigator.sendBeacon(new URL('closed', base));
  });
  poll();
})();
