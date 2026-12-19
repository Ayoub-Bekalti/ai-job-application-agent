"""Capture the repository's exact workflow graph (documentation viewer, not n8n UI)."""
from pathlib import Path
from html import escape
import json, os
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1]
sections=[]
for path in sorted((root/'workflows').glob('*.json')):
    w=json.loads(path.read_text()); nodes=w['nodes']
    minx=min(n['position'][0] for n in nodes); miny=min(n['position'][1] for n in nodes)
    pos={n['name']:((n['position'][0]-minx)*1.12+20,(n['position'][1]-miny)*1.12+20) for n in nodes}
    width=max(x for x,y in pos.values())+230; height=max(y for x,y in pos.values())+110
    edges=[]; shapes=[]
    for src, types in w.get('connections',{}).items():
        x,y=pos[src]
        for typ, outputs in types.items():
            for i,out in enumerate(outputs):
                for target in out:
                    tx,ty=pos[target['node']]; sx=x+180; sy=y+41; ex=tx; ey=ty+41
                    mid=(sx+ex)/2; edges.append(f'<path d="M {sx} {sy} C {mid} {sy} {mid} {ey} {ex} {ey}" stroke="#65dbc9" stroke-width="2" fill="none" marker-end="url(#arrow)"/>')
    for n in nodes:
        x,y=pos[n['name']]; typ=n['type'].split('.')[-1]
        label=n['name']; words=label.split(); parts=[''];
        for word in words:
            if len(parts[-1])+len(word)>21: parts.append(word)
            else: parts[-1]=(' '.join([parts[-1],word])).strip()
        lines=''.join(f'<text x="{x+12}" y="{y+41+16*i}" font-size="13" font-weight="600" fill="#e9f2fe">{escape(line)}</text>' for i,line in enumerate(parts[:3]))
        shapes.append(f'<rect x="{x}" y="{y}" width="180" height="84" rx="9" fill="#243b52" stroke="#7491a5"/><text x="{x+12}" y="{y+19}" font-size="11" fill="#8ab5c7">{escape(typ)}</text>{lines}')
    sections.append(f'<article><h2>{escape(w["name"])}</h2><p>{escape(path.name)} · {len(nodes)} nodes</p><svg viewBox="0 0 {width} {height}" role="img"><defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10z" fill="#65dbc9"/></marker></defs>{"".join(edges+shapes)}</svg></article>')
markup='''<!doctype html><meta charset="utf-8"><style>body{background:#101b2c;color:#e8effb;font:16px system-ui;margin:0;padding:40px}h1{font-size:34px;margin:6px 0}p{color:#93b2cd}article{background:#1b2b41;border:1px solid #435774;border-radius:12px;padding:17px 24px;margin:18px 0}h2{font-size:20px;margin:0}svg{width:100%;max-height:300px}header{color:#6be0c9;letter-spacing:2px}</style>'''+f'<header>{escape(root.name.upper())}</header><h1>Importable workflow topology</h1><p>Rendered from the exact workflow positions and connections · documentation viewer, not the n8n editor</p>'+''.join(sections)
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH') or None,args=['--no-sandbox','--disable-dev-shm-usage','--disable-gpu']); page=b.new_page(viewport={'width':1140,'height':920},device_scale_factor=1); page.set_content(markup); page.screenshot(path=str(root/'docs'/'workflow-topology.png'),full_page=True); b.close()
