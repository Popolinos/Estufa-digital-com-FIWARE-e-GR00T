"""Estilo e primitivas de desenho para diagramas e gráficos."""
from pathlib import Path
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont
from matplotlib.font_manager import findfont, FontProperties
from math import atan2,sin,cos,pi
for nm,wt in [('R','normal'),('B','bold')]:
 fm.registerFont(TTFont(nm,findfont(FontProperties(family='DejaVu Sans',weight=wt))))
dst=Path(__file__).resolve().parent/'figuras'
dst.mkdir(exist_ok=True)
ink='#122e40'; mut='#39546a'; teal='#00665e'; bg='#eaf6f2'; pale='#edf3f9'; amber='#874312'; snow='#fff5e6'; slate='#496778'; white='#ffffff'
def start(name,H):
 global c,h
 h=H;c=Canvas(str(dst/(name+'.pdf')),pagesize=(320,h));c.setTitle(name.capitalize());c.setAuthor('PEL 220')
def rect(x,y,w,b,bg,r=5,line=None):
 c.setFillColor(HexColor(bg));c.setStrokeColor(HexColor(line or bg));c.setLineWidth(.85);c.roundRect(x,h-y-b,w,b,r,fill=1,stroke=int(bool(line)))
def txt(x,y,t,sz=10,bold=False,col=ink,align='center',mx=318):
 fn='B' if bold else 'R'
 width=fm.stringWidth(t,fn,sz)
 if width>mx: raise ValueError((t,width,mx))
 c.setFont(fn,sz);c.setFillColor(HexColor(col))
 (c.drawCentredString if align=='center' else c.drawString)(x,h-y,t)
def arrow(points,col=slate,ends=False):
 c.setLineWidth(1.4);c.setStrokeColor(HexColor(col));c.setFillColor(HexColor(col))
 for (x,y),(u,v) in zip(points,points[1:]):c.line(x,h-y,u,h-v)
 for p in ([points,points[::-1]] if ends else [points]):
  (x,y),(u,v)=p[-2:];a=atan2(v-y,u-x)
  path=c.beginPath();path.moveTo(u,h-v)
  for an in [a+.46,a-.46]:path.lineTo(u-5*cos(an),h-v+5*sin(an))
  path.close();c.drawPath(path,fill=1,stroke=0)
def block(x,y,w,a,b,bg=pale,col=ink):
 rect(x,y,w,35,bg)
 txt(x+w/2,y+14,a,10,True,col,mx=w-4);txt(x+w/2,y+27,b,9,False,col,mx=w-4)
def end(): c.showPage();c.save()
