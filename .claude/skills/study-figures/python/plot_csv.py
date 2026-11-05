"""Plot precomputed independent-unit scores; explicit group/method order, no model fitting."""
import argparse,csv,collections,random,math
from pathlib import Path
from figstyle import Figure,STYLE,mean_sem
p=argparse.ArgumentParser()
p.add_argument('csv',type=Path);p.add_argument('--output',type=Path,default=Path('results/comparison.svg'))
p.add_argument('--groups',nargs='+',required=True);p.add_argument('--methods',nargs='+',required=True)
p.add_argument('--ylabel',default='Score');p.add_argument('--title',default='Method comparison');p.add_argument('--seed',type=int,default=1729)
a=p.parse_args()
with a.csv.open() as stream:rows=list(csv.DictReader(stream))
if not rows or not {'group','method','unit_id','score'}<=set(rows[0]):raise ValueError('Need group,method,unit_id,score columns')
data=collections.defaultdict(list);seen=set()
for r in rows:
 if r['group'] not in a.groups or r['method'] not in a.methods:raise ValueError('CSV category not in explicit order')
 key=(r['group'],r['method'],r['unit_id'])
 if key in seen:raise ValueError('Duplicate independent-unit row: '+str(key))
 seen.add(key)
 if r['score'].strip():
  v=float(r['score'])
  if not math.isfinite(v) or not 0<=v<=1:raise ValueError('This template expects scores between0 and1')
  data[key[:2]].append(v)
palette=['#CC79A7','#0072b2','#009e73','#d55e00','#8d83bc']
colors={m:STYLE['methods'].get(m,palette[i%len(palette)]) for i,m in enumerate(a.methods)}
f=Figure(height=220,metadata={'input_csv':str(a.csv),'aggregation':'Equal independent-unit mean; error bars SEM, not95%CI','groups':a.groups,'methods':a.methods,'missing':'No fabricated zero','jitter_seed':a.seed})
f.panel('a',12,20,a.title);f.legend(list(colors.items()),60,37,spacing=400/max(1,len(a.methods)),kind='bar')
ax=f.axes(43,52,450,125,(-.5,len(a.groups)-.5),(0,1),list(enumerate(a.groups)),[0,.25,.5,.75,1],ylabel=a.ylabel)
rng=random.Random(a.seed);w=.65/len(a.methods);summary=[]
for gi,g in enumerate(a.groups):
 for mi,m in enumerate(a.methods):
  vals=data[g,m];v,se=mean_sem(vals);x=gi+(mi-(len(a.methods)-1)/2)*w
  if v is None:continue
  ax.bar(x,v,colors[m],w*.85,None if se is None else v-se,None if se is None else v+se)
  for vv in vals:ax.dot(x+rng.uniform(-w*.3,w*.3),vv,colors[m])
  summary.append(dict(group=g,method=m,n=len(vals),mean=v,sem=se))
f.save(a.output)
with a.output.with_suffix('.summary.csv').open('w',newline='') as stream:
 w=csv.DictWriter(stream,fieldnames=['group','method','n','mean','sem']);w.writeheader();w.writerows(summary)
print(a.output)
