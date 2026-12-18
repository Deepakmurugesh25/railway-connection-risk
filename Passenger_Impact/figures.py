"""Vector and print-resolution figures for the evaluation. Input is the output of analyse.py."""
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np,pandas as pd,sys
out=Path(sys.argv[1])
blue,teal,amber,ink='#23517C','#08796E','#BD561F','#162E44'
plt.rcParams.update({'font.size':11,'text.color':ink,'axes.labelcolor':ink,'xtick.color':ink,'ytick.color':ink,'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,'axes.spines.bottom':False,'svg.fonttype':'none','svg.hashsalt':'gh1039545'})
def render(fig,n):
    for fmt in ['png','svg']:
        fig.savefig(out/(n+'.'+fmt),dpi=300,metadata={'Date':None} if fmt=='svg' else {})
    plt.close(fig)
def prepare(ax):
    ax.set_axisbelow(True)
    ax.grid(axis='y',color='#DDE4E7',linewidth=.8)
    ax.tick_params(length=0,pad=7)
s=pd.read_csv(out/'propagation.csv').query("site=='Pooled'")
e=pd.read_csv(out/'external_stress.csv').iloc[0]
fig,ax=plt.subplots(figsize=(9,3.8))
fig.subplots_adjust(left=.10,right=.984,bottom=.22,top=.85)
x=np.arange(5)
prepare(ax)
for b in [ax.bar(x-.17,s.restored,.34,color=teal,label='Restored at the three study sites'),ax.bar(x+.17,[e['extra_'+str(i)] for i in x],.34,color=amber,label='New short gaps at other monitored sites')]:
    ax.bar_label(b,labels=[f'{v.get_height():,.0f}' for v in b],padding=4,size=10)
ax.set_xticks(x,[str(i) for i in x])
ax.set_ylim(0,3800)
ax.set_yticks(range(0,3001,1000),['0','1,000','2,000','3,000'])
ax.set_ylabel('Train pairs')
ax.set_xlabel('Minutes of the four-minute hold still present at a later stop',labelpad=9)
ax.legend(loc='lower center',bbox_to_anchor=(.5,1.005),frameon=False,ncol=2,fontsize=10)
render(fig,'downstream')
a=pd.read_csv(out/'availability.csv')
fig,ax=plt.subplots(figsize=(9,3.25))
fig.subplots_adjust(left=.22,right=.87,bottom=.21,top=.94)
x=np.arange(4)[::-1]
pct=100*a.matched/a.restored
ax.barh(x,100,height=.56,color='#E4EBEF')
ax.barh(x,pct,height=.56,color=[blue,teal,teal,teal])
for i,v,m,n in zip(x,pct,a.matched,a.restored):
    ax.text(v-2,i,f'{v:.1f}%',ha='right',va='center',color='white',weight='bold')
    ax.text(102,i,f'{m:,} / {n:,}',ha='left',va='center',size=10)
ax.set_yticks(x,a.site)
ax.set_xlim(0,100)
ax.set_xticks(range(0,101,20),[str(i)+'%' for i in range(0,101,20)])
ax.set_xlabel('Share with a matching later departure within three hours',labelpad=7)
ax.tick_params(length=0,pad=6)
render(fig,'availability')
day=pd.read_csv(out/'daily.csv')
fig,ax=plt.subplots(figsize=(9,3.4))
fig.subplots_adjust(left=.10,right=.97,bottom=.21,top=.96)
prepare(ax)
x=np.arange(1,29)
y=day.saved/day.failed*100
ax.plot(x,y,'o-',color=blue,lw=1.6,ms=5)
ax.axhline(100*day.saved.sum()/day.failed.sum(),ls='--',color=amber,lw=1.4)
ax.set_xticks([1,4,7,10,13,16,19,22,25,28])
ax.set_xlim(.5,28.5)
ax.set_ylim(0,max(70,5+max(y)))
ax.set_ylabel('Short gaps restored (%)')
ax.set_xlabel('Forecast date in February 2025',labelpad=7)
render(fig,'daily')

