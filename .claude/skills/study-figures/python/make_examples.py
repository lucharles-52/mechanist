"""Synthetic style demonstration only: none of these numbers are experimental results."""
from pathlib import Path
import random,csv
from figstyle import Figure, STYLE, mean_sem
O=Path(__file__).resolve().parent/'examples';O.mkdir(exist_ok=True)
rng=random.Random(1729);f=Figure(height=440,metadata={'data_status':'SYNTHETIC STYLE DEMO ONLY','uncertainty':'Bars: SEM over synthetic observations; curve bands: illustrative, not computed confidence intervals'})
f.text(255,12,'SYNTHETIC STYLE DEMO — replace with your own data',6,'middle','#666')
blue=STYLE['methods']['Method A'];pink=STYLE['methods']['Method B']
f.panel('a',10,30,'Grouped bars + observations');f.legend([('Method A',pink),('Method B',blue)],48,44,90,'bar')
a=f.axes(43,55,186,88,(-.5,2.5),(0,1),[(0,'Group 1'),(1,'Group 2'),(2,'Group 3')],[0,.5,1],ylabel='Score')
records=[]
for j in range(3):
 for method,col,offset,mu in [('Method A',pink,-.15,.60),('Method B',blue,.15,.76)]:
  vals=[min(.99,max(.05,rng.gauss(mu+j*.025,.06))) for _ in range(12)];m,se=mean_sem(vals)
  a.bar(j+offset,m,col,.25,m-se,m+se)
  for i,v in enumerate(vals):a.dot(j+offset+rng.uniform(-.07,.07),v,col);records.append(dict(group=f'Group {j+1}',method=method,unit_id=i,score=v))
f.panel('b',265,30,'Paired observations')
a=f.axes(296,55,190,88,(-.4,1.4),(0,1),[(0,'Before'),(1,'After')],[0,.5,1],ylabel='Score')
v1=[rng.uniform(.4,.8) for _ in range(18)];v2=[min(.98,v+rng.uniform(-.04,.18)) for v in v1]
for x,y in zip(v1,v2):a.line(0,x,1,y);a.dot(0,x,pink);a.dot(1,y,blue)
for j,vals,col in [(0,v1,pink),(1,v2,blue)]:
 m,se=mean_sem(vals);a.error(j,m-se,m+se,col);a.dot(j,m,col,2.6,1)
f.panel('c',10,182,'Learning curve')
a=f.axes(43,204,186,83,(0,15),(0,1),[1,5,10,15],[0,.5,1],xlabel='Annotation budget',ylabel='Score')
x=[1,3,5,10,15];y=[.2,.5,.68,.78,.8];a.curve(x,y,blue,[v-.04 for v in y],[v+.04 for v in y])
for xx,yy in zip(x,y):a.dot(xx,yy,blue,1.6,1)
a.line(0,.85,15,.85,'#777',.6,1,'3 2')
f.panel('d',265,182,'Row-normalized confusion')
a=f.axes(320,204,166,83,(0,1),(0,1));a.heatmap([[.85,.1,.05],[.08,.72,.2],[.03,.05,.92]],['A','B','C'],['A','B','C'])
f.panel('e',10,337,'Effect estimates')
a=f.axes(43,357,186,53,(-.5,2.5),(-.5,1.5),[(0,'Group 1'),(1,'Group 2'),(2,'Group 3')],[0,1],ylabel='Effect')
a.line(-.5,0,2.5,0,'#999',.5,1,'2 2')
for i,(v,lo,hi) in enumerate([(1.0,.4,1.4),(.1,-.3,.5),(.7,.25,1.1)]):a.bar(i,v,blue,.2,lo,hi);a.dot(i,v,blue,2.5,1)
f.panel('f',265,337,'Survival display')
a=f.axes(296,357,190,53,(0,5),(0,1),[0,1,3,5],[0,.5,1],xlabel='Years',ylabel='Survival')
a.curve([0,.5,1.5,3,5],[1,.93,.87,.8,.8],STYLE['survival']['Good'],step=True)
a.curve([0,.5,1.5,3,5],[1,.75,.5,.3,.3],STYLE['survival']['Poor'],step=True)
a.curve([0,.5,1.5,3,5],[1,.8,.56,.36,.36],STYLE['survival']['Poor'],step=True,dash='3 2')
f.save(O/'style_gallery.svg')
with (O/'DEMO_observations.csv').open('w',newline='') as stream:
 w=csv.DictWriter(stream,fieldnames=['group','method','unit_id','score']);w.writeheader();w.writerows(records)
print(O/'style_gallery.svg')
