"""Incremental, dependency-free reports from finalized episode files.

Raw data are never edited. A status.json is the collection commit marker.
The campaign's in-memory cache reads each finalized trace once; standalone
refresh reconstructs reports from the existing raw episodes (including v1).
"""
from __future__ import annotations
import argparse,csv,html,io,json,os,re,tempfile,time
from collections import Counter,defaultdict
from pathlib import Path
from .analyze import derive,event,events,jsonl,number,quantile,rows,stats,summaries,sync_metrics,wilson
from .horizon import planned as horizon_plan,rollup as horizon_rollup

LABELS={'E01':'Comunicação MQTT','E02':'Sincronização','E03':'Detecção de falhas','E04':'Inspeção','E05':'Coleta com GR00T','E06':'Controle determinístico','E07':'Robustez VLA','E08':'Manutenção autônoma','E09':'Resiliência','E10':'Horizonte de ação — banana'}
CONDITIONS={'normal':'Normal','loss':'Perda','disabled':'Desabilitada','fixed':'Nominal','shifted':'Deslocada','automatic':'Automática','horizon_1':'H=1','horizon_3':'H=3','horizon_8':'H=8'}
FRUITS={'apple':'Maçã','banana':'Banana','eggplant':'Berinjela'}

def atomic(path,content):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix='.'+path.name+'.',dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8',newline='') as f:f.write(content)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def csv_atomic(path,records,common=()):
    fields=list(common)+sorted({k for r in records for k in r}-set(common))
    buf=io.StringIO(newline='');w=csv.DictWriter(buf,fieldnames=fields);w.writeheader();w.writerows(records)
    atomic(path,buf.getvalue())

def finalized_record(folder,s,review):
    d=folder.parent/s['trial_rel']
    base={k:s.get(k) for k in ('trial_id','experiment','condition','fruit','position','seed','pair_id','pilot')}
    base.update(horizon_plan(s))
    status_path=d/'status.json'
    if not status_path.exists():return dict(base,collection_status='pending',eligible=False,status='not_run'),[]
    try:
        status=json.loads(status_path.read_text())
        col=status.get('status','incomplete')
        base['elapsed_wall_s']=status.get('elapsed_wall_s')
        if col!='collected' or status.get('returncode')!=0:
            return dict(base,collection_status='incomplete',eligible=False,status='incomplete_collection',reason='status.json: coleta incompleta'),[]
        if s['experiment']=='E01':
            metrics=[]
            for p in ('P0','P1','P2'):
                msg=[r for r in rows(d/'messages.csv') if r['profile']==p]
                vals=[(int(r['received_ns'])-int(r['sent_ns']))/1e6 for r in msg if int(r['within_window'])>0]
                if msg:
                    k,n=len(vals),len(msg);lo,hi=wilson(k,n)
                    metrics += [dict(experiment='E01',condition=p,metric='unique_delivery',n=n,successes=k,rate=k/n,ci_low=lo,ci_high=hi),
                                dict(experiment='E01',condition=p,metric='delivery_ms',**stats(vals))]
                co=[number(r['latency_ns'])/1e6 for r in rows(d/'connections.csv') if r['profile']==p and number(r['latency_ns']) is not None]
                if co:metrics.append(dict(experiment='E01',condition=p,metric='connection_ms',**stats(co)))
            return dict(base,collection_status='collected',eligible=False,status='benchmark',reason='Métricas por mensagem e perfil em metrics.csv'),metrics
        ev=sorted([e for p in d.glob('events_*.jsonl') for e in jsonl(p)],key=lambda e:e['monotonic_ns'])
        r=derive(s,ev,review)
        if s['experiment']=='E02' and r.get('eligible'):
            values,match=sync_metrics(ev,s['trial_id'])
            if values:
                for k in ('age_s','position_error_m','yaw_error_deg'):r[k]=quantile([x[k] for x in values],.95)
            if match:r['concordance']=sum(x['concordant'] for x in match)/len(match)
        return dict(r,collection_status='collected',elapsed_wall_s=base.get('elapsed_wall_s')),[]
    except Exception as exc:
        return dict(base,collection_status='collected',eligible=False,status='analysis_error',reason=str(exc)),[]

def esc(v):return html.escape(str('—' if v is None or v=='' else v))
def label(r):return ' / '.join(str(x) for x in (CONDITIONS.get(r.get('condition'),r.get('condition')),FRUITS.get(r.get('fruit'),r.get('fruit'))) if x)
def fmt(v,rate=False):
    return '—' if v is None or v=='' else (f'{100*v:.1f}%' if rate else f'{v:.3f}' if isinstance(v,float) else str(v))
def bar(v,color='var(--accent)'):
    return '<span class="track"><span style="width:%.2f%%;background:%s"></span></span>'%(max(0,min(100,100*v)),color)

class LiveReport:
    def __init__(self,folder):
        self.folder=Path(folder);self.plan=json.loads((self.folder/'plan.json').read_text());self.cache={}
    def update(self):
        folder=self.folder;out=folder/'partial'
        review={r['trial_id']:r.get('legible','') for r in rows(folder/'image_review.csv')}
        records=[];extra=[]
        for s in self.plan:
            tid=s['trial_id'];key=(tid,review.get(tid))
            if key not in self.cache:
                r,m=finalized_record(folder,s,review)
                if r['collection_status']!='pending':self.cache[key]=(r,m)
            else:r,m=self.cache[key]
            records.append(r);extra.extend(m)
        metrics=summaries(records)+extra
        progress=[]
        for ex in sorted({s['experiment'] for s in self.plan}):
            g=[r for r in records if r['experiment']==ex];c=Counter(r['collection_status'] for r in g)
            progress.append(dict(experiment=ex,planned=len(g),collected=c['collected'],incomplete=c['incomplete'],pending=c['pending'],
                                 eligible=sum(bool(r.get('eligible')) for r in g),evaluated=sum(r.get('eligible') and r.get('success') is not None for r in g),
                                 successes=sum(r.get('eligible') and r.get('success') is True for r in g),
                                 measured_wall_s=sum(r['elapsed_wall_s'] for r in g if r.get('elapsed_wall_s') is not None),
                                 wall_time_n=sum(r.get('elapsed_wall_s') is not None for r in g)))
        csv_atomic(out/'trials.csv',records,('experiment','condition','fruit','trial_id','collection_status','status','eligible','success'))
        csv_atomic(out/'metrics.csv',metrics,('experiment','condition','fruit','metric','n','successes','rate','ci_low','ci_high','median','p95'))
        csv_atomic(out/'progress.csv',progress)
        for ex in sorted({s['experiment'] for s in self.plan}):
            csv_atomic(out/(ex+'_trials.csv'),[r for r in records if r['experiment']==ex],('experiment','condition','fruit','trial_id','collection_status','status','eligible','success'))
            csv_atomic(out/(ex+'_metrics.csv'),[r for r in metrics if r['experiment']==ex],('experiment','condition','fruit','metric','n','successes','rate','ci_low','ci_high','median','p95'))
        if any(r['experiment']=='E10' for r in records):csv_atomic(out/'E10_resumo.csv',horizon_rollup(records))
        atomic(out/'index.html',dashboard(folder.name,progress,metrics,records,bool(any(s.get('pilot') for s in self.plan))))
        return progress

def dashboard(name,progress,metrics,records,pilot):
    total=sum(p['planned'] for p in progress);done=sum(p['collected']+p['incomplete'] for p in progress)
    content=[f'<h1>Campanha {esc(name)}</h1><p>{"Piloto — não usar como amostra final. " if pilot else ""}Parcial: {done}/{total} episódios encerrados. Atualizado em {esc(time.strftime("%Y-%m-%d %H:%M:%S %z"))}. Dados pendentes não contam como falhas.</p>',
             '<nav><a href="trials.csv">Tentativas CSV</a> · <a href="metrics.csv">Métricas CSV</a> · <a href="progress.csv">Progresso CSV</a></nav>']
    for p in progress:
        ex=p['experiment'];wall=f'{p["measured_wall_s"]/60:.1f} min em {p["wall_time_n"]} episódios' if p['wall_time_n'] else 'não registrado (campanha anterior ou ainda pendente)';content.append(f'<section><h2>{ex} — {esc(LABELS.get(ex,ex))}</h2><p>{p["collected"]} coletados · {p["incomplete"]} incompletos · {p["pending"]} pendentes · {p["eligible"]} elegíveis</p><p>Tempo de execução: {esc(wall)}.</p>{bar((p["collected"]+p["incomplete"])/p["planned"])}<p><a href="{ex}_trials.csv">Tentativas CSV</a> · <a href="{ex}_metrics.csv">Métricas CSV</a></p>')
        if ex=='E10':
            content.append('<h3>Progresso por horizonte</h3><p><a href="E10_resumo.csv">Resumo CSV por horizonte</a></p><table><thead><tr><th>Horizonte</th><th>Planejadas</th><th>Avaliáveis</th><th>Sucessos</th><th>Falhas</th><th>Pendentes</th><th>Incompletas / inválidas</th><th>Taxa</th></tr></thead><tbody>')
            for hr in horizon_rollup(records):
                content.append(f'<tr><td>{hr["n_action_steps"]}</td><td>{hr["planned"]}</td><td>{hr["eligible"]}</td><td>{hr["successes"]}</td><td>{hr["failures"]}</td><td>{hr["pending"]}</td><td>{hr["incomplete"]+hr["invalid"]}</td><td>{fmt(hr["rate"],True)}</td></tr>')
            content.append('</tbody></table>')
        g=[r for r in metrics if r['experiment']==ex]
        rates=[r for r in g if r.get('rate') is not None and r.get('n')]
        if rates:
            content.append('<h3>Proporções observadas · IC95% de Wilson</h3><table><thead><tr><th>Indicador / condição</th><th>Contagem</th><th>Proporção</th><th>IC95%</th></tr></thead><tbody>')
            for r in rates:
                content.append(f'<tr><td>{esc(r["metric"])} · {esc(label(r))}</td><td>{esc(r.get("successes"))}/{esc(r["n"])}</td><td>{fmt(r["rate"],True)} {bar(r["rate"])}</td><td>{fmt(r.get("ci_low"),True)} – {fmt(r.get("ci_high"),True)}</td></tr>')
            content.append('</tbody></table>')
        scores=[r for r in g if r.get('score') is not None]
        for r in scores:content.append(f'<p>{esc(r["metric"])}: {fmt(r["score"])} (n={r["n"]}, TP={r.get("tp")}, FP={r.get("fp")}, FN={r.get("fn")}, TN={r.get("tn")})</p>')
        timed=[r for r in g if r.get('median') is not None]
        if timed:
            content.append('<h3>Tempos e métricas numéricas (unidade no nome)</h3><table><thead><tr><th>Indicador / condição</th><th>n</th><th>Mediana</th><th>p95 descritivo</th><th>IQR</th></tr></thead><tbody>')
            for r in timed:
                content.append(f'<tr><td>{esc(r["metric"])} · {esc(label(r))}</td><td>{esc(r["n"])}</td><td>{fmt(r["median"])}</td><td>{fmt(r.get("p95"))}</td><td>{fmt(r.get("iqr"))}</td></tr>')
            content.append('</tbody></table>')
        trials=[r for r in records if r['experiment']==ex and r['collection_status']!='pending']
        if trials:
            content.append('<details><summary>Tentativas encerradas</summary><table><thead><tr><th>ID</th><th>Condição</th><th>Estado</th><th>Sucesso</th><th>Motivo</th></tr></thead><tbody>')
            for r in trials:
                status='Sim' if r.get('success') is True else 'Não' if r.get('success') is False else '—'
                content.append(f'<tr><td><code>{esc(r["trial_id"])}</code></td><td>{esc(label(r))}</td><td>{esc(r["status"])}</td><td>{status}</td><td>{esc(r.get("reason"))}</td></tr>')
            content.append('</tbody></table></details>')
        content.append('</section>')
    return '''<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="30"><title>Resultados parciais da estufa</title><style>
:root{--accent:#247b69;--ink:#203731;--line:#d4dfdb}*{box-sizing:border-box}body{font:15px/1.5 system-ui,sans-serif;color:var(--ink);background:#f3f6f5;margin:0;padding:24px}main{max-width:1080px;margin:auto}section{background:white;border:1px solid var(--line);border-radius:12px;padding:20px;margin:18px 0;overflow:auto}h1,h2,h3{line-height:1.25}h1{font-size:27px}h2{font-size:21px}h3{font-size:16px}a{color:#146554}table{width:100%;border-collapse:collapse;text-align:left;margin:10px 0 24px}td,th{border-bottom:1px solid var(--line);padding:10px;white-space:normal}th{background:#edf4f0}.track{display:inline-block;vertical-align:middle;background:#e5ece9;width:100px;height:9px;border-radius:6px;overflow:hidden;margin-left:7px}.track>span{display:block;height:100%}section>.track{width:100%;margin-left:0;height:12px}summary{cursor:pointer}code{font-size:11px}nav{margin-bottom:20px}
</style></head><body><main>''' + ''.join(content)+'</main></body></html>'

def main():
    p=argparse.ArgumentParser();p.add_argument('name');a=p.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,50}',a.name):p.error('invalid campaign name')
    folder=Path(__file__).resolve().parents[1]/'results'/'experiments'/a.name
    if not (folder/'plan.json').exists():p.error('campaign or plan.json not found')
    for r in LiveReport(folder).update():print(f'{r["experiment"]}: {r["collected"]} coletados / {r["planned"]} planejados; {r["incomplete"]} incompletos; {r["pending"]} pendentes')
    print(folder/'partial'/'index.html')
if __name__=='__main__':main()
