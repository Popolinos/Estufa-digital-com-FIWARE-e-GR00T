"""Regenera as tabelas numéricas da campanha de 26 episódios, sem inferir dados ausentes."""
import csv
import math
from pathlib import Path
from statistics import median, NormalDist
ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'tabelas'
OUT.mkdir(exist_ok=True)
with (ROOT / 'dados/trials.csv').open(newline='', encoding='utf-8') as file:
    trials = [r for r in csv.DictReader(file) if r['eligible']=='True' and r['pilot']=='False' and r['collection_status']=='collected']
assert len(trials)==26
def subset(ex, cond=None):
    return [r for r in trials if r['experiment']==ex and (cond is None or r['condition']==cond)]
def wilson(k,n):
    z=NormalDist().inv_cdf(.975)
    p=k/n
    a=z*z/n
    center=(p+a/2)/(1+a)
    half=z*math.sqrt(p*(1-p)/n+a/(4*n))/(1+a)
    return max(0,center-half),min(1,center+half)
def percent(p):
    v=f'{100*p:.1f}'
    return v.removesuffix('.0').replace('.',',')
def count(rows, field):
    return sum(r[field]=='True' for r in rows),len(rows)
e3=subset('E03','loss')
e5=subset('E05')
e8=subset('E08','automatic')
outcomes=[
    ('E03, detecção', *count(e3,'detected')),
    ('E03, falso alarme', *count(subset('E03','normal'),'detected')),
    ('E05, coleta', *count(e5,'success')),
    ('E08, missão completa', *count(e8,'success')),
]
with (OUT/'resultados.csv').open('w',newline='',encoding='utf-8') as f, (OUT/'resultados.tex').open('w',encoding='utf-8') as tex:
    w=csv.writer(f);w.writerow(['desfecho','sucessos','n','taxa','wilson_low','wilson_high'])
    for label,k,n in outcomes:
        lo,hi=wilson(k,n)
        w.writerow([label,k,n,k/n,lo,hi])
        tex.write(f'{label} & {k}/{n} & {percent(k/n)}\\% & {percent(lo)}--{percent(hi)}\\%'+r'\\'+'\n')
def values(rows,field,factor=1):
    return [float(r[field])*factor for r in rows if r[field]]
def p95(xs):
    xs=sorted(xs); i=.95*(len(xs)-1); j=int(i)
    return xs[j]+(xs[min(j+1,len(xs)-1)]-xs[j])*(i-j)
def dec(x,n):return f'{x:.{n}f}'.replace('.',',')
latencies=[
    ('E03, falha ao alerta (s)', values(e3,'detection_s'),3),
    ('E05, ordem à coleta (s)', values(e5,'response_s'),2),
    ('Falha ao alerta (s)', values(e8,'detection_s'),3),
    ('Alerta à publicação (ms)',values(e8,'prescription_s',1000),3),
    ('Publicação à recepção (ms)',values(e8,'communication_s',1000),3),
    ('Publicação à coleta (s)',values(e8,'response_s'),2),
    ('Falha à coleta (s)',values(e8,'system_s'),2),
    ('Coleta à imagem (ms)',values(e8,'image_latency_s',1000),2),
    ('Falha à imagem (s)',[float(r['system_s'])+float(r['image_latency_s']) for r in e8 if r['system_s'] and r['image_latency_s']],2),
]
with (OUT/'latencias.csv').open('w',newline='',encoding='utf-8') as f, (OUT/'latencias.tex').open('w',encoding='utf-8') as tex:
    w=csv.writer(f);w.writerow(['intervalo','n','mediana','p95'])
    for i,(label,xs,nd) in enumerate(latencies):
        if i==0:tex.write(r'\multicolumn{4}{@{}l}{\textit{E03 e E05}}\\'+'\n')
        if i==2:tex.write(r'\midrule'+'\n'+r'\multicolumn{4}{@{}l}{\textit{E08}}\\'+'\n')
        m,p=median(xs),p95(xs)
        w.writerow([label,len(xs),m,p])
        tex.write(f'{label} & {len(xs)} & {dec(m,nd)} & {dec(p,nd)}'+r'\\'+'\n')
# Load macros before the tabularx environment; direct LaTeX \input inside
# tabularx can interfere with booktabs' noalign rules.
for file, macro in [('resultados.tex','estufaresultados'),('latencias.tex','estufalatencias')]:
    path=OUT/file
    rows=path.read_text(encoding='utf-8')
    path.write_text(chr(92)+'newcommand{'+chr(92)+macro+'}{%'+chr(10)+rows+'}'+chr(10),encoding='utf-8')
print('Tabelas regeneradas:',OUT)
