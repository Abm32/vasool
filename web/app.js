/* All customer-supplied strings are inserted as text, including JSON and file names. */
(() => {
  'use strict';

  const byId = id => document.getElementById(id);
  const state = { cases: [], selected: null, tab: 'inbox', runs: new Map() };
  const types = { audio: 'Voice note', image: 'Photo', csv: 'Bank statement', pdf: 'Document' };
  const languages = { en: 'English', ml: 'Malayalam', hi: 'Hindi', ta: 'Tamil' };
  const tones = { auto_allocate: 'green', matched: 'green', ambiguous: 'amber', ask_clarification: 'amber',
    needs_approval: 'blue', hold_by_rule: 'red', no_match: 'grey' };
  const rupees = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' });
  const clock = new Intl.DateTimeFormat('en-IN', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Kolkata' });
  const calendar = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'Asia/Kolkata' });
  const percent = value => Number.isFinite(value) ? value.toLocaleString('en-IN', { style: 'percent', maximumFractionDigits: 1 }) : '—';
  const words = key => String(key || '').replaceAll('_', ' ');
  const sender = msg => msg.from_name_as_saved || msg.from_phone || 'Unknown sender';
  const preview = msg => msg.text?.trim().split(/\r?\n/)[0] || msg.attachments?.map(a => types[a.type] || 'Attachment').join(' · ') || 'Empty message';

  function el(tag, classes, content) {
    const node = document.createElement(tag);
    if (classes) node.className = classes;
    if (content != null) node.textContent = content;
    return node;
  }

  function tag(label, tone = 'grey') {
    return el('span', 'badge ' + tone, label);
  }

  function timeOf(iso, format) {
    if (!iso) return '';
    // The server's timezone-less dates are the distributor's local time.
    const local = /^\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d+)?)?$/.test(iso);
    const date = new Date(local ? iso + '+05:30' : iso);
    return Number.isNaN(date.valueOf()) ? iso : format.format(date);
  }

  async function request(url, options) {
    const response = await fetch(url, options);
    if (!response.ok) {
      let detail = response.statusText;
      try {
        const body = await response.json();
        if (typeof body.detail === 'string') detail = body.detail;
      } catch { /* Non-JSON errors still carry their HTTP status. */ }
      const error = new Error([response.status, detail].filter(Boolean).join(' '));
      error.status = response.status;
      throw error;
    }
    return response;
  }

  function runFor(id) {
    if (!state.runs.has(id)) {
      state.runs.set(id, { status: 'idle', checked: false, events: [], result: null, source: null });
    }
    return state.runs.get(id);
  }

  function avatar(msg) {
    const name = msg.from_name_as_saved?.trim();
    const parts = name ? name.split(/\s+/).slice(0, 2).map(s => Array.from(s)[0]) : [];
    const initial = parts.join('').toLocaleUpperCase() || msg.from_phone?.slice(-2) || '?';
    const node = el('span', 'avatar', initial);
    node.setAttribute('aria-hidden', 'true');
    return node;
  }

  function renderCases() {
    const list = byId('case-list');
    const fragment = document.createDocumentFragment();
    for (const msg of state.cases) {
      const row = el('button', 'case-row');
      row.type = 'button';
      row.dataset.caseId = msg.case_id;
      row.setAttribute('aria-current', String(state.selected === msg.case_id));
      const body = el('span', 'case-main case-body');
      body.append(el('strong', 'case-name', sender(msg)), el('span', 'case-preview', preview(msg)));
      const time = el('time', 'case-time', timeOf(msg.received_at, clock));
      if (msg.received_at) time.dateTime = msg.received_at;
      row.append(avatar(msg), body, time);
      row.addEventListener('click', () => selectCase(msg));
      fragment.append(row);
    }
    if (!state.cases.length) fragment.append(el('p', 'empty-state', 'No messages yet.'));
    list.replaceChildren(fragment);
    const count = byId('case-count');
    if (count) count.textContent = state.cases.length;
  }

  function makeTable(headers, rows = []) {
    const wrap = el('div', 'table-scroll');
    wrap.tabIndex = 0;
    wrap.setAttribute('role', 'region');
    wrap.setAttribute('aria-label', headers.join(', '));
    const table = el('table');
    const head = table.createTHead().insertRow();
    for (const text of headers) {
      const th = el('th', '', text);
      th.scope = 'col';
      head.append(th);
    }
    const body = table.createTBody();
    for (const cells of rows) addRow(body, cells);
    wrap.append(table);
    return wrap;
  }

  function addRow(body, cells) {
    const row = body.insertRow();
    for (const value of cells) {
      const td = row.insertCell();
      if (value instanceof Node) td.append(value);
      else td.textContent = value ?? '—';
    }
  }

  // Read only the header and first five records; handle quoted commas, newlines and doubled quotes.
  function parsePreview(source) {
    const text = source.replace(/^\uFEFF/, '');
    const rows = [];
    let cells = [], field = '', quoted = false;
    for (let i = 0; i < text.length; i++) {
      const char = text[i];
      if (char === '"') {
        if (quoted && text[i + 1] === '"') { field += '"'; i++; }
        else quoted = !quoted;
      } else if (!quoted && char === ',') {
        cells.push(field);
        field = '';
      } else if (!quoted && (char === '\n' || char === '\r')) {
        if (char === '\r' && text[i + 1] === '\n') i++;
        cells.push(field);
        if (cells.some(Boolean)) rows.push(cells);
        if (rows.length === 6) return rows;
        cells = [];
        field = '';
      } else field += char;
    }
    if (cells.length || field) rows.push([...cells, field]);
    return rows;
  }

  function attachmentUrl(msg, file) {
    // FastAPI supplies a raw, local path. Encode the filename so #, ? and % remain part of it.
    const prefix = '/data/inbox/' + msg.case_id + '/';
    if (file.url && !file.url.startsWith(prefix)) return null;
    const parts = (file.url ? file.url.slice(prefix.length) : String(file.path || '')).split('/');
    if (!parts.every(p => p && p !== '.' && p !== '..' && !p.includes('\\'))) return null;
    return '/data/inbox/' + encodeURIComponent(msg.case_id) + '/' + parts.map(encodeURIComponent).join('/');
  }

  async function csvPreview(container, url) {
    try {
      const rows = parsePreview(await (await request(url)).text());
      container.replaceChildren(rows.length ? makeTable(rows[0], rows.slice(1)) : el('p', 'meta', 'The CSV is empty.'));
    } catch (error) {
      container.replaceChildren(el('p', 'error-text', 'Could not load CSV preview. ' + error.message));
    }
  }

  function attachment(msg, file) {
    const box = el('div', 'message-bubble incoming attachment');
    const caption = el('div', 'attachment-caption');
    caption.append(el('strong', '', types[file.type] || 'Attachment'), el('small', 'meta', file.path));
    box.append(caption);
    const url = attachmentUrl(msg, file);
    if (!url) {
      box.append(el('p', 'error-text', 'This attachment has an invalid address.'));
    } else if (file.type === 'audio' || file.type === 'image') {
      const media = el(file.type === 'audio' ? 'audio' : 'img');
      if (file.type === 'audio') {
        media.controls = true;
        media.preload = 'metadata';
        media.setAttribute('aria-label', 'Voice note from ' + sender(msg));
      } else media.alt = 'Photo from ' + sender(msg) + ' · ' + file.path;
      media.addEventListener('error', () => box.append(el('p', 'error-text', 'Could not load this ' + types[file.type].toLowerCase() + '.')), { once: true });
      media.src = url;
      box.append(media);
    } else if (file.type === 'csv') {
      const pane = el('div', 'csv-preview', 'Loading CSV preview…');
      box.append(pane);
      csvPreview(pane, url);
    } else {
      const link = el('a', 'file-link', 'Download attachment');
      link.href = url;
      link.download = file.path;
      box.append(link);
    }
    box.append(el('small', 'message-time', timeOf(msg.received_at, clock)));
    return box;
  }

  function renderConversation(msg) {
    const panel = byId('conversation');
    panel.scrollTop = 0;
    const head = el('header', 'panel-heading panel-head');
    const label = el('div', 'sender-heading');
    label.append(el('h2', '', sender(msg)),
      el('small', 'meta', ['WhatsApp', msg.from_name_as_saved && msg.from_phone].filter(Boolean).join(' · ')));
    head.append(avatar(msg), label, el('span', 'case-id', msg.case_id));
    const body = el('div', 'conversation-body');
    if (msg.received_at) body.append(el('div', 'message-date', timeOf(msg.received_at, calendar)));
    if (msg.text) {
      const bubble = el('div', 'message-bubble incoming');
      const text = el('p', 'message-text', msg.text);
      text.dir = 'auto';
      bubble.append(text, el('small', 'message-time', timeOf(msg.received_at, clock)));
      body.append(bubble);
    }
    for (const file of msg.attachments || []) body.append(attachment(msg, file));
    if (!msg.text && !msg.attachments?.length) body.append(el('p', 'meta', 'This message is empty.'));
    const controls = el('div', 'run-bar');
    const runButton = el('button', 'primary');
    runButton.id = 'run-agent';
    runButton.type = 'button';
    runButton.addEventListener('click', () => startRun(msg));
    const status = el('span', 'run-status meta');
    status.id = 'run-status';
    status.setAttribute('role', 'status');
    controls.append(status, runButton);
    const statement = el('section', 'statement-results');
    statement.id = 'statement-results';
    statement.hidden = true;
    const timeline = el('section', 'timeline');
    const timelineHead = el('div', 'timeline-heading section-head');
    const tally = el('span', 'meta');
    tally.id = 'sie-count';
    timelineHead.append(el('h3', '', 'Superlinked SIE trace'), tally);
    const events = el('div', 'trace-list');
    events.id = 'trace-list';
    timeline.append(timelineHead, events);
    panel.replaceChildren(head, body, controls, statement, timeline);
    renderRun(msg);
  }

  function evidenceNode(evidence) {
    const block = el('div', 'evidence-item');
    const titles = { voice: 'Transcript', photo: 'OCR', text: 'Message text', bank_csv: 'Bank statement' };
    const label = el('div', 'evidence-label');
    label.append(el('strong', '', titles[evidence.kind] || 'Evidence'));
    if (evidence.language) label.append(tag(languages[evidence.language] || evidence.language));
    block.append(label);
    if (evidence.text != null) {
      const quote = el('blockquote', 'quote', evidence.text || 'No text detected.');
      if (evidence.language) quote.lang = evidence.language;
      block.append(quote);
    } else if (evidence.rows != null) {
      const number = Array.isArray(evidence.rows) ? evidence.rows.length : evidence.rows;
      block.append(el('p', 'meta', number + ' credit rows · ' + (evidence.source || 'CSV')));
    }
    return block;
  }

  function traceNode(event) {
    const item = el('div', 'trace-event trace-entry');
    if (event.type === 'sie') {
      item.classList.add('trace-sie');
      const chip = el('div', 'sie-chip ' + (event.ok ? 'ok' : 'failed'));
      const op = el('strong', 'sie-op', (event.ok ? '' : 'Error · ') + event.op);
      chip.append(op, el('code', 'sie-model', event.model), el('span', 'sie-ms', event.ms + ' ms'));
      if (event.summary) chip.append(el('span', 'sie-summary', event.summary));
      item.append(chip);
    } else if (event.type === 'evidence') {
      item.classList.add('trace-evidence');
      for (const evidence of event.evidence || []) item.append(evidenceNode(evidence));
    } else if (event.type === 'tool') {
      item.classList.add('trace-tool');
      item.append(el('small', 'meta', 'Tool call'), el('code', 'tool-name', event.name),
        el('pre', 'tool-args', JSON.stringify(event.args, null, 1)));
    } else if (event.type === 'match') {
      const match = event.match || {};
      item.classList.add('trace-match');
      item.append(el('strong', '', 'Payer match '), tag(words(match.status), tones[match.status]));
      for (const candidate of match.candidates || []) {
        const row = el('div', 'candidate');
        const bar = el('progress', 'confidence');
        bar.max = 1;
        bar.value = Math.max(0, Math.min(1, candidate.score || 0));
        bar.setAttribute('aria-label', 'Confidence for ' + candidate.name);
        row.append(el('span', '', candidate.name || candidate.customer_id), bar, el('span', '', percent(candidate.score)));
        item.append(row);
      }
    } else if (event.type === 'rule') {
      item.classList.add('trace-rule');
      const rule = event.result || {};
      item.append(el('strong', '', event.name === 'order_policy' ? 'Order policy ' : 'Allocation rule '));
      const status = rule.status || (rule.release === false ? 'hold_by_rule' : 'release');
      item.append(tag(words(status), tones[status]));
      for (const reason of rule.reasons || []) item.append(el('p', 'rule-reason', reason));
      const full = el('details', 'rule-detail');
      full.append(el('summary', '', 'Rule output'), el('pre', '', JSON.stringify(rule, null, 2)));
      item.append(full);
    } else {
      item.classList.add(event.type === 'error' ? 'trace-error' : 'trace-step');
      item.textContent = event.text;
      if (event.type === 'error') item.setAttribute('role', 'alert');
    }
    return item;
  }

  function appendStatementRow(row) {
    const pane = byId('statement-results');
    if (pane.hidden) {
      pane.hidden = false;
      pane.append(el('h3', '', 'Bank credits'), makeTable(['Narration', 'Payer read', 'Matched customer', 'Confidence', 'Credit', 'Action']));
    }
    addRow(pane.querySelector('tbody'), [row.narration, row.payer_query, row.customer, percent(row.match?.confidence),
      Number.isFinite(row.amount) ? rupees.format(row.amount) : '—', tag(words(row.action), tones[row.action])]);
  }

  function appendTrace(event) {
    if (event.type === 'statement_row') {
      appendStatementRow(event.row);
      return;
    }
    byId('trace-list').append(traceNode(event));
  }

  function storedTrace(result) {
    const events = [];
    for (const call of result.sie_calls || []) events.push({ ...call, type: 'sie' });
    if (result.inputs?.length) events.push({ type: 'evidence', evidence: result.inputs });
    if (result.payer_match) events.push({ type: 'match', match: result.payer_match });
    for (const key of ['allocation', 'order_policy']) {
      if (result[key]) events.push({ type: 'rule', name: key, result: result[key] });
    }
    for (const row of result.rows || []) events.push({ type: 'statement_row', row });
    return events;
  }

  function updateControls(run) {
    const button = byId('run-agent');
    button.disabled = run.status === 'running' || run.status === 'loading';
    button.textContent = run.status === 'running' ? 'Running…' : run.result || run.status === 'error' ? 'Re-run' : 'Run agent';
    const labels = { running: 'Agent running', loading: 'Loading saved result…', idle: 'Ready to process',
      saved: 'Saved result', done: 'Run complete', error: 'Run needs attention' };
    byId('run-status').textContent = labels[run.status];
    const calls = run.result?.sie_calls?.length ?? run.events.filter(event => event.type === 'sie').length;
    byId('sie-count').textContent = calls + (calls === 1 ? ' call' : ' calls');
  }

  function renderRun(msg) {
    const run = runFor(msg.case_id);
    updateControls(run);
    const trace = byId('trace-list');
    const statement = byId('statement-results');
    trace.replaceChildren();
    statement.replaceChildren();
    statement.hidden = true;
    const events = run.events.length || !run.result ? run.events : storedTrace(run.result);
    if (!events.length) {
      trace.append(el('p', 'trace-placeholder', run.status === 'running' ? 'Waiting for the first event…'
        : run.status === 'loading' ? 'Reading saved trace…' : 'Run the agent to see model calls, evidence and rules.'));
    }
    for (const event of events) appendTrace(event);
    renderDecision(msg.case_id, run.result, run.status);
  }

  async function selectCase(msg) {
    const id = msg.case_id;
    if (id === state.selected) return;
    state.selected = id;
    byId('decision').scrollTop = 0;
    const run = runFor(id);
    const lookup = !run.checked && msg.has_result;
    if (lookup) run.status = 'loading';
    run.checked = true;
    for (const row of byId('case-list').querySelectorAll('[data-case-id]')) {
      row.setAttribute('aria-current', String(row.dataset.caseId === id));
    }
    renderConversation(msg);
    if (!lookup) return;
    try {
      run.result = await (await request('/api/results/' + encodeURIComponent(id))).json();
      run.status = 'saved';
    } catch (error) {
      run.status = error.status === 404 ? 'idle' : 'error';
      if (error.status !== 404) run.events.push({ type: 'error', text: 'Could not load saved result. ' + error.message });
    }
    if (state.selected === id) renderRun(msg);
  }

  function startRun(msg) {
    const id = msg.case_id;
    const run = runFor(id);
    if (run.source || run.status === 'loading') return;
    byId('decision').scrollTop = 0;
    run.result = null;
    run.events = [];
    run.status = 'running';
    renderRun(msg);

    function record(event) {
      run.events.push(event);
      if (state.selected !== id) return;
      const panel = byId('conversation');
      const following = panel.scrollHeight - panel.clientHeight - panel.scrollTop < 70;
      byId('trace-list').querySelector('.trace-placeholder')?.remove();
      appendTrace(event);
      updateControls(run);
      if (following && state.tab === 'inbox') panel.scrollTop = panel.scrollHeight;
    }

    function finish(error) {
      run.source?.close();
      run.source = null;
      if (error) record({ type: 'error', text: error });
      if (!run.result && !run.events.some(e => e.type === 'error')) record({ type: 'error', text: 'The agent finished without a result.' });
      run.status = run.events.some(e => e.type === 'error') ? 'error' : 'done';
      if (state.selected === id) {
        updateControls(run);
        if (!run.result) renderDecision(id, null, run.status);
      }
    }

    try {
      run.source = new EventSource('/api/run/' + encodeURIComponent(id));
    } catch (error) {
      finish(error.message);
      return;
    }
    run.source.onmessage = message => {
      try {
        const event = JSON.parse(message.data);
        if (event.type === 'result') {
          run.result = event.result;
          msg.has_result = true;
          if (state.selected === id) renderDecision(id, run.result);
        } else record(event);
      } catch (error) {
        finish('Could not read the agent event. ' + error.message);
      }
    };
    // A reconnect would invoke the server's run endpoint again and start a second agent.
    run.source.onerror = () => finish('Connection to the agent was interrupted. Refresh to check for a saved result.');
    run.source.addEventListener('done', () => finish());
  }

  function switchTab(tab) {
    state.tab = tab;
    const inbox = tab === 'inbox';
    byId('inbox').hidden = !inbox;
    byId('secondary').hidden = inbox;
    for (const button of byId('tabs').querySelectorAll('[data-tab]')) {
      if (button.dataset.tab === tab) button.setAttribute('aria-current', 'page');
      else button.removeAttribute('aria-current');
    }
    renderSecondary(tab);
  }

  function showError(node, message) {
    node.textContent = message || '';
    node.hidden = !message;
  }

  function report(message) {
    const panel = byId('global-error');
    panel.hidden = false;
    panel.append(el('p', '', message));
  }

  async function loadCases() {
    const cases = await (await request('/api/cases')).json();
    state.cases = cases.sort((a, b) => String(b.received_at || '').localeCompare(String(a.received_at || '')));
    renderCases();
  }

  function setupUpload() {
    const dialog = byId('upload-dialog');
    const form = byId('upload-form');
    const errorBox = byId('upload-error');
    const submit = form.querySelector('[type="submit"]');
    byId('new-message').addEventListener('click', () => {
      showError(errorBox, '');
      dialog.showModal();
      form.elements.phone.focus();
    });
    for (const button of dialog.querySelectorAll('[data-close-dialog]')) {
      button.addEventListener('click', () => { if (!submit.disabled) dialog.close(); });
    }
    dialog.addEventListener('cancel', e => { if (submit.disabled) e.preventDefault(); });
    form.addEventListener('submit', async e => {
      e.preventDefault();
      if (submit.disabled) return;
      const text = form.elements.text.value.trim();
      const files = Array.from(form.elements.files.files);
      if (!text && !files.length) {
        showError(errorBox, 'Enter a message or attach a file.');
        form.elements.text.focus();
        return;
      }
      const data = new FormData();
      data.append('phone', form.elements.phone.value.trim());
      data.append('text', text);
      for (const file of files) data.append('files', file, file.name);
      submit.disabled = true;
      submit.textContent = 'Adding…';
      showError(errorBox, '');
      try {
        const { case_id: id } = await (await request('/api/upload', { method: 'POST', body: data })).json();
        form.reset();
        dialog.close();
        // A successful POST has already stored the message, even if reading the list fails.
        try {
          await loadCases();
          const msg = state.cases.find(c => c.case_id === id);
          if (!msg) throw new Error('The new case is missing from the inbox.');
          switchTab('inbox');
          await selectCase(msg);
        } catch (error) {
          report('Message ' + id + ' was added. Refresh to load it. ' + error.message);
        }
      } catch (error) {
        showError(errorBox, 'Could not add message. ' + error.message);
      } finally {
        submit.disabled = false;
        submit.textContent = 'Add to inbox';
      }
    });
  }

  async function init() {
    for (const button of byId('tabs').querySelectorAll('[data-tab]')) {
      button.addEventListener('click', () => switchTab(button.dataset.tab));
    }
    setupUpload();
    request('/api/ledger').then(response => response.json()).then(ledger => {
      byId('company').textContent = ledger.company?.name || 'Company unavailable';
    }).catch(error => {
      byId('company').textContent = 'Company unavailable';
      report('Could not read company details. ' + error.message);
    });
    try {
      await loadCases();
      if (state.cases.length) {
        await selectCase(state.cases[0]);
      } else {
        byId('conversation').replaceChildren(el('h2', 'panel-head', 'Conversation'),
          el('p', 'empty-state', 'Add a message to start a case.'));
        renderDecision(null, null);
      }
    } catch (error) {
      byId('case-list').replaceChildren(el('p', 'error-message', 'Could not load messages. ' + error.message));
      byId('conversation').replaceChildren(el('h2', 'panel-head', 'Conversation'),
        el('p', 'empty-state', 'Refresh to load your inbox.'));
      renderDecision(null, null, 'error');
    }
  }

  document.addEventListener('DOMContentLoaded', init, { once: true });
})();

// The decision slip and book views consume the same JSON shown in Structured output.
const bookViews = (() => {
  const rupees = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" });
  const percentages = new Intl.NumberFormat("en-IN", { style: "percent", maximumFractionDigits: 1 });
  const languageNames = new Map(Object.entries({ en: "English", hi: "Hindi", ml: "Malayalam", ta: "Tamil" }));
  const actions = new Map([
    ["auto_allocate", ["Auto-allocate", "green"]],
    ["ask_clarification", ["Ask for clarification", "amber"]],
    ["needs_approval", ["Needs approval", "blue"]],
    ["hold_by_rule", ["Hold by rule", "red"]],
    ["no_match", ["No match", "grey"]],
    ["statement", ["Statement reviewed", "green"]],
  ]);
  const inFlight = new Set();
  let currentSlip;
  let secondaryRequest = 0;
  let secondaryTab;

  function el(tag, className = "", value) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (value !== undefined && value !== null) element.textContent = String(value);
    return element;
  }

  function btn(label, className, onClick) {
    const button = el("button", className, label);
    button.type = "button";
    button.addEventListener("click", onClick);
    return button;
  }

  function display(value) {
    if (value == null) return "—";
    return typeof value === "object" ? JSON.stringify(value) : String(value);
  }

  function money(value) {
    return value != null && Number.isFinite(Number(value)) ? rupees.format(value) : "—";
  }

  function percent(value) {
    return value != null && Number.isFinite(Number(value)) ? percentages.format(value) : "—";
  }

  function datetime(value) {
    const time = new Date(value);
    if (!value || Number.isNaN(time.valueOf())) return value || "—";
    return time.toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
  }

  async function readJSON(url, options) {
    const response = await fetch(url, { cache: "no-store", ...options });
    if (!response.ok) {
      const data = await response.json().catch(() => null);
      throw new Error(typeof data?.detail === "string" ? data.detail : `HTTP ${response.status}`);
    }
    return response.json();
  }

  function badge(label, tone) {
    return el("span", "badge " + tone, label);
  }

  function table(label, headings, rows) {
    const wrapper = el("div", "table-wrap");
    const grid = el("table", "data-table");
    grid.setAttribute("aria-label", label);
    const header = grid.createTHead().insertRow();
    for (const heading of headings) {
      const th = el("th", "", heading);
      th.scope = "col";
      header.append(th);
    }
    const body = grid.createTBody();
    for (const values of rows) {
      const tr = body.insertRow();
      for (const value of values) tr.insertCell().append(value instanceof Node ? value : display(value));
    }
    wrapper.append(grid);
    return wrapper;
  }

  function section(title) {
    const block = el("section", "decision-section");
    block.append(el("h3", "section-head", title));
    return block;
  }

  function reasons(items) {
    const list = el("ul", "reasons");
    for (const item of items || []) list.append(el("li", "", item));
    return list;
  }

  function matchBlock(result) {
    const match = result.payer_match;
    const block = section("Payer match");
    if (match.status === "matched") {
      const candidate = match.candidates?.find(c => c.customer_id === match.customer_id);
      const account = result.account?.customer_id === match.customer_id ? result.account : null;
      block.append(el("strong", "", candidate?.name || account?.name || match.customer_id));
      block.append(el("p", "meta", `${match.customer_id} · ${percent(match.confidence)} confidence`));
    } else {
      block.append(badge(match.status === "ambiguous" ? "Ambiguous" : "No match",
        match.status === "ambiguous" ? "amber" : "grey"));
      if (match.confidence != null) block.append(el("p", "meta", `Top candidate confidence · ${percent(match.confidence)}`));
    }
    return block;
  }

  function allocationBlock(allocation) {
    const block = section("Invoice allocations");
    const rows = (allocation.allocations || []).map(a => [
      a.invoice_id, el("span", "numeric", money(a.amount)),
      a.closes_invoice == null ? "—" : a.closes_invoice ? "Yes" : "No",
    ]);
    if (rows.length) block.append(table("Invoice allocations", ["Invoice", "Amount", "Closes?"], rows));
    else block.append(el("p", "", "No invoice allocated."));
    if (allocation.short_by > 0) block.append(el("p", "meta", "Short by " + money(allocation.short_by)));
    if (allocation.remainder > 0) block.append(el("p", "meta", "Unallocated amount · " + money(allocation.remainder)));
    return block;
  }

  function replyBlock(reply) {
    const block = section("Customer reply");
    const bubble = el("div", "reply-bubble outgoing");
    const lang = languageNames.get(reply.language) || reply.language;
    if (lang) bubble.append(el("small", "reply-language", lang));
    const message = el("p", "", reply.text);
    if (reply.language) message.lang = reply.language;
    message.dir = "auto";
    bubble.append(message);
    block.append(bubble);
    if (reply.english) {
      const gloss = el("div", "gloss");
      gloss.lang = "en";
      gloss.append(el("small", "meta", "English gloss"), el("p", "", reply.english));
      block.append(gloss);
    }
    const state = el("div", "reply-status");
    const verdict = reply.guard?.verdict || "Unknown";
    const guard = badge("Qwen3Guard: " + verdict, verdict === "Safe" ? "green" : "red");
    guard.title = reply.guard?.model || "Qwen3Guard";
    const send = new Map([["auto", "Auto"], ["after_approval", "After approval"], ["blocked", "Blocked"]]);
    state.append(guard, badge("Send: " + (send.get(reply.send) || "Unknown"),
      reply.send === "blocked" ? "red" : reply.send === "after_approval" ? "blue" : "grey"));
    block.append(state);
    return block;
  }

  function statementBlock(result) {
    const block = section("Bank credits");
    const grid = el("div", "summary-grid");
    for (const [action, count] of Object.entries(result.summary || {})) {
      const [label, tone] = actions.get(action) || [action, "grey"];
      const cell = el("div", "summary-cell");
      cell.append(el("strong", "numeric", count), badge(label, tone));
      grid.append(cell);
    }
    block.append(grid);
    return block;
  }

  function jsonBlock(result) {
    const details = el("details", "json-details");
    const json = JSON.stringify(result, null, 2);
    const summary = el("summary", "", "Structured output (JSON)");
    const code = el("pre", "", json);
    const status = el("span", "meta");
    status.setAttribute("role", "status");
    const button = btn("Copy JSON", "json-copy secondary", async () => {
      try {
        await navigator.clipboard.writeText(json);
        status.textContent = "Copied";
      } catch {
        const range = document.createRange();
        range.selectNodeContents(code);
        const selection = window.getSelection();
        selection.removeAllRanges();
        selection.addRange(range);
        status.textContent = "JSON selected. Use your copy shortcut.";
      }
    });
    details.append(summary, button, status, code);
    return details;
  }

  function sieFooter(result) {
    const footer = el("footer", "sie-footer");
    const calls = result.sie_calls || [];
    const models = [...new Set(calls.map(call => call.model).filter(Boolean))];
    footer.append(el("strong", "", `SIE calls this case: ${calls.length}`),
      el("span", "", " · models: "), el("code", "", models.join(", ") || "—"));
    return footer;
  }

  function approvalKey(slip, index) {
    return JSON.stringify([slip.caseId, index]);
  }

  async function submitReview(slip, index, decision) {
    const key = approvalKey(slip, index);
    if (inFlight.has(key)) return;
    inFlight.add(key);
    slip.error = "";
    paintQueue(slip);
    try {
      await readJSON("/api/approvals/" + encodeURIComponent(slip.caseId), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ item: index, decision, by: "Accounts" }),
      });
    } catch (error) {
      slip.error = "Could not confirm the decision. " + error.message;
    } finally {
      inFlight.delete(key);
      // Re-read the append-only audit log, including after a lost POST response.
      if (secondaryTab === "approvals") secondary("approvals");
      if (currentSlip?.caseId === slip.caseId && currentSlip.queue) await loadQueue(currentSlip);
    }
  }

  function paintQueue(slip) {
    const { queue } = slip;
    queue.replaceChildren(el("h3", "section-head", "Human approval"));
    slip.result.approvals.forEach((item, index) => {
      const row = el("div", "approval-item");
      row.append(el("strong", "", item.what));
      if (item.why) row.append(el("p", "meta", item.why));
      const record = slip.records?.get(index);
      if (record) {
        const approved = record.decision === "approve";
        row.append(el("span", "stamp " + (approved ? "green" : "red"),
          `${approved ? "Approved" : "Rejected"} · ${record.by || "Accounts"} · ${datetime(record.at)}`));
      } else {
        const controls = el("div", "approval-actions");
        for (const verb of ["approve", "reject"]) {
          const button = btn(verb === "approve" ? "Approve" : "Reject",
            verb === "approve" ? "btn-approve primary" : "btn-reject danger", () => submitReview(slip, index, verb));
          button.disabled = !slip.records || inFlight.has(approvalKey(slip, index));
          controls.append(button);
        }
        row.append(controls);
      }
      queue.append(row);
    });
    if (slip.error) {
      const error = el("p", "error-message", slip.error);
      error.setAttribute("role", "alert");
      queue.append(error, btn("Refresh approvals", "secondary", () => {
        slip.error = "";
        loadQueue(slip);
      }));
    }
  }

  async function loadQueue(slip) {
    const request = ++slip.request;
    slip.records = null;
    paintQueue(slip);
    try {
      const log = await readJSON("/api/approvals");
      if (currentSlip !== slip || request !== slip.request) return;
      slip.records = new Map(log.filter(r => r.case_id === slip.caseId &&
        // The server addresses an item by index; a later run may reuse it for another decision.
        (!slip.result.generated_at || !r.at || r.at >= slip.result.generated_at)
      ).map(r => [Number(r.item), r]));
    } catch (error) {
      if (currentSlip !== slip || request !== slip.request) return;
      slip.error = "Could not load approval history. " + error.message;
    }
    paintQueue(slip);
  }

  function decision(caseId, result, status) {
    const root = document.getElementById("decision");
    const slip = { caseId, result, request: 0 };
    currentSlip = slip;
    const head = el("header", "decision-head panel-head");
    head.append(el("h2", "", "Decision slip"));
    if (caseId) head.append(el("span", "meta", caseId));
    root.replaceChildren(head);
    if (!result) {
      const blank = el("div", "decision-empty empty-state");
      const labels = {
        running: ["Agent is working", "Follow the live trace as the evidence is read and matched."],
        loading: ["Loading decision", "Looking up the saved result for this case."],
        error: ["Decision unavailable", "Check the message pane for the error and retry."],
        idle: ["Awaiting a decision", caseId ? "Run the agent to review its decision and customer reply." : "Select a message to review its decision."],
      };
      const [title, copy] = Object.hasOwn(labels, status) ? labels[status] : labels.idle;
      blank.append(el("span", "empty-icon"), el("h3", "", title), el("p", "", copy));
      root.append(blank);
      return;
    }

    const body = el("div", "decision-body panel-body");
    const d = result.decision || {};
    const [label, tone] = actions.get(d.action) || [d.action || "Unknown action", "grey"];
    body.append(el("span", "action-badge badge " + tone, label));
    if (d.reasons?.length) body.append(reasons(d.reasons));
    if (result.kind === "bank_statement") body.append(statementBlock(result));
    if (result.payer_match) body.append(matchBlock(result));
    if (result.allocation) body.append(allocationBlock(result.allocation));
    if (d.promise_to_pay) {
      const block = section("Promise to pay");
      block.append(el("p", "", `${money(d.promise_to_pay.amount)} by ${d.promise_to_pay.by_date || "unspecified date"}`));
      body.append(block);
    }
    if (d.order_request) {
      const block = section("Order request");
      block.append(el("p", "", d.order_request));
      if (result.order_policy) block.append(badge(result.order_policy.release ? "May release" : "On hold",
        result.order_policy.release ? "green" : "red"));
      body.append(block);
    }
    if (result.reply) body.append(replyBlock(result.reply));
    if (result.approvals?.length) {
      slip.queue = el("section", "decision-section");
      body.append(slip.queue);
      loadQueue(slip);
    }
    body.append(jsonBlock(result), sieFooter(result));
    root.append(body);
  }

  function ledgerTable(data) {
    if (!data.customers.length) return el("p", "empty-state", "The ledger has no customers.");
    const rows = data.customers.map(c => {
      const identity = el("div", "customer-identity");
      identity.append(el("strong", "", c.name), el("small", "meta", c.customer_id));
      return [identity, c.city, languageNames.get(c.language) || c.language,
        el("span", "numeric", money(c.outstanding)), el("span", "numeric", money(c.credit_limit)),
        el("span", c.max_days_overdue > 60 ? "numeric overdue" : "numeric", c.max_days_overdue),
        c.open_invoices?.length ?? 0];
    });
    return table("Customer ledger", ["Customer", "City", "Language", "Outstanding", "Credit limit",
      "Max days overdue", "Open invoices"], rows);
  }

  function logTable(records) {
    if (!records.length) return el("p", "empty-state", "No approval decisions recorded yet.");
    const rows = records.slice().reverse().map(r => [datetime(r.at), r.case_id,
      Number.isInteger(r.item) ? r.item + 1 : r.item,
      badge(r.decision === "approve" ? "Approved" : r.decision === "reject" ? "Rejected" : display(r.decision),
        r.decision === "approve" ? "green" : r.decision === "reject" ? "red" : "grey"), r.by]);
    return table("Approval decisions", ["Recorded", "Case", "Item", "Decision", "By"], rows);
  }

  function metricLabel(key) {
    const s = key.replaceAll("_", " ");
    return s.charAt(0).toUpperCase() + s.slice(1);
  }

  function metricValue(key, value) {
    if (typeof value === "number" && /accuracy|_rate$|^recall|^precision|^f1$/.test(key)) return percent(value);
    return display(value);
  }

  function evalTable(data) {
    const block = el("div", "eval-metrics");
    if (!Object.keys(data).length) {
      block.append(el("p", "", "No evaluation report yet."), el("code", "", "run python -m eval.run_eval"));
      return block;
    }
    const meta = [];
    for (const [key, unit] of [["cases", "cases"], ["customers", "customers"], ["sie_calls", "SIE calls"]]) {
      if (data[key] != null) meta.push(data[key] + " " + unit);
    }
    if (meta.length) block.append(el("p", "meta", meta.join(" · ")));
    const methods = Object.entries(data.methods || {});
    if (methods.length) {
      const metrics = [...new Set(methods.flatMap(([, obj]) => Object.keys(obj || {})))];
      block.append(table("Method comparison", ["Method", ...metrics.map(metricLabel)],
        methods.map(([method, values]) => [method, ...metrics.map(key => metricValue(key, values?.[key]))])));
    } else {
      block.append(table("Evaluation metrics", ["Metric", "Value"],
        Object.entries(data).map(([k, v]) => [metricLabel(k), metricValue(k, v)])));
    }
    return block;
  }

  async function secondary(tab) {
    secondaryTab = tab;
    const request = ++secondaryRequest;
    const pages = new Map([
      ["ledger", ["Customer ledger", ledgerTable]],
      ["approvals", ["Approvals log", logTable]],
      ["eval", ["Evaluation", evalTable]],
    ]);
    if (!pages.has(tab)) return;
    const [title, render] = pages.get(tab);
    const root = document.getElementById("secondary");
    const header = el("header", "secondary-head");
    header.append(el("h1", "", title));
    const body = el("div", "secondary-body");
    body.append(el("p", "meta", "Loading…"));
    root.replaceChildren(header, body);
    try {
      const data = await readJSON("/api/" + tab);
      if (request === secondaryRequest) body.replaceChildren(render(data));
    } catch (error) {
      if (request !== secondaryRequest) return;
      const notice = el("p", "error-message", "Could not load " + title.toLowerCase() + ". " + error.message);
      notice.setAttribute("role", "alert");
      body.replaceChildren(notice, btn("Try again", "secondary", () => secondary(tab)));
    }
  }
  return { decision, secondary };
})();

function renderDecision(caseId, result, status = "idle") {
  bookViews.decision(caseId, result, status);
}

function renderSecondary(tab) {
  return bookViews.secondary(tab);
}
