"""Local incident review UI. No external dependencies."""
import argparse
import html
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from .investigate import investigate
from .models import Incident, InputError

SCENARIOS = Path(__file__).resolve().parents[1] / 'scenarios'
PAGE = '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>IncidentIQ</title><style>
*{box-sizing:border-box}body{font:15px system-ui;color:#17262e;background:#f4f6f7;margin:0}main{max-width:1080px;margin:40px auto;padding:24px}header{border-bottom:1px solid #d5dce0;padding-bottom:18px}h1{font-size:30px;margin:0;color:#153342}h2{font-size:18px}button,label.button{background:#155a76;color:white;border:0;padding:11px 15px;border-radius:6px;cursor:pointer;font:inherit;display:inline-block}button:hover,label.button:hover{background:#0d4056}nav{display:flex;flex-wrap:wrap;gap:8px;margin:20px 0}.card{background:white;border:1px solid #dce5e9;padding:18px;margin:12px 0;border-radius:8px}.pill{display:inline-block;padding:3px 8px;border-radius:12px;background:#dfe9eb;font-size:12px}.supported{background:#d3eddf;color:#16543b}.contradicted{background:#fce5de;color:#87341f}a{color:#155a76}table{width:100%;border-collapse:collapse;text-align:left}td,th{padding:10px;border-bottom:1px solid #dce5e9;vertical-align:top}th{background:#f0f4f6}#error{color:#9e2525}.scroll{overflow:auto}small{color:#49616d}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style><main><header><h1>IncidentIQ</h1><p>Investigate incident telemetry and review hypotheses against source evidence.</p></header><nav id="scenarios"></nav><label class="button">Upload incident JSON<input type="file" accept="application/json,.json" hidden id="upload"></label> <button id="download" hidden>Download report</button><p id="error" role="alert"></p><section id="report" aria-live="polite"></section></main><script>
const report=document.querySelector('#report'), error=document.querySelector('#error'); let current=null;
const esc=v=>String(v ?? '').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
const refs=ids=>ids.map(id=>`<a href="#e-${encodeURIComponent(id)}">${esc(id)}</a>`).join(', ') || 'None';
function show(r){current=r;document.querySelector('#download').hidden=false;report.innerHTML=`<div class="card"><h2>${esc(r.title)}</h2><small>${esc(r.service)} · ${esc(r.started_at)}</small><p>${esc(r.assessment)}</p><p><strong>Impact</strong> ${esc(r.impact.summary)} (${refs(r.impact.evidence_ids)})</p><p><strong>Recovery</strong> ${esc(r.recovery.summary)} (${refs(r.recovery.evidence_ids)})</p></div><h2>Hypotheses</h2>${r.hypotheses.map(h=>`<div class="card"><span class="pill ${esc(h.status)}">${esc(h.status)}</span><h2>${esc(h.name)}</h2><p>${esc(h.rationale)}</p><small>Evidence ${refs(h.evidence_ids)} · Contrary evidence ${refs(h.contradiction_ids)}</small><p><strong>Next diagnostic</strong> ${esc(h.next_action)}</p></div>`).join('')}<h2>Incident timeline</h2><div class="card scroll"><table><thead><tr><th>Time</th><th>Source</th><th>Details</th></tr></thead><tbody>${r.timeline.map(e=>`<tr id="e-${encodeURIComponent(e.id)}"><td>${esc(e.time)}</td><td>${esc(e.service)}<br><small>${esc(e.kind)} · ${esc(e.id)}</small></td><td>${esc(e.detail)} ${e.value===null?'':esc(e.value)}</td></tr>`).join('')}</tbody></table></div><details class="card"><summary>Diagnostic tool trace (${r.diagnostics.length})</summary><pre>${esc(JSON.stringify(r.diagnostics,null,2))}</pre></details><small>${r.limitations.map(esc).join(' ')}</small>`;}
async function analyze(url, options){error.textContent='';try{const response=await fetch(url,options),data=await response.json();if(!response.ok)throw Error(data.error);show(data)}catch(e){error.textContent=e.message;}}
fetch('/api/scenarios').then(r=>r.json()).then(list=>{for(const item of list){const b=document.createElement('button');b.textContent=item.replaceAll('_',' ');b.onclick=()=>analyze('/api/scenarios/'+encodeURIComponent(item));document.querySelector('#scenarios').append(b)}if(list.length)analyze('/api/scenarios/'+encodeURIComponent(list[0]));});
document.querySelector('#upload').onchange=async e=>{const f=e.target.files[0];if(f)await analyze('/api/investigate',{method:'POST',headers:{'Content-Type':'application/json'},body:await f.text()});e.target.value=''};
document.querySelector('#download').onclick=()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(current,null,2)],{type:'application/json'}));const link=document.createElement('a');link.href=url;link.download='incident-report.json';link.click();URL.revokeObjectURL(url)};
</script></html>'''


class Handler(BaseHTTPRequestHandler):
    def respond(self, code, payload, content_type='application/json; charset=utf-8'):
        body = (json.dumps(payload) if content_type.startswith('application/json') else payload).encode()
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == '/':
            self.respond(200, PAGE, 'text/html; charset=utf-8')
        elif path == '/api/scenarios':
            self.respond(200, sorted(p.stem for p in SCENARIOS.glob('*.json')))
        elif path.startswith('/api/scenarios/'):
            name = path.split('/')[-1]
            matches = [p for p in SCENARIOS.glob('*.json') if p.stem == name]
            if not matches:
                self.respond(404, {'error': 'Scenario not found'})
                return
            self.respond(200, investigate(Incident.load(matches[0])))
        else:
            self.respond(404, {'error': 'Not found'})

    def do_POST(self):
        if urlparse(self.path).path != '/api/investigate':
            self.respond(404, {'error': 'Not found'})
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 2_000_000:
                self.respond(413, {'error': 'Upload must be smaller than 2 MB'})
                return
            payload = json.loads(self.rfile.read(length))
            self.respond(200, investigate(Incident.parse(payload)))
        except (InputError, ValueError, UnicodeError) as exc:
            self.respond(400, {'error': str(exc)})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Run the local IncidentIQ UI')
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=8000)
    args = parser.parse_args()
    print(f'IncidentIQ listening on http://{args.host}:{args.port}', flush=True)
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()
