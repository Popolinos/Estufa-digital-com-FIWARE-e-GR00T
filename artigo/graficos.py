"""Quinze painéis calculados a partir dos registros, sem sortear dados."""
from vetores import *
import vetores as v
import csv
from statistics import median
from math import sqrt
from collections import defaultdict
import statistics
d=dst.parent/'dados'
def read(name):
 with (d/name).open(encoding='utf-8',newline='') as f:return list(csv.DictReader(f))
rows=read('trials.csv')
ev=defaultdict(list)
for e in read('eventos_selecionados.csv'):ev[e['trial_id']].append(e)
assert len(rows)==26 and all(r['pilot']=='False' and r['eligible']=='True' and r['collection_status']=='collected' for r in rows)
def group(ex):return [r for r in rows if r['experiment']==ex]
e3,e5,e8=map(group,['E03','E05','E08'])
pos=[r for r in e8 if r['condition']=='automatic']
assert (len(e3),len(e5),len(e8),len(pos))==(6,12,8,6)
fruits={'apple':'Maçã','banana':'Banana','eggplant':'Berinjela'}
def ok(r,key='success'):return r[key]=='True'
def good(g):return [r for r in g if ok(r)]
def f(x,n=1):return f'{x:.{n}f}'.replace('.',',')
def times(r):
 first={}
 for e in ev[r['trial_id']]:
  first.setdefault(e['event'],int(e['monotonic_ns']))
 return {k:(s-first['fault_applied'])/1e9 for k,s in first.items()}
blue='#305e99';orange='#a3471b';light='#e2e9ef';mid='#738798';yellow='#e6ad44'
def line(x,y,x1,y1,col=light,w=.7,dashed=False):
 c=v.c;c.setStrokeColor(HexColor(col));c.setLineWidth(w)
 if dashed:c.setDash(3,2)
 c.line(x,v.h-y,x1,v.h-y1);c.setDash()
def dot(x,y,col=teal,r=3.4,square=False):
 c=v.c;c.setFillColor(HexColor(col));c.setStrokeColor(HexColor(white));c.setLineWidth(.55)
 if square:c.rect(x-r,v.h-y-r,r*2,r*2,stroke=1,fill=1)
 else:c.circle(x,v.h-y,r,stroke=1,fill=1)
def lab(x,y,t,sz=9.6,b=False,col=ink,mx=318):txt(x,y,t,sz,b,col,'left',mx)
def header(x,y,tag,t,m=295):
 rect(x,y,15,15,ink,2);txt(x+7.5,y+11,tag,9.7,True,white);lab(x+20,y+11,t,10.1,True,ink,m)
def ci(k,n):
 z=statistics.NormalDist().inv_cdf(.975);p=k/n; a=z*z/n
 m=(p+a/2)/(1+a);w=z*sqrt(p*(1-p)/n+a/(4*n))/(1+a)
 return max(0,m-w),min(1,m+w)
def mark(x,y,w,k,n,col=teal):
 l,u=ci(k,n);l=x+w*l;u=x+w*u
 line(l,y,u,y,col,1.45)
 for j in [l,u]:line(j,y-3,j,y+3,col,1)
 dot(x+w*k/n,y,col,3.8)
def grid(x,w,b,t,den,ts,suffix=''):
 for tick in ts:
  tx=x+w*tick/den;line(tx,t,tx,b)
  txt(tx,b+11,str(tick)+suffix,9,False,mut)
def cnt(g,key='success'):return sum(ok(r,key) for r in g)
def rowsep(y):line(1,y,319,y,light,.8)
def val(g,k):return [float(r[k]) for r in g if r[k]]
def plot_e03():
 start('E03_deteccao',111)
 header(1,0,'A','Detector ativo',120)
 header(143,0,'B','Resposta esperada',150)
 txt(77,30,'Sem alerta',8.8,False,mut);txt(120,30,'Alerta',8.8,False,mut)
 for i,(cond,tag) in enumerate([('normal','Normal'),('loss','Perda')]):
  g=[r for r in e3 if r['condition']==cond]
  y=35+i*26;lab(1,y+16,tag,9.3)
  for j in range(2):
   x=66+j*37;num=sum(ok(r,'detected')==bool(j) for r in g)
   rect(x,y,34,23,teal if num else pale,1)
   txt(x+17,y+16,str(num),12,True,white if num else mut)
 grid(238,66,84,26,100,[0,50,100],'%')
 for i,(cond,tag) in enumerate([('normal','Normal'),('loss','Perda'),('disabled','Desativado')]):
  g=[r for r in e3 if r['condition']==cond];k=cnt(g)
  y=34+21*i;lab(143,y+3,tag,9.1);lab(202,y+3,f'{k}/{len(g)}',9.6,True)
  mark(238,y,66,k,len(g))
 txt(160,109,'As linhas horizontais indicam os intervalos de Wilson de 95%.',9.3,False,mut)
 end()
 start('E03_tempos',143)
 header(1,0,'A','Tempo da injeção ao alerta')
 loss=[r for r in e3 if r['condition']=='loss']
 for i,r in enumerate(loss):
  y=30+i*17;lab(2,y+3,'Perda '+str(i+1));x=85;dt=float(r['detection_s'])
  line(x,y,x+dt/20*199,y,teal,3)
  dot(x+dt/20*199,y)
  lab(245,y+3,f(dt,6)+' s',9.4,True,teal)
 rowsep(60);header(1,66,'B','Cronologia da primeira perda')
 t=times(loss[0]);x=lambda a:9+a*3
 line(9,107,310,107,mid,1)
 for k,lb,yy in [('fault_applied','Perda',91),('alert_open','Alerta',120),('fault_removed','Fim da perda',91),('recovery_end','Fim da janela',120)]:
  midx=x(t[k]);col=orange if k in ['fault_applied','alert_open'] else teal
  xx=max(29,min(midx,277));dot(midx,107,col)
  txt(xx,yy,lb,9.4,True,col)
  txt(xx,yy+11,f(t[k],2)+' s',9.1,False,mut)
 end()
def pair(ex):
 integrated=ex=='E08';g=pos if integrated else e5
 
 start(ex+'_frutas',167 if not integrated else 112)
 header(1,0,'A','Sucesso e IC de 95%',133)
 header(193,0,'B','Coleta (s)',100)
 gr=[]
 for a,b in fruits.items():
  if integrated:gr.append((b,[r for r in g if r['fruit']==a],teal))
  else:
   for m,desc,color in [('fixed','N','N'),('shifted','D','D')]:
    gr.append((b+' · '+desc,[r for r in g if r['fruit']==a and r['position']==m],teal if color=='N' else blue))
 low=24+len(gr)*18
 grid(104,64,low,23,100,[0,50,100],'%')
 total=80 if integrated else 60
 grid(199,108,low,23,total,[0,20,40,60,80] if integrated else [0,20,40,60])
 for i,(title,group_,color) in enumerate(gr):
  y=33+i*18;k=cnt(group_);n=len(group_)
  lab(1,y+3,title,9.6,False,ink)
  lab(72,y+3,f'{k}/{n}',9.5,True,color)
  mark(104,y,64,k,n,color)
  key='system_s' if integrated else 'response_s'
  xs=sorted(val(good(group_),key))
  for j,s in enumerate(xs):
   dot(199+108*s/total,y+(j-.5)*6 if len(xs)==2 else y,color,3.4,color==blue)
  if not xs:txt(250,y+3,'Sem coleta',9.3,False,mut)
  if not integrated and i in [1,3]:rowsep(y+9)
 if integrated:txt(160,106,'Tempo desde a falha. Cada ponto representa uma coleta.',9.4,False,mut)
 else:txt(160,161,'N = nominal. D = deslocada. Tempo contado desde a ordem.',9.3,False,mut)
 end()
def curve(g,key,x,y,w,h,maxsec,ts,groups):
 step=lambda a:x+a/maxsec*w
 height=lambda p:y+(1-p)*h
 grid(x,w,y+h,y,maxsec,ts)
 for a in [0,.5,1]:
  b=height(a);line(x,b,x+w,b);txt(x-17,b+3,str(int(100*a))+'%',8.8,False,mut)
 for cond,col in groups:
  sub=[r for r in g if r['condition']==cond];ts=sorted(val(good(sub),key))
  xp=x;yp=height(0)
  for i,s in enumerate(ts):
   xx=step(s);yy=height((i+1)/len(sub))
   line(xp,yp,xx,yp,col,1.6);line(xx,yp,xx,yy,col,1.6)
   dot(xx,yy,col,2.6,col==blue);xp=xx;yp=yy
  line(xp,yp,step(maxsec),yp,col,1.6)
def e5curve():
 start('E05_curva_inferencia',200)
 header(1,0,'A','Coletas acumuladas desde a ordem')
 curve(e5,'response_s',36,29,272,53,60,[0,10,20,30,40,50,60],[('fixed',teal),('shifted',blue)])
 for i,(s,col) in enumerate([('Nominal (4/6)',teal),('Deslocada (3/6)',blue)]):
  x=9+104*i;dot(x,106,col,3,i==1);lab(x+7,109,s,9.5,False,ink)
 lab(263,109,'Tempo (s)',9.2,False,mut)
 rowsep(115);header(1,121,'B','Mediana da inferência por episódio (ms)')
 for k in (0,3,6,9,12):line(84+221*k/12,141,84+221*k/12,184)
 # Eixo local de 104 a 116 ms.

 for k in (0,3,6,9,12):txt(84+221*k/12,196,str(k+104),9,False,mut)
 for i,(k,desc) in enumerate(fruits.items()):
  y=148+i*15;lab(2,y+3,desc)
  a=sorted(1000*t for t in val([r for r in e5 if r['fruit']==k],'inference_median_s'))
  for j,z in enumerate(a):dot(84+(z-104)*221/12,y+(-2 if j%2 else 2),teal,3.2)
 end()
def bars(g):
 ex=g[0]['experiment'];dest=ex+'_execucao'
 g=good(g);seg=['inference_only_s','motion_only_s','remaining_s']
 colors=[teal,blue,yellow]
 last=40+17*len(g)
 start(dest,last+18)
 for i,(s,col,x) in enumerate(zip(['Inferência','Movimento','Demais intervalos'],colors,[2,94,196])):
  rect(x,2,9,9,col,1);lab(x+13,10,s,9.7,True)
 grid(90,184,last,24,60,[0,15,30,45,60])
 lab(286,last+11,'(s)',9.3,False,mut)
 totals=defaultdict(int)
 for i,r in enumerate(g):
  assert float(r['overlap_s'])==0
  y=33+i*17
  x=90
  totals[r['fruit']]+=1
  name=fruits[r['fruit']]+' '+str(totals[r['fruit']])
  lab(2,y+3,name,9.6)
  for k,col in zip(seg,colors):
   w=184*float(r[k])/60
   rect(x,y-4.9,w,9.8,col,0);x+=w
  lab(282,y+3,f(sum(float(r[s]) for s in seg),1),9.4,True)
 end()
def e8flow():
 start('E08_etapas_curva',206)
 header(1,0,'A','Missões que completaram cada etapa')
 passed=list(pos)
 for i,(k,s) in enumerate([('detected','Alerta'),('dispatch','Envio da missão'),('arrival','Chegada'),('pick_verified','Coleta'),('image','Imagem'),('success','Sucesso integral')]):
  passed=[r for r in passed if ok(r,k)]
  y=25+i*13;lab(2,y+3,s,9.6);rect(93,y-4.5,188,9,pale,0)
  rect(93,y-4.5,188*len(passed)/6,9,blue if i<3 else teal,0)
  lab(289,y+3,str(len(passed))+'/6',9.6,True)
 rowsep(101);header(1,107,'B','Coletas acumuladas desde a falha')
 curve(pos,'system_s',36,135,271,51,80,[0,20,40,60,80],[('automatic',teal)])
 lab(244,129,'Tempo (s)',9,False,mut)
 end()
def e8time():
 start('E08_cronologia',135)
 header(1,0,'A','Missão concluída com maçã')
 header(1,68,'B','Missão interrompida com banana')
 for j,r in enumerate([pos[0],next(r for r in pos if r['fruit']=='banana' and not ok(r))]):
  t=times(r);y=30+68*j
  assert r['fruit']==['apple','banana'][j]
  for n,(key,lab1) in enumerate([('fault_applied','Perda'),('alert_open','Alerta'),('arrival','Chegada'),('task_verified','Coleta') if j==0 else ('mission_finished','Limite de ações')]):
   x=[21,90,170,265][n];col=orange if n in [0,1] or (j and n==3) else teal
   if n!=3:arrow([(x+6,y),([90,170,265][n]-6,y)])
   dot(x,y,col,4);txt(x,y+15,lab1,9.6,True,col);txt(x,y+27,f(t[key],3)+' s',9.1,False,ink)
  if j==0:rowsep(62)
 end()
plot_e03();pair('E05');e5curve();bars(e5);e8flow();pair('E08');bars(pos);e8time()
