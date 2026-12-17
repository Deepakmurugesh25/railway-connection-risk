"""Typeset the local replay evidence, preserving original materials."""
from pathlib import Path
import csv, json, hashlib, io
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph
from pypdf import PdfReader
D=Path(__file__).resolve().parent
def read(n):
    with (D/n).open(encoding='utf8',newline='') as f:return list(csv.DictReader(f))
a=json.loads((D/'audit.json').read_text())
for path,h in a['sha256'].items():assert hashlib.sha256((D.parent/path).read_bytes()).hexdigest()==h
r=read('policy_results.csv')
e=read('short_transfers.csv')
z=read('station_results.csv')
assert len(r)==26 and len(e)==4 and len(z)==65
assert [float(i['minimum_extra_minutes_for_5']) for i in e]==[15,9,26,4]
assert sum(int(i['preserved_connections']) for i in r if i['batch']=='primary')==0
p=[i for i in r if i['batch']=='exploratory' and int(i['preserved_connections'])]
assert [i['policy'] for i in p]==['slack_4_10','risk_5_2','risk_5_0']
assert [float(i['total_holding_minutes']) for i in p]==[16,45,50]
assert [i['budget_exceeded'] for i in p]==['False','True','True']
assert [i['held_departures'] for i in p]==['4','9','10']
assert sorted(int(i['held_departures']) for i in z if i['batch']=='exploratory' and i['policy']=='slack_4_10')==[1,3]
for k,n in [('Reg','segoeui'),('Bold','segoeuib')]:
    pdfmetrics.registerFont(TTFont(k,'C:/Windows/Fonts/'+n+'.ttf'))
B=io.BytesIO()
c=Canvas(B,pagesize=A4)
c.setTitle('Railway transfer evaluation | Reported times and simulated holds')
W,H=A4
L,R=42,W-42
ink='#102f44';teal='#006c63';body='#243e4d';muted='#465f6e';light='#e9f2f4';rust='#954216'
def block(x,y,w,h,color):
    c.setFillColor(HexColor(color));c.rect(x,H-y-h,w,h,fill=1,stroke=0)
def txt(x,y,t,z=10,b=False,col=body,right=False):
    c.setFillColor(HexColor(col));c.setFont('Bold' if b else 'Reg',z)
    (c.drawRightString if right else c.drawString)(x,H-y,str(t))
def para(y,t,limit,sz=10.4,x=L,width=R-L):
    p=Paragraph(t,ParagraphStyle('normal',fontName='Reg',fontSize=sz,leading=sz*1.41,textColor=HexColor(body)))
    _,h=p.wrap(width,H)
    assert y+h<=limit,(y+h,limit)
    p.drawOn(c,x,H-y-h)
block(L,32,R-L,3,teal)
txt(L,55,'RAILWAY RESEARCH     /     17 DECEMBER 2026     /     GERMANY',8.8,True,teal)
txt(R,55,'Researcher    •    STUDENT_ID',8.5,True,muted,True)
txt(L,94,'Would a short hold have helped?',23,True,ink)
para(110,'The project tested predictions against later train reports. A separate simulation then applied all 12 previously selected holding policies to each batch. No train was held as part of this study.',160,11)
txt(L,181,'1    Predictions made before arrival',14,True,ink)
data=[['Batch','Scored','Checked','Short gaps','Detected','False alerts'],['Primary','84','82','3','0','27'],['Exploratory','31','28','1','1','10']]
for i,row in enumerate(data):
    y=195+23*i
    if i==0:block(L,y,R-L,23,light)
    for j,(x,v) in enumerate(zip([L+7,213,286,375,448,R-7],row)):txt(x,y+15,v,9.5,i==0,ink,j>0)
    block(L,y+22,R-L,.7,'#cbdce1')
para(272,'A short gap means less than five minutes between reported arrival and departure. Cancellations excluded two primary and three exploratory pairs. The later batch followed a review of early results, so the two batches are reported separately.',335,10)
txt(L,357,'2    Extra time needed to reach a five-minute transfer',14,True,ink)
txt(L,380,'Station and train numbers',9,True,muted)
txt(262,380,'Extra minutes required',9,True,muted)
txt(R,380,'Reported gap',9,True,muted,True)
for i,row in enumerate(e):
    y=402+24*i
    gap=int(float(row['reported_transfer_minutes']))
    n=int(float(row['minimum_extra_minutes_for_5']))
    txt(L,y,('Göttingen' if i<3 else 'Hannover')+'    '+row['arrival_number']+' → '+row['departure_number'],9.6)
    block(262,y-8,6*n,8,rust if n>5 else teal)
    txt(269+6*n,y,str(n),9,True)
    txt(R,y,str(gap).replace('-','−')+' min',9.6,False,body,True)
para(491,'The three Göttingen departures were reported before the arrivals. Each required more than the maximum five-minute hold. None of the 12 policies restored a five-minute gap in the primary batch.',548,10.2)
para(550,'At Hannover the gap was one minute. In the exploratory replay, a timetable rule added four minutes to each of four departures, including three at Hildesheim. That cost 16 departure-minutes to restore one gap. Two risk-based rules restored the same gap at costs of 45 and 50 minutes, exceeding their study budgets.',628,10.2)
block(L,635,R-L,97,'#fff3e6')
block(L,635,3,97,rust)
txt(L+15,657,'3    Actual passenger disruption reduction remains unknown',11.4,True,rust)
para(668,'The pilot issued no operational instructions. There were no verified passenger outcomes under model support or comparable usual service. A feasible transfer on paper cannot establish who boarded, who benefited or who was delayed by a hold.',724,10,L+15,R-L-30)
para(749,'Methods    DB IRIS reports may contain estimates. This post-hoc replay keeps arrivals fixed and adds time only to the local departure. It omits network effects and counts each local hold once. Sources include the Phase 25 timing audit, Phase 20 policies and Phase 24B replay code.',790,8.8)
block(L,795,R-L,.8,'#cbdce1')
txt(L,812,'AI-assisted research note for review    •    The original model and threshold were unchanged.',8.5,False,muted)
c.showPage();c.save()
pdf=B.getvalue()
assert len(PdfReader(io.BytesIO(pdf)).pages)==1
with (D/'Transfer_Evaluation.pdf').open('xb') as f:f.write(pdf)
print(D/'Transfer_Evaluation.pdf')

