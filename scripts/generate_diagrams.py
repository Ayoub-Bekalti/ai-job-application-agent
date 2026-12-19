import json,html
from pathlib import Path
root=Path(__file__).resolve().parents[1]
def render(path,title,subtitle,rows):
    width=1120;height=105+len(rows)*104
    s=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">','<defs><marker id="arrow" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 Z" fill="#6a849d"/></marker></defs>','<rect width="100%" height="100%" rx="14" fill="#f3f6fb"/>',f'<text x="30" y="40" font-family="sans-serif" font-weight="bold" font-size="26" fill="#192b44">{html.escape(title)}</text>',f'<text x="30" y="68" font-family="sans-serif" font-size="15" fill="#526882">{html.escape(subtitle)}</text>']
    for i,(label,nodes,edges) in enumerate(rows):
        y=105+i*104; s.append(f'<text x="32" y="{y+14}" font-family="sans-serif" font-size="14" font-weight="bold" fill="#17816e">{html.escape(label)}</text>')
        size=(1044-(len(nodes)-1)*30)/len(nodes)
        coords={n:(32+k*(size+30),y+28) for k,n in enumerate(nodes)}
        for src,dst in edges:
            x1,y1=coords[src];x2,y2=coords[dst]
            s.append(f'<path d="M {x1+size} {y1+24} L {x2-4} {y2+24}" stroke="#6a849d" stroke-width="2" fill="none" marker-end="url(#arrow)"/>')
        for n,(x,yy) in coords.items():
            s.append(f'<rect x="{x}" y="{yy}" width="{size}" height="48" rx="8" fill="#fff" stroke="#92afc8"/><text x="{x+size/2}" y="{yy+29}" text-anchor="middle" font-family="sans-serif" font-size="13" fill="#192b44">{html.escape(n)}</text>')
    s.append('</svg>'); (root/path).write_text('\n'.join(s))
render(Path("docs/architecture.svg"),"CareerFlow | System architecture","Authenticated orchestration · grounded materials · operator-controlled delivery",[
 ("Discovery",["Official API / fixture","n8n schedules","FastAPI pipeline","PostgreSQL"],[("Official API / fixture","n8n schedules"),("n8n schedules","FastAPI pipeline"),("FastAPI pipeline","PostgreSQL")]),
 ("Preparation",["Candidate facts","Matching / Ollama","Letter + PDF","Review snapshot"],[("Candidate facts","Matching / Ollama"),("Matching / Ollama","Letter + PDF"),("Letter + PDF","Review snapshot")]),
 ("Delivery",["Human review","Approved record","Atomic send claim","Gmail OAuth"],[("Human review","Approved record"),("Approved record","Atomic send claim"),("Atomic send claim","Gmail OAuth")]),
 ("Operations",["Send status","Audit events","Dashboard","Follow-up queue"],[("Send status","Audit events"),("Audit events","Dashboard"),("Dashboard","Follow-up queue")])])
rows=[]
for path in sorted((root/"workflows").glob("*.json")):
    w=json.loads(path.read_text()); edges=[(n,e["node"]) for n,c in w["connections"].items() for e in c["main"][0]]
    rows.append((w["name"],[n["name"] for n in w["nodes"]],edges))
render(Path("docs/workflow-map.svg"),"CareerFlow | Workflow exports","Diagram generated directly from n8n JSON; not an editor screenshot",rows)
