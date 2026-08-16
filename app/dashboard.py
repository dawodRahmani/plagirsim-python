"""Server-rendered HTML dashboard (GET /view).

One page: add a document, run a check, and view indexed documents. It talks to the same
JSON API (POST /v1/documents, POST /v1/check). No template engine / external assets —
self-contained so it works offline.
"""

from html import escape


def render_dashboard(model: str, dim: int, count: int, documents) -> str:
    if documents:
        rows = "".join(
            f"<tr><td class='id'>{d.doc_id}</td><td class='num'>{d.chunks}</td>"
            f"<td class='sample' dir='rtl'>{escape(d.sample)}</td></tr>"
            for d in documents
        )
        next_id = max(d.doc_id for d in documents) + 1
    else:
        rows = "<tr><td colspan='3' class='empty'>No documents indexed yet.</td></tr>"
        next_id = 1

    return (
        _TEMPLATE
        .replace("__MODEL__", escape(model))
        .replace("__DIM__", str(dim))
        .replace("__COUNT__", str(count))
        .replace("__NEXTID__", str(next_id))
        .replace("__ROWS__", rows)
    )


_TEMPLATE = """<!doctype html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Plagiarism — Layer 2 Dashboard</title>
<style>
:root{--bg:#0f172a;--card:#1e293b;--muted:#94a3b8;--text:#e2e8f0;--accent:#38bdf8;--good:#22c55e;--line:#334155;}
*{box-sizing:border-box;}
body{margin:0;font-family:Tahoma,'Segoe UI',system-ui,sans-serif;background:var(--bg);color:var(--text);}
.wrap{max-width:1000px;margin:0 auto;padding:24px;}
h1{font-size:20px;margin:0 0 4px;}
.sub{color:var(--muted);font-size:13px;margin-bottom:20px;}
.cards{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-bottom:24px;}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;}
.card .k{color:var(--muted);font-size:12px;}
.card .v{font-size:22px;font-weight:700;margin-top:6px;word-break:break-all;}
.section{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;margin-bottom:20px;}
.section h2{font-size:15px;margin:0 0 12px;}
table{width:100%;border-collapse:collapse;font-size:13px;}
th,td{text-align:right;padding:8px;border-bottom:1px solid var(--line);vertical-align:top;}
th{color:var(--muted);font-weight:600;}
td.id,td.num{width:60px;color:var(--accent);}
td.sample{color:var(--muted);}
td.empty,.empty{text-align:center;color:var(--muted);}
textarea{width:100%;min-height:100px;background:#0b1220;border:1px solid var(--line);border-radius:8px;color:var(--text);padding:10px;font-family:inherit;font-size:14px;resize:vertical;}
.row{display:flex;gap:12px;align-items:center;margin-top:10px;flex-wrap:wrap;}
label{font-size:13px;color:var(--muted);}
input{background:#0b1220;border:1px solid var(--line);border-radius:8px;color:var(--text);padding:8px;font-family:inherit;}
input.small{width:90px;}
button{background:var(--accent);color:#04283a;border:0;border-radius:8px;padding:10px 20px;font-weight:700;cursor:pointer;font-family:inherit;}
button:hover{filter:brightness(1.1);}
.ok{color:var(--good);}
.match{border:1px solid var(--line);border-radius:10px;padding:12px;margin-top:12px;}
.match-head{font-weight:700;color:var(--good);margin-bottom:8px;font-size:14px;}
.passage{display:grid;grid-template-columns:1fr 1fr auto;gap:10px;padding:8px;border-top:1px solid var(--line);align-items:start;}
.col .lbl{font-size:11px;color:var(--muted);margin-bottom:4px;}
.passage .score{align-self:center;font-weight:700;color:var(--accent);white-space:nowrap;}
</style>
</head>
<body>
<div class="wrap">
  <h1>سیستم تشخیص سرقت ادبی — لایه معنایی</h1>
  <div class="sub">Layer 2 (semantic / paraphrase) dashboard</div>

  <div class="cards">
    <div class="card"><div class="k">Documents indexed</div><div class="v">__COUNT__</div></div>
    <div class="card"><div class="k">Model</div><div class="v" style="font-size:12px">__MODEL__</div></div>
    <div class="card"><div class="k">Vector dimension</div><div class="v">__DIM__</div></div>
  </div>

  <div class="section">
    <h2>➕ Add a document to the corpus</h2>
    <div class="row">
      <label>ID</label><input id="docid" class="small" type="number" value="__NEXTID__">
      <label>Lang</label><input id="doclang" class="small" type="text" value="da">
    </div>
    <textarea id="doctext" dir="rtl" placeholder="متن سند را اینجا وارد کنید..." style="margin-top:10px"></textarea>
    <div class="row">
      <button onclick="addDoc()">Add document</button>
      <span id="addstatus" class="empty"></span>
    </div>
  </div>

  <div class="section">
    <h2>🔍 Check a thesis</h2>
    <textarea id="q" dir="rtl" placeholder="متن پایان‌نامه را برای بررسی وارد کنید..."></textarea>
    <div class="row">
      <label>Threshold</label>
      <input id="th" class="small" type="number" value="0.85" step="0.01" min="0" max="1">
      <button onclick="runCheck()">Check</button>
      <span id="status" class="empty"></span>
    </div>
    <div id="results"></div>
  </div>

  <div class="section">
    <h2>📄 Indexed documents</h2>
    <table>
      <thead><tr><th>ID</th><th>Chunks</th><th>Sample text</th></tr></thead>
      <tbody>__ROWS__</tbody>
    </table>
  </div>
</div>

<script>
async function addDoc(){
  const id = parseInt(document.getElementById('docid').value);
  const lang = document.getElementById('doclang').value || 'da';
  const text = document.getElementById('doctext').value.trim();
  const status = document.getElementById('addstatus');
  if(!id || !text){ status.textContent = 'Need an ID and some text.'; return; }
  status.textContent = 'Saving…';
  try{
    const res = await fetch('/v1/documents', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({id, lang, text})});
    if(!res.ok){ status.textContent = 'Error ' + res.status + ' (auth on? add API key)'; return; }
    const data = await res.json();
    status.innerHTML = '<span class="ok">Saved doc #' + data.id + ' (' + data.chunks_indexed + ' chunks). Reloading…</span>';
    setTimeout(() => location.reload(), 800);
  }catch(e){ status.textContent = 'Failed: ' + e; }
}

async function runCheck(){
  const text = document.getElementById('q').value.trim();
  const threshold = parseFloat(document.getElementById('th').value) || 0.85;
  const status = document.getElementById('status');
  const results = document.getElementById('results');
  results.innerHTML = '';
  if(!text){ status.textContent = 'Enter some text first.'; return; }
  status.textContent = 'Checking…';
  try{
    const res = await fetch('/v1/check', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({text, threshold})});
    if(!res.ok){ status.textContent = 'Error ' + res.status + ' (auth on? add API key)'; return; }
    const data = await res.json();
    status.textContent = '';
    render(data);
  }catch(e){ status.textContent = 'Request failed: ' + e; }
}
function render(data){
  const el = document.getElementById('results');
  const matches = data.matches || [];
  if(!matches.length){ el.innerHTML = '<p class="empty">No matches above threshold.</p>'; return; }
  el.innerHTML = matches.map(m => `
    <div class="match">
      <div class="match-head">Source doc #${m.source_doc_id} — ${(m.score*100).toFixed(1)}%</div>
      ${(m.passages||[]).map(p => `
        <div class="passage">
          <div class="col"><div class="lbl">Submitted</div><div dir="rtl">${esc(p.query_text)}</div></div>
          <div class="col"><div class="lbl">Matched source</div><div dir="rtl">${esc(p.source_text)}</div></div>
          <div class="score">${(p.score*100).toFixed(1)}%</div>
        </div>`).join('')}
    </div>`).join('');
}
function esc(s){return (s||'').replace(/[&<>\"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;'}[c]));}
</script>
</body>
</html>
"""
