// Local to this browser profile. Never submit, replay clicks or restore markup.
(() => {
  'use strict';
  const prefix = 'suite-drafts-v1:';
  let db, current;
  function warning() {
    if (document.getElementById('suite-storage-warning')) return;
    const box = document.createElement('p');
    box.id = 'suite-storage-warning';
    box.setAttribute('role','alert');
    box.textContent = 'Draft storage unavailable or full. Keep this tab open and save your work.';
    (document.querySelector('dialog[open]') || document.body).prepend(box);
  }
  const opened = new Promise(resolve => {
    try {
      const request = indexedDB.open('suite-local-drafts', 1);
      request.onupgradeneeded = () => request.result.createObjectStore('drafts');
      request.onsuccess = () => { db = request.result; resolve(); };
      request.onerror = request.onblocked = () => { warning(); resolve(); };
    } catch { warning(); resolve(); }
  });

  // A synchronous journal covers reloads before the strict transaction commits.
  function write(key, entry) {
    const raw = JSON.stringify(entry);
    try { localStorage.setItem(key, raw); } catch { warning(); }
    try {
      if (!db) return;
      const tx = db.transaction('drafts', 'readwrite', {durability:'strict'});
      const store = tx.objectStore('drafts');
      store.put(entry, key);
      tx.onabort = warning;
      tx.oncomplete = () => {
        try { if (localStorage.getItem(key) === raw) localStorage.removeItem(key); }
        catch { warning(); }
      };
    } catch { warning(); }
  }

  async function read(scope) {
    await opened;
    const entries = new Map();
    if (db) await new Promise(resolve => {
      const tx = db.transaction('drafts');
      const req = tx.objectStore('drafts').openCursor(IDBKeyRange.bound(scope, scope + '\uffff'));
      req.onsuccess = () => {
        const row = req.result;
        if (row) { entries.set(row.key, row.value); row.continue(); }
      };
      tx.oncomplete = resolve;
      tx.onabort = () => { warning(); resolve(); };
    });
    try {
      for (const key of Object.keys(localStorage)) {
        if (!key.startsWith(scope)) continue;
        const raw = localStorage.getItem(key);
        if (!raw) continue;
        const pending = JSON.parse(raw);
        if (pending.time >= (entries.get(key)?.time || 0)) {
          entries.set(key, pending);
          write(key, pending);
        }
      }
    } catch { warning(); }
    return entries;
  }

  async function exchange(state, body = {}, closing = false) {
    const url = state.owner[0] === 'Ledger' ? new URL('api/suite-drafts', location.href) : '/api/suite-drafts';
    const payload = JSON.stringify({owner:state.owner, ...body});
    const reply = await fetch(url, {
      method:'POST', cache:'no-store', credentials:'same-origin', redirect:'error',
      headers:{'Content-Type':'application/json','X-Suite-Drafts':'1'}, body:payload,
      signal:AbortSignal.timeout(6500), keepalive:closing && new Blob([payload]).size < 60000
    });
    if (!reply.ok) throw Error('Draft backup unavailable');
    return reply.json();
  }
  function notice(state, text) {
    if (state !== current) return;
    if (!text) { state.message?.remove(); return; }
    const message = state.message ||= document.createElement('p');
    message.setAttribute('role','status');
    message.textContent = text;
    if (!message.isConnected) (document.querySelector('dialog[open]') || document.body).prepend(message);
  }
  async function flush(state, closing = false) {
    clearTimeout(state.timer);
    state.timer = null;
    if ((!closing && state.sending) || !state.pending.size) return;
    state.sending = true;
    let delay = 400;
    try {
      for (const [slot,entry] of [...state.pending]) {
        const result = await exchange(state,{slot,entry},closing);
        if (result.status.startsWith('Google Drive unavailable')) {
          notice(state,'Draft backed up locally. Retrying Google Drive.');
          delay = 60000;
          continue;
        }
        if (state.pending.get(slot) === entry) state.pending.delete(slot);
        notice(state,'');
      }
    } catch {
      notice(state,'Central draft backup unavailable. Keeping this browser copy and retrying.');
      delay = 15000;
    } finally {
      state.sending = false;
      if (state === current && state.pending.size && !closing)
        state.timer = setTimeout(()=>flush(state),delay);
    }
  }
  function save(state, key, entry) {
    entry.time = state.time = Math.max(Date.now(), (state.time || 0)+1);
    write(key, entry);
    state.pending.set(key.slice(state.scope.length),entry);
    if (!state.timer && !state.sending) state.timer = setTimeout(()=>flush(state),350);
    if (entry.deleted) flush(state);
  }
  async function reconcile(state) {
    const entries = await read(state.scope);
    let remote = {};
    try {
      const result = await exchange(state);
      remote = result.entries;
      if (result.status.startsWith('Google Drive unavailable'))
        notice(state,'Google Drive is unavailable. Using local drafts.');
    } catch { notice(state,'Central drafts unavailable. Using browser copies.'); }
    if (state !== current) return [];
    for (const [slot,entry] of Object.entries(remote)) {
      const key = state.scope + slot;
      if (!state.pending.has(slot) && entry.time > (entries.get(key)?.time || 0)) {
        write(key,entry);
        entries.set(key,entry);
      }
    }
    for (const [key,entry] of entries) {
      const slot = key.slice(state.scope.length);
      if (!state.pending.has(slot) && entry.time > (remote[slot]?.time || 0)) state.pending.set(slot,entry);
    }
    flush(state);
    return [...entries].filter(([,entry])=>!entry.deleted).sort((a,b)=>b[1].time-a[1].time);
  }

  // Only one visible editor may own a disk slot. Separate tabs get separate drafts.
  async function claim(key, state, fresh = false) {
    if (!navigator.locks) return current === state;
    return new Promise((resolve, reject) => {
      navigator.locks.request(key, {ifAvailable:true}, lock => {
        if (!lock || current !== state || (!fresh && state.saved)) return resolve(false);
        return new Promise(done => {
          state.release?.();
          state.release = done;
          state.key = key;
          resolve(true);
        });
      }).catch(reject);
    });
  }
  function safe(node) {
    if (!node.matches('textarea,select,input') || node.disabled || node.closest('[data-suite-recovery]') ||
        /^(password|hidden|file|button|submit|reset|image)$/.test(node.type)) return false;
    const names = [node.name,node.id,node.autocomplete,node.placeholder,node.getAttribute('aria-label'),
      node.labels?.[0]?.firstChild?.textContent].join(' ');
    return !/pass(word|phrase|code)|secret|token|one.time|api.?key|credential|cc-|card number|cvv|auth.?code|recovery code|private key|access key|username|routing number|bank account number/i.test(names);
  }
  function fields(root) {
    return [...root.querySelectorAll('input,textarea,select')].filter(safe);
  }
  function identity(node) {
    return [node.form?.id,node.name,node.id,node.type,node.getAttribute('aria-label'),
      /^(radio|checkbox)$/.test(node.type) ? node.value : ''].join('|');
  }
  function value(node) {
    if (node.multiple && node.options) return [...node.selectedOptions].map(o => o.value);
    return /^(radio|checkbox)$/.test(node.type) ? node.checked : node.value;
  }
  function capture(target) {
    const state = current;
    if (!state || state.restoring || !state.options.active()) return;
    const root = state.options.root();
    if (!root || (target && (!root.contains(target) || !safe(target)))) return;
    const context = state.options.context();
    if (!context) return;
    const nodes = fields(root);
    if (!nodes.length) return;
    const items = nodes.map(node => ({
      id:identity(node), value:value(node),
      label:node.getAttribute('aria-label') || node.name || node.labels?.[0]?.firstChild?.textContent?.slice(0,70) || node.id
    }));
    state.saved = true;
    save(state,state.key, {context, items, focus:nodes.indexOf(document.activeElement)});
  }
  function discard() {
    if (current?.saved && !current.restoring) {
      save(current,current.key, {deleted:true});
      current.saved = false;
    }
  }
  function recover(entry, state) {
    const box = document.createElement('details');
    box.dataset.suiteRecovery = '';
    box.open = true;
    const heading = document.createElement('summary');
    heading.textContent = 'Recovered draft — the original editor or record changed';
    const notes = document.createElement('textarea');
    notes.readOnly = true;
    notes.rows = 8;
    notes.value = entry.items.map(i => (i.label || i.id) + ' = ' + i.value).join('\n');
    const remove = document.createElement('button');
    remove.type = 'button';
    remove.textContent = 'Discard recovered draft';
    const key = state.key;
    remove.onclick = () => { save(state,key, {deleted:true}); box.remove(); };
    box.append(heading, notes, remove);
    (document.querySelector('dialog[open]') || document.body).prepend(box);
    state.box = box;
    state.saved = false;
    state.key = state.scope + unique();
  }
  function unique() {
    return Array.from(crypto.getRandomValues(new Uint32Array(4))).join('-');
  }
  function stop() {
    if (current) flush(current,true);
    current?.message?.remove();
    current?.box?.remove();
    current?.release?.();
    current = null;
  }
  async function start(owner, options) {
    const scope = prefix + JSON.stringify(owner) + ':';
    if (scope === current?.scope) return;
    stop();
    const state = current = {scope, owner, options, key:scope + unique(), saved:false, pending:new Map()};
    try {
      await claim(state.key, state, true);
      const entries = await reconcile(state);
      if (state !== current || state.saved || !options.active()) return;
      let previous;
      try { previous = sessionStorage.getItem(scope); } catch { warning(); }
      if (previous) entries.sort(([a],[b]) => Number(b === previous) - Number(a === previous));
      let entry;
      for (const [key, candidate] of entries) {
        if (await claim(key, state)) {
          if (current !== state || state.saved) return;
          state.key = key; entry = candidate; break;
        }
      }
      if (state !== current || state.saved || !options.active()) return;
      try { sessionStorage.setItem(scope, state.key); } catch { warning(); }
      if (!entry) return;
      state.time = entry.time;
      state.restoring = state.saved = true;
      try {
        if (!options.open(entry.context)) throw Error();
        const nodes = fields(options.root());
        if (nodes.length !== entry.items.length || nodes.some((node,i) => {
          const item = entry.items[i];
          return item.id !== identity(node) || (node.options &&
            ![item.value].flat().every(v => [...node.options].some(o => o.value === v)));
        })) throw Error();
        nodes.forEach((node,i) => {
          const v = entry.items[i].value;
          if (Array.isArray(v)) for (const o of node.options) o.selected = v.includes(o.value);
          else if (typeof v === 'boolean') node.checked = v;
          else node.value = v;
        });
        options.after?.(entry.context);
        nodes[entry.focus]?.focus({preventScroll:true});
      } catch { recover(entry, state); }
      finally { state.restoring = false; }
    } catch { warning(); }
  }
  for (const name of ['input','change']) document.addEventListener(name, e => {
    try { capture(e.target); } catch { warning(); }
  });
  window.addEventListener('pagehide', e => { if (!e.persisted) stop(); });
  document.addEventListener('visibilitychange', () => { if (document.hidden && current) flush(current,true); });
  window.addEventListener('online', () => { if (current) flush(current); });
  window.suiteDrafts = {start, stop, discard, save:() => capture()};
})();
