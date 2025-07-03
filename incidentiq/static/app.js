const report = document.querySelector('#report');
const error = document.querySelector('#error');
const status = document.querySelector('#status');
const download = document.querySelector('#download');
let current = null;
let activeRequest = 0;

function escapeHtml(value) {
  return String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function references(ids) {
  return ids.map(id => `<a href="#e-${encodeURIComponent(id)}">${escapeHtml(id)}</a>`).join(', ') || 'None';
}

function hypothesisCard(hypothesis) {
  const h = hypothesis;
  return `
    <div class="card">
      <span class="pill ${escapeHtml(h.status)}">${escapeHtml(h.status)}</span>
      <h2>${escapeHtml(h.name)}</h2>
      <p>${escapeHtml(h.rationale)}</p>
      <small>Evidence ${references(h.evidence_ids)} · Contrary evidence ${references(h.contradiction_ids)}</small>
      <p><strong>Next diagnostic</strong> ${escapeHtml(h.next_action)}</p>
    </div>`;
}

function timelineRow(event) {
  return `
    <tr id="e-${escapeHtml(event.id)}">
      <td>${escapeHtml(event.time)}</td>
      <td>${escapeHtml(event.service)}<br><small>${escapeHtml(event.kind)} · ${escapeHtml(event.id)}</small></td>
      <td>${escapeHtml(event.detail)} ${event.value === null ? '' : escapeHtml(event.value)}</td>
    </tr>`;
}

function show(result) {
  current = result;
  download.hidden = false;
  report.innerHTML = `
    <div class="card">
      <h2>${escapeHtml(result.title)}</h2>
      <small>${escapeHtml(result.service)} · ${escapeHtml(result.started_at)}</small>
      <p>${escapeHtml(result.assessment)}</p>
      <p><strong>Impact</strong> ${escapeHtml(result.impact.summary)} (${references(result.impact.evidence_ids)})</p>
      <p><strong>Recovery</strong> ${escapeHtml(result.recovery.summary)} (${references(result.recovery.evidence_ids)})</p>
    </div>
    <h2>Hypotheses</h2>
    ${result.hypotheses.map(hypothesisCard).join('')}
    <h2>Incident timeline</h2>
    <div class="card scroll">
      <table>
        <thead><tr><th>Time</th><th>Source</th><th>Details</th></tr></thead>
        <tbody>${result.timeline.map(timelineRow).join('')}</tbody>
      </table>
    </div>
    <details class="card">
      <summary>Diagnostic tool trace (${result.diagnostics.length})</summary>
      <pre>${escapeHtml(JSON.stringify(result.diagnostics, null, 2))}</pre>
    </details>
    <small>${result.limitations.map(escapeHtml).join(' ')}</small>`;
}

async function analyze(url, options) {
  const requestId = ++activeRequest;
  error.textContent = '';
  status.textContent = 'Analyzing incident…';
  report.replaceChildren();
  current = null;
  download.hidden = true;
  try {
    const response = await fetch(url, options);
    const result = await response.json();
    if (!response.ok) throw Error(result.error || 'Investigation failed');
    if (requestId === activeRequest) show(result);
  } catch (exception) {
    if (requestId === activeRequest) error.textContent = exception.message;
  } finally {
    if (requestId === activeRequest) status.textContent = '';
  }
}

async function loadScenarios() {
  try {
    const response = await fetch('/api/scenarios');
    if (!response.ok) throw Error('Could not load scenarios');
    const scenarios = await response.json();
    const nav = document.querySelector('#scenarios');
    for (const name of scenarios) {
      const button = document.createElement('button');
      button.textContent = name.replaceAll('_', ' ');
      button.onclick = () => analyze('/api/scenarios/' + encodeURIComponent(name));
      nav.append(button);
    }
    if (scenarios.length && activeRequest === 0) {
      analyze('/api/scenarios/' + encodeURIComponent(scenarios[0]));
    }
  } catch (exception) {
    error.textContent = exception.message;
  }
}

document.querySelector('#upload').onchange = async event => {
  const file = event.target.files[0];
  if (file) {
    await analyze('/api/investigate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: await file.text(),
    });
  }
  event.target.value = '';
};

download.onclick = () => {
  if (!current) return;
  const blob = new Blob([JSON.stringify(current, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = 'incident-report.json';
  link.click();
  URL.revokeObjectURL(url);
};

loadScenarios();
