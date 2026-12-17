"""Read the current materialised report and typeset an independent evidence note."""
from pathlib import Path
import csv,datetime as dt,json,hashlib,io,os
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph
from pypdf import PdfReader
D=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text(encoding='utf8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
idx=read(D/'latest.json')
root=D/idx['report']
assert sha(root/'summary.json')==idx['summary_sha256']
s=read(root/'summary.json')
for f,h in s['sha256'].items():assert sha(root/f)==h
for f,h in s['lock']['sha256'].items():assert sha(D/f)==h
x=read(D/'live_features_audit.json')
assert x['checks_passed'] and x['sha256']['prediction_lock']==sha(D/'predictions_lock.json')
assert s['all']['locked']==x['matched_candidate_keys']
M=s['all']
a=s['archive_hour_compatible']
sites=list(s['by_station'].items())
n=M['eligible']
is_interim=s['stage']=='interim'
secondary=D/'exploratory'/'result.json'
extra=read(secondary) if not is_interim and secondary.exists() else None
if extra:assert extra['latest_utc']==s['as_of_utc'] and extra['stage']==s['stage']
state={'interim':'INTERIM','closed_incomplete':'PARTIAL FOLLOW-UP','final':'FOLLOW-UP CLOSED'}[s['stage']]
def local(t):return dt.datetime.fromisoformat(t).astimezone(dt.timezone(dt.timedelta(hours=1))).strftime('%H:%M:%S')
def f(v):return '—' if v is None else f'{v:.3f}' if type(v)==float else str(v)
def pct(v):return '—' if v is None else f'{v:.1%}'
for alias,file in [('Text','segoeui'),('Bold','segoeuib')]:
    pdfmetrics.registerFont(TTFont(alias,'C:/Windows/Fonts/'+file+'.ttf'))
W,H=A4
L=43
R=W-L
C=R-L
ink='#102f44'
text='#253f4e'
teal='#006c63'
warm='#9a481d'
grey='#496373'
line='#d5e0e5'
pale='#edf4f6'
buf=io.BytesIO()
c=Canvas(buf,pagesize=A4)
c.setTitle('Railway transfer risk | 17 December 2026 | '+state)
c.setAuthor('Research evidence record for Researcher • STUDENT_ID')
def box(x,y,w,h,color):
    c.setFillColor(HexColor(color))
    c.rect(x,H-y-h,w,h,stroke=0,fill=1)
def txt(x,y,t,z=10,b=False,col=text,align='left'):
    c.setFillColor(HexColor(col));c.setFont('Bold' if b else 'Text',z)
    (c.drawRightString if align=='right' else c.drawString)(x,H-y,str(t))
def para(y,t,size=10.4,x=L,w=C,col=text,leading=1.42):
    p=Paragraph(t,ParagraphStyle('p',fontName='Text',fontSize=size,leading=size*leading,textColor=HexColor(col)))
    _,h=p.wrap(w,H)
    p.drawOn(c,x,H-y-h)
    return y+h
def section(y,t):
    txt(L,y,t,14,True,ink)
def top(page,title,sub):
    box(L,31,C,3,teal)
    txt(L,53,'RAILWAY RESEARCH     /     17 DECEMBER 2026     /     '+state,9,True,teal)
    txt(R,53,'Researcher    •    STUDENT_ID',8.4,True,grey,'right')
    txt(L,89,title,23,True,ink)
    txt(L,110,sub,10,False,grey)
    box(L,788,C,.8,line)
    txt(L,806,'Research evidence for review    •    AI-assisted analysis    •    All times in Germany (CET)',8.5,False,grey)
    txt(R,806,str(page)+(' / 3' if extra else ' / 2'),9,True,ink,'right')
def table(y,widths,head,rows,height=23,size=9.0,emph=None):
    assert abs(sum(widths)-C)<1
    for i,vals in enumerate([head]+rows):
        bold=i==0 or i==emph
        col=ink if bold else text
        if not i or i==emph:box(L,y,C,height,pale if not i else '#e4f3ef')
        x=L
        for j,(v,w) in enumerate(zip(vals,widths)):
            value=f(v)
            assert pdfmetrics.stringWidth(value,'Bold' if bold else 'Text',size)<w-7,(value,w)
            txt(x+5 if j==0 else x+w-5,y+height*.66,value,size,bold,col,'left' if j==0 else 'right')
            x+=w
        y+=height
        box(L,y,C,.6,line)
    return y
top(1,'A live test of railway transfer risk','Three regional stations    /    Latest DB report at '+local(s['as_of_utc'])+'    /    Shadow operation without dispatch')
box(L,130,C,75,ink)
for j,(v,lab) in enumerate([(M['locked'],'Transfers scored'),(M['flags'],'Risk alerts recorded'),(str(n)+' / '+str(M['locked']),'Transfers evaluated')]):
    xx=L+15+j*C/3
    txt(xx,166,v,23,True,'#95e3d3')
    txt(xx,188,lab,10,False,'#ffffff')
section(236,'What happened during the test?')
t='The original Random Forest scored 84 possible train transfers using 15 timetable predictors. The batch was locked at '+local(s['lock']['closed_utc'])+', between 18.88 and 75.88 minutes before scheduled arrival. No one received an instruction to hold a train or change a journey. '
if n:t+=f'The later reports showed {M["positive"]} gaps under five minutes among {n} evaluated transfers. The model flagged {M["tp"]} of those short gaps and raised {M["fp"]} false alerts.'
else:t+='No transfer has two qualifying reports in this snapshot. Predictive performance remains unknown.'
y=para(246,t)
assert y<330,y
section(348,'Scoring and follow-up by station')
y=table(361,[113,56,60,55,67,70,C-421],['Station','Scored','Flagged','Tested','Coverage','Under 5 min','Departures¹'],[
    [k,m['locked'],m['flags'],m['eligible'],pct(m['coverage']),m['positive'],str(m['evaluated_departures'])+' / '+str(m['departures'])] for k,m in sites+[('Combined',M)]],emph=4)
para(y+7,'¹ Distinct departures evaluated / scored. Several transfer pairs share one train. A dash indicates missing or undefined evidence. The unit is a possible transfer. Passenger counts were unavailable.',9.2,col=grey)
section(545,'How much of the original batch could be evaluated?')
keys=[('eligible','Evaluated',teal),('cancellation','Cancellation',warm),('no_reported_time','Missing time','#7897ac'),('awaiting_post_event_report','Too early','#b1c8cc'),('delay_out_of_range','Delay excluded','#5c5b83'),('conflicting_identity','Identity conflict','#715360'),('malformed_report','Invalid time','#3a4964')]
assert sum(M['states'].get(k,0) for k,_,_ in keys)==M['locked']
xx=L
legend=[]
for k,lab,color in keys:
    count=M['states'].get(k,0)
    if not count:continue
    wide=C*count/M['locked']
    box(xx,562,wide,16,color)
    xx+=wide
    legend.append((lab,count,color))
for j,(lab,count,color) in enumerate(legend):
    xx=L+(j%4)*C/4;yy=591+18*(j//4)
    box(xx,yy,7,7,color)
    txt(xx+12,yy+7,lab+'   '+str(count),8.6,True,text)
note='Counts may change as later station reports arrive.' if is_interim else f'The collector received {sum(len(v) for v in s["site_receipts"].values())} of 54 expected reports. One Hannover request timed out at 20:01.'
para(628,note+' Scheduled departures ran from 19:04 to 20:43. The final planned check was 21:21, so later departures had less follow-up time.',9.5,col=grey)
box(L,683,C,86,'#fff3e6')
box(L,683,3,86,warm)
txt(L+15,704,'Passenger disruption reduction remains unknown',11.4,True,warm)
y=para(712,'These data do not show who planned to transfer, boarded or arrived late. Estimating passenger benefit requires verified outcomes under a real intervention and a comparable group receiving usual service. No such observations were available.',9.8,L+15,C-30)
assert y<766,y
c.showPage()
top(2,'Reading the evidence','Prediction checks    /    Original decision threshold 0.189591 (rounded)    /    No model fitting')
section(145,'Which alerts were supported?')
table(158,[108,36,36,36,36,65,56,45,43,C-461],['Group','TP','FP','FN','TN','Precision','Recall','F1','AP','AUC'],
    [[site]+[v[k] for k in ('tp','fp','fn','tn')]+[pct(v[k]) for k in ('precision','recall')]+[v[k] for k in ('f1','average_precision','roc_auc')] for site,v in sites+[('Combined',M),('Archive subset',a)]],22,8.7,4)
y=para(299,'TP and FP count alerts with a reported gap below five minutes and at least five minutes respectively. FN and TN count the same two outcomes among unflagged pairs. Precision is the share of evaluated alerts with short gaps. Recall is the share of short gaps flagged. F1 combines both. AP and ROC AUC summarise ranking and require both classes.',9.6,col=grey)
section(385,'How did the model compare with the timetable?')
table(397,[232,145,C-377],['Ranking on evaluated pairs','Average precision','ROC AUC'],[['Frozen Random Forest',M['average_precision'],M['roc_auc']],['Shortest scheduled transfer first',M['shortest_gap_ap'],M['shortest_gap_auc']]],22)
prefix=f'The observed share below five minutes was {pct(M["positive"]/n)}. ' if n else ''
y=para(472,prefix+f'The archive subset includes {a["locked"]} pairs consistent with the historical schedule release convention. Of those, {a["eligible"]} had qualifying updates. All 84 schedules were actually received before scoring. The hour of arrivals included 16 incoming and 25 outgoing stops. Shared trains and limited coverage constrain comparisons.',9.7)
section(553,'How were the results checked?')
y=para(564,'The software matched station, full stop identifier and arrival or departure role against later Deutsche Bahn IRIS changes. It retained each role’s latest reported time. The request, server and receipt times each had to reach both the scheduled and reported event times. Signed delays could range from −10 to +180 minutes. Cancellations and incomplete reports were excluded. Updated times may still be estimates.',9.6)
y=para(y+9,f'Independent reconstruction reproduced {x["matched_feature_values"]:,} input values and every alert. The raw plan files, predictions and protocol have local SHA-256 checksums. These checks detect file changes. They cannot certify the laptop’s clock independently. The analysis covers one evening and provides no evidence of operational effectiveness across the network.',9.6)
assert y<708,y
box(L,716,C,.7,line)
txt(L,731,'Evidence files',9.2,True,teal)
txt(L+76,731,'protocol.json   /   predictions_lock.json   /   live_features_audit.json   /   '+root.name,8.25,False,grey)
txt(L,748,'Data source',9.2,True,teal)
txt(L+76,748,'Deutsche Bahn IRIS Timetables    •    station plans and full changes    •    17 December 2026',8.25,False,grey)
txt(L,765,'Schema',9.2,True,teal)
txt(L+76,765,'IRIS Timetables schema mirror on GitHub, changed time (ct). Click to open the definition.',8.25,False,teal)
c.linkURL('https://github.com/highsource/iris-tts-rest/blob/master/iris-tts-rest-swagger-v1.yaml',(L+76,H-771,R,H-753),relative=0)
c.showPage()
if extra:
    top(3,'A second, exploratory comparison','Separate batch recorded at '+local(extra['lock_utc'])+'    /    Hannover and Hildesheim    /    No pooling of results')
    section(148,'Why test another rule?')
    with (root/'all_pairs.csv').open(encoding='utf8',newline='') as fp:
        primary=list(csv.DictReader(fp))
    cases=sorted((r for r in primary if r['actual_proxy_label']=='1'),key=lambda r:r['departure_planned_time'])
    with (D/'exploratory'/'followup.csv').open(encoding='utf8',newline='') as fp:
        later=list(csv.DictReader(fp))
    assert len(cases)==M['positive'] and len(later)==extra['overall']['locked']
    if len(cases)==3 and all(r['station']=='Göttingen' and r['predicted_positive']=='0' for r in cases):
        y=para(158,'The schedule model missed three short transfers at Göttingen. A negative gap means the departure was reported before the arrival. The first two cases shared a late train and prompted a separate test of a rule using DB updates available at prediction time. The third case emerged later.',10.0)
        assert y<222,y
        table(224,[102,105,106,82,C-395],['Incoming train','Outgoing train','Reported arrival','Departure','Gap (min)'],[
            [r['arrival_number'],r['departure_number'],local(r['ar_reported_time'])[:5],local(r['dp_reported_time'])[:5],int(float(r['reported_gap_minutes']))] for r in cases],21,9.3)
    else:
        para(162,'The original model uses timetable predictors. After early results showed possible errors on delayed trains, a separate comparison examined a rule using DB time changes at prediction time.',10.0)
    section(343,'What was fixed before these later arrivals?')
    m=extra['overall']
    q=extra['paired_rf']
    z=extra['paired_feed']
    y=para(354,f'The same fitted model and threshold scored {m["locked"]} new pairs. An additional rule checked the 19:51 feed for a gap below five minutes. It lacked usable times for {extra["feed_abstained"]} pairs. Both methods were recorded before the earliest 20:12 scheduled arrival. No further Göttingen pair qualified within this window.',10.1)
    assert y<426,y
    table(426,[177,77,75,43,43,43,C-458],['Method and sample','Decisions','Tested','TP','FP','FN','TN'],[
        ['Random Forest, full batch',m['locked'],m['eligible'],m['tp'],m['fp'],m['fn'],m['tn']],
        ['Random Forest, paired',q['decisions'],q['evaluated'],q['tp'],q['fp'],q['fn'],q['tn']],
        ['Live time rule, paired',z['decisions'],z['evaluated'],z['tp'],z['fp'],z['fn'],z['tn']]],23,9.2)
    hit=next(r for r in later if r['actual_proxy_label']=='1' and r['predicted_positive']=='1')
    assert m['positive']==1 and hit['station']=='Hannover Hbf' and float(hit['reported_gap_minutes'])==1 and (dt.datetime.fromisoformat(hit['departure_planned_time'])-dt.datetime.fromisoformat(hit['arrival_planned_time'])).total_seconds()==720
    y=para(528,f'Only the last two rows compare the same pairs. One cancelled arrival excluded three pairs. The model flagged the sole short gap and raised {m["fp"]} false alerts. At Hannover, trains {hit["arrival_number"]} and {hit["departure_number"]} had a scheduled gap of 12 minutes. DB later reported arrival at 20:23 and departure at 20:24, leaving one minute. The two batches share {extra["event_overlap_with_original"]} station events.',9.9)
    assert y<607,y
    section(622,'What can be concluded?')
    y=para(634,'The software produced forecasts during live service and linked them to later station updates. The primary batch showed poor detection at the frozen threshold. The small second batch was designed after early results were known. It does not overturn the first test or establish reliable performance. A larger, multi-day evaluation would need separate dates and enough short transfers at each station.',10.0)
    assert y<720,y
    box(L,728,C,.8,line)
    txt(L,745,'Audit trail',9.2,True,teal)
    txt(L+69,745,'exploratory/design.json   /   new_lock.json   /   followup.csv   /   result.json',8.4,False,grey)
    txt(L,764,'Scope',9.2,True,teal)
    txt(L+69,764,'These are reported train times. No passenger intervention or benefit was measured.',8.4,False,grey)
    c.showPage()
c.save()
pdf=buf.getvalue()
p=PdfReader(io.BytesIO(pdf))
assert len(p.pages)==(3 if extra else 2)
assert all('STUDENT_ID' in page.extract_text() for page in p.pages)
file=(D.parent/'output'/'pdf'/'Researcher_STUDENT_ID_Live_Pilot.pdf') if extra else root/'Pilot_evidence.pdf'
with file.open('xb') as f:f.write(pdf)
print(file)

