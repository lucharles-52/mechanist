from pathlib import Path
from figstyle import compose
p=Path(__file__).resolve().parent/'examples'
if not (p/'style_gallery.svg').exists():raise SystemExit('Run make_examples.py first')
# Recompose two existing panels; viewBox crops in source point coordinates.
compose(p/'composed_panels.svg',[
 dict(path=p/'style_gallery.svg',x=0,y=0,width=250,height=160,viewBox='0 20 250 160'),
 dict(path=p/'style_gallery.svg',x=260,y=0,width=250,height=160,viewBox='260 20 250 160')],
 height=165,metadata={'data_status':'Synthetic demonstration','operation':'Vector crops; original panel labels and typography preserved'})
print(p/'composed_panels.svg')
