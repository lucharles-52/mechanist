"""Data-space plotting primitives, SVG text and shapes. No rasterization or implicit tests."""
from pathlib import Path
import json, math, statistics, copy, re
import xml.etree.ElementTree as ET

NS='http://www.w3.org/2000/svg'
ET.register_namespace('',NS)
ET.register_namespace('xlink','http://www.w3.org/1999/xlink')
T=lambda name:'{'+NS+'}'+name
STYLE=json.loads(Path(__file__).with_name('style.json').read_text())
def _element(parent,tag,**attrs):
    return ET.SubElement(parent,T(tag),{k.replace('_','-'):str(v) for k,v in attrs.items() if v is not None})
def mean_sem(values):
    """Equal-observation mean and SEM. No pooling or missing-to-zero conversion."""
    v=[float(x) for x in values if x is not None and math.isfinite(float(x))]
    if not v:return None,None
    return statistics.mean(v), statistics.stdev(v)/math.sqrt(len(v)) if len(v)>1 else None

class Figure:
    def __init__(self,width=STYLE['double_column_width_pt'],height=340,metadata=None):
        self.width,self.height=width,height
        self.root=ET.Element(T('svg'),width=f'{width}pt',height=f'{height}pt',viewBox=f'0 0 {width} {height}',version='1.1')
        self.defs=_element(self.root,'defs');self._clips=0
        self.rect(0,0,width,height,'white')
        self.metadata=metadata or {}
    def text(self,x,y,label,size=6,anchor='start',color='#222222',bold=False,rotate=None,parent=None):
        q=_element(self.root if parent is None else parent,'text',x=x,y=y,font_family=STYLE['font_family'],font_size=size,text_anchor=anchor,fill=color,font_weight='bold' if bold else 'normal',transform=None if rotate is None else f'rotate({rotate} {x} {y})')
        q.text=str(label);return q
    def line(self,x1,y1,x2,y2,color='#333333',width=.5,dash=None,opacity=1,parent=None):
        return _element(self.root if parent is None else parent,'line',x1=x1,y1=y1,x2=x2,y2=y2,stroke=color,stroke_width=width,stroke_dasharray=dash,opacity=opacity)
    def rect(self,x,y,w,h,color,opacity=1,stroke=None,parent=None):
        return _element(self.root if parent is None else parent,'rect',x=x,y=y,width=w,height=h,fill=color,fill_opacity=opacity,stroke=stroke,stroke_width=.5 if stroke else None)
    def dot(self,x,y,color,r=1.3,opacity=1,open=False,parent=None):
        return _element(self.root if parent is None else parent,'circle',cx=x,cy=y,r=r,fill='white' if open else color,stroke=color,stroke_width=.6,opacity=opacity)
    def panel(self,letter,x,y,title=None,title_x=None):
        self.text(x,y,letter,size=9,bold=True)
        if title:self.text(title_x if title_x is not None else x+17,y,title,size=7)
    def legend(self,entries,x,y,spacing=88,kind='line'):
        for i,(label,color) in enumerate(entries):
            xx=x+i*spacing
            if kind=='bar':self.rect(xx,y-4,6,4,color,.5,color)
            elif kind=='dot':self.dot(xx+3,y-2,color,1.8)
            else:self.line(xx,y-2,xx+9,y-2,color,1)
            self.text(xx+12,y,label,size=5.5)
    def cohort_tag(self,x,y,label,color,width=40):
        self.text(x,y,label,5.5,'middle');self.line(x-width/2,y+8,x+width/2,y+8,color,2)
    def axes(self,*args,**kwargs):return Axes(self,*args,**kwargs)
    def save(self,path):
        p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
        q=copy.deepcopy(self.root);_element(q,'metadata').text=json.dumps(self.metadata,ensure_ascii=False)
        ET.ElementTree(q).write(p,encoding='utf-8',xml_declaration=True)
        p.with_suffix('.metadata.json').write_text(json.dumps(self.metadata,indent=2,ensure_ascii=False))
        return p

class Axes:
    def __init__(self,fig,x,y,width,height,xlim=(0,1),ylim=(0,1),xticks=(),yticks=(),xlabel='',ylabel=''):
        if not xlim[1]>xlim[0] or not ylim[1]>ylim[0]:raise ValueError('Axis ranges must increase')
        self.f=fig;self.x=x;self.y=y;self.w=width;self.h=height;self.xlim=xlim;self.ylim=ylim
        fig._clips+=1;clipid=f'plot_clip_{fig._clips}';clip=_element(fig.defs,'clipPath',id=clipid)
        _element(clip,'rect',x=x,y=y,width=width,height=height)
        self.data=_element(fig.root,'g',clip_path=f'url(#{clipid})')
        fig.line(x,y,x,y+height);fig.line(x,y+height,x+width,y+height)
        for item in xticks:
            v,label=item if isinstance(item,(list,tuple)) else (item,f'{item:g}')
            xx=self.X(v);fig.line(xx,y+height,xx,y+height+2)
            for k,line in enumerate(str(label).split('\n')):fig.text(xx,y+height+10+k*7,line,5.5,'middle')
        for item in yticks:
            v,label=item if isinstance(item,(list,tuple)) else (item,f'{item:g}')
            yy=self.Y(v);fig.line(x-2,yy,x,yy);fig.text(x-4,yy+1.8,label,5.5,'end')
        if xlabel:fig.text(x+width/2,y+height+26,xlabel,6,'middle')
        if ylabel:fig.text(x-27,y+height/2,ylabel,6,'middle',rotate=-90)
    def X(self,v):return self.x+(v-self.xlim[0])/(self.xlim[1]-self.xlim[0])*self.w
    def Y(self,v):return self.y+self.h-(v-self.ylim[0])/(self.ylim[1]-self.ylim[0])*self.h
    def dot(self,x,y,color,r=.8,opacity=.3,open=False):return self.f.dot(self.X(x),self.Y(y),color,r,opacity,open,self.data)
    def line(self,x1,y1,x2,y2,color='#999999',width=.4,opacity=.4,dash=None):return self.f.line(self.X(x1),self.Y(y1),self.X(x2),self.Y(y2),color,width,dash,opacity,self.data)
    def error(self,x,low,high,color):
        if low is None or high is None:return
        if low>high:raise ValueError('Interval bounds reversed')
        xx=self.X(x);lo=self.Y(low);hi=self.Y(high)
        self.f.line(xx,lo,xx,hi,color,.6,parent=self.data)
        for yy in [lo,hi]:self.f.line(xx-1.8,yy,xx+1.8,yy,color,.6,parent=self.data)
    def bar(self,x,value,color,width=.2,low=None,high=None,baseline=0):
        if value is None:return # missing bar, never fabricated zero
        if not self.ylim[0]<=baseline<=self.ylim[1]:raise ValueError('Bar baseline outside axis')
        xx=self.X(x-width/2);xr=self.X(x+width/2);a,b=self.Y(value),self.Y(baseline)
        self.f.rect(xx,min(a,b),xr-xx,abs(b-a),color,.5,color,self.data);self.error(x,low,high,color)
    def curve(self,x,y,color,low=None,high=None,step=False,dash=None):
        if len(x)!=len(y):raise ValueError('x/y length mismatch')
        if any(b<a for a,b in zip(x,x[1:])):raise ValueError('Curve x must be sorted')
        if low is not None or high is not None:
            if low is None or high is None or len(low)!=len(x) or len(high)!=len(x):raise ValueError('Band dimensions differ')
            if any(a>b for a,b in zip(low,high)):raise ValueError('Band bounds reversed')
            pts=list(zip(x,low))+list(zip(x[::-1],high[::-1]))
            _element(self.data,'polygon',points=' '.join(f'{self.X(a)},{self.Y(b)}' for a,b in pts),fill=color,fill_opacity=.12)
        pts=[]
        for i,(a,b) in enumerate(zip(x,y)):
            if step and i:pts.append((a,y[i-1]))
            pts.append((a,b))
        _element(self.data,'polyline',points=' '.join(f'{self.X(a)},{self.Y(b)}' for a,b in pts),fill='none',stroke=color,stroke_width=1,stroke_dasharray=dash)
    def heatmap(self,matrix,labels_x,labels_y):
        """Blue 0..1 heatmap; caller supplies scientifically appropriate normalization."""
        rows=len(matrix);cols=len(labels_x)
        if len(labels_y)!=rows or any(len(row)!=cols for row in matrix):raise ValueError('Heatmap dimensions differ')
        for i,row in enumerate(matrix):
            for j,v in enumerate(row):
                if v is None:continue
                if not 0<=v<=1:raise ValueError('Heatmap expects explicit 0..1 normalization')
                rgb=[round(a+(b-a)*v) for a,b in zip((239,246,252),(8,48,107))];color='#'+''.join(f'{c:02x}' for c in rgb)
                xx=self.x+j*self.w/cols;yy=self.y+i*self.h/rows
                self.f.rect(xx,yy,self.w/cols,self.h/rows,color,parent=self.data)
                self.f.text(xx+self.w/cols/2,yy+self.h/rows/2+2,f'{v:.2f}',5,'middle','white' if v>.6 else '#333',parent=self.data)
        for j,label in enumerate(labels_x):self.f.text(self.x+(j+.5)*self.w/cols,self.y+self.h+10,label,5.5,'middle')
        for i,label in enumerate(labels_y):self.f.text(self.x-5,self.y+(i+.5)*self.h/rows+2,label,5.5,'end')

def compose(output,panels,width=STYLE['double_column_width_pt'],height=400,metadata=None):
    """Compose existing SVGs without rasterization. panels: path,x,y,width,height[,viewBox].
    Preserves text, clipping, gradients and embedded images; prefixes IDs to avoid collisions.
    Inspect the output for label size and clipping at final physical size.
    """
    fig=Figure(width,height,metadata)
    for i,spec in enumerate(panels):
        p=Path(spec['path']);r=ET.parse(p).getroot();ids={e.get('id'):f'panel{i}_{e.get("id")}' for e in r.iter() if e.get('id')}
        for e in r.iter():
            if e.get('id'):e.set('id',ids[e.get('id')])
            for key,value in list(e.attrib.items()):
                value=re.sub(r'url\(#([^)]*)\)',lambda m:f'url(#{ids.get(m[1],m[1])})',value)
                if value.startswith('#') and value[1:] in ids:value='#'+ids[value[1:]]
                e.set(key,value)
            if e.tag==T('style') and e.text:
                e.text=re.sub(r'url\(#([^)]*)\)',lambda m:f'url(#{ids.get(m[1],m[1])})',e.text)
                for old,new in ids.items():e.text=re.sub(r'#'+re.escape(old)+r'(?![\w-])','#'+new,e.text)
        for key in ['x','y','width','height']:r.set(key,str(spec[key]))
        if 'viewBox' in spec:r.set('viewBox',spec['viewBox'])
        r.set('overflow','hidden');fig.root.append(r)
    return fig.save(output)
