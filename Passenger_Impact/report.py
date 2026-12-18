"""Typeset the dated evaluation from the checked outputs. No remote calls."""
import csv, json,sys
from pathlib import Path
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.lib.colors import HexColor as C
from reportlab.lib.utils import simpleSplit
from PIL import Image
D=Path(__file__).parent
R=Path(sys.argv[1])
dest=Path(sys.argv[2])
def data(file):return list(csv.DictReader((R/(file+'.csv')).open(encoding='utf8')))
def obj(file):return json.loads((R/(file+'.json')).read_text(encoding='utf8'))
assert int(data('screen')[0]['minutes'])==36516 and int(data('external_stress')[0]['extra_4'])==1482 and int(data('availability')[0]['matched'])==2861
assert obj('field')['outcomes']==0 and obj('hannover')['conditional_departure_difference_min']==68
assert [round(x,2) for x in obj('bootstrap')['percentiles_2_5_50_97_5']]==[45.98,48.46,51.22]
src=list(csv.DictReader((D/'inventory.csv').open(encoding='utf8')))
assert len(src)==24
for key,name in [('S','calibri'),('B','calibrib'),('T','times'),('H','timesbd')]:
    fm.registerFont(TTFont(key,'C:/Windows/Fonts/'+name+'.ttf'))
W,H=A4
L=49
B=W-2*L
ink='#172F46'
teal='#00695F'
grey='#455B6C'
orange='#A24019'
c=Canvas(str(dest),pagesize=A4,invariant=1)
c.setTitle('Regional rail connections | Passenger impact evaluation')
c.setAuthor('Deepak Murugesh • GH1039545')
def text(x,y,s,font='S',size=11,color=ink,right=False):
    c.setFillColor(C(color));c.setFont(font,size)
    assert fm.stringWidth(s,font,size)<=B+2,(s,size)
    (c.drawRightString if right else c.drawString)(x,y,s)
def rule(y):
    c.setStrokeColor(C('#BECED2'));c.line(L,y,W-L,y)
def page(no,title,section):
    global y
    text(L,H-42,'RAILWAY CONNECTION RISK     /     '+section,'B',10,teal)
    text(W-L,H-42,'18 DECEMBER 2026','B',10,grey,True)
    rule(H-53)
    text(L,H-89,title,'H',23)
    y=H-116
    rule(43)
    text(L,26,'Deepak Murugesh     GH1039545      /      Passenger impact evaluation','S',9.5,grey)
    text(W-L,26,str(no)+'   /   7','B',9,grey,True)
def para(s,font='T',size=12,leading=16,color=ink,gap=10):
    global y
    for line in simpleSplit(s,font,size,B):
        text(L,y,line,font,size,color);y-=leading
    y-=gap
def h(s):
    global y
    y-=4;para(s,'B',14,17,teal,4)
def end():
    print(c.getPageNumber(),round(y));assert y>=40
    c.showPage()
def fig(name,cap):
    global y
    f=R/(name+'.png');w,b=Image.open(f).size;ww=B*(0.84 if name!='downstream' else 1);hh=ww*b/w
    c.drawImage(str(f),(W-ww)/2,y-hh+6,ww,hh)
    y-=hh+7
    para(cap,'S',10,12,grey,10)
def table(rows,widths):
    global y
    assert abs(sum(widths)-B)<1
    y+=5
    for i,row in enumerate(rows):
        c.setFillColor(C(ink if i==0 else ('#EAF1F3' if i%2 else '#F6F9F9')))
        c.rect(L,y-23,B,23,fill=1,stroke=0)
        x=L
        for j,(s,w) in enumerate(zip(row,widths)):
            f='B' if not i else 'S'
            assert fm.stringWidth(s,f,10.6)<w-8,(s,w)
            text(x+6 if not j else x+w-6,y-15,s,f,10.6,'#FFFFFF' if not i else ink,j>0);x+=w
        y-=23
    y-=19
page(1,'Can a hold reduce passenger disruption?','EVIDENCE REVIEW')
para('The effect on actual passengers remains unmeasured. There is evidence that a hold can restore a timing margin and evidence that it can put other connections at risk.','B',14,18,teal)
para('The distinction starts with the unit of analysis. A pair of trains can meet at a station even if no one intends to transfer. The public records show when the trains were due and when they were reported. They cannot establish who tried to connect, who boarded or how late a person arrived.')
h('What the field records support')
table([['Measure','Evidence','Result'],['Implemented intervention blocks','0 assigned blocks','No deployment'],['Verified passenger outcomes','0 records','No denominator'],['Ordinary and supported miss rates','Neither arm observed','Unavailable'],['Absolute and relative reduction','No comparison','Undefined'],['Passenger waiting or arrival time saved','No linked journeys','Unmeasured'],['Passenger effect interval','No identified estimate','Undefined']],[215,151,B-366])
para('The model operated in shadow mode. No service received an instruction from this study. Matching similar trains would leave the intervention undefined. A before-and-after comparison or difference-in-differences analysis would also require a real implementation date, comparable passenger outcomes and a defensible comparison trend.')
h('What can be reported now')
para('The timetable rule restored 3,209 of 6,624 short gaps in the February simulation. It added 39,528 train-minutes. The 48.45% describes a change in timing feasibility. A passenger benefit could be positive, negligible or negative depending on transfer demand and onward losses.')
para('The primary live test missed all three short gaps. One later exploratory alert identified a gap that could have been restored, subject to the five-minute transfer assumption. The route and cost checks on pages 2–4 explain why that example warrants caution.')
para('Evidence locations include the Phase 26 field audit, the locked Phase 25 batches, the Phase 24B replay and the accompanying results folder. Pages 6–7 contain the linked source inventory.','S',10.5,14,grey)
end()
page(2,'The Hannover case depends on the route','EXPLORATORY CASE')
para('At Hannover Hbf on 17 December, train 83480 was reported at 20:23. Train 82833 was reported leaving at 20:24. A hypothetical four-minute hold would have left exactly five minutes for a change. All times below are local.')
table([['Service or scenario','Hannover','Göttingen','Basis'],['RE10 arriving','20:23','—','IRIS report'],['RE2 as scheduled','20:24','21:46','GTFS timetable'],['RE2 with four extra minutes','20:28','21:50','Full delay retained'],['Next direct regional RE2','21:36','22:51','GTFS timetable']],[178,86,87,B-351])
h('A possible earlier departure')
para('Assume a traveller needs to reach Göttingen, requires five minutes to transfer and would otherwise wait for the next direct regional train. The held service would leave 68 minutes earlier. The two scheduled arrivals are 65 minutes apart. If the full hold persisted to Göttingen and the alternative ran to time, the traveller would arrive 61 minutes earlier. With complete recovery en route the difference would be 65 minutes.')
para('Göttingen is an illustrative destination. Neither the destination nor the alternative selected by a real passenger is known. The calculation excludes long-distance services, other routes, changing platforms, ticket restrictions, cancellations and differences in crowding.')
h('A reason to question the transfer itself')
para('The same two routes cross at Sarstedt. The RE10 was due there at 19:55 and the RE2 was due to depart at 20:35. This scheduled 40-minute margin offers a possible earlier interchange. Someone joining the RE10 after Sarstedt could not use it. The data reveal neither the traveller’s origin nor the physical feasibility of the interchange.')
h('How many people would have to benefit?')
para('Count each minute equally. A conditional 61-minute gain for one person exceeds a four-minute cost for 15 people already aboard, but falls short for 16. The full exploratory rule would hold four departures for 16 train-minutes. If mean onboard load is L, the simplified cost is 16L passenger-minutes. Break-even would require 16L / 61 beneficiaries. This is a threshold calculation with unknown loads, excluding onward losses.')
para('Sources 12 and 15. GTFS trips 3y8z, 427m and mqr4. The 21:36 trip uses service cx, added on 17 December by a calendar exception. See earlier_interchange.csv and direct_services.csv.','S',10,13,grey)
end()
page(3,'How long until a comparable departure?','FEBRUARY REPLAY')
para('For each simulated restoration I searched the regional archive for a later departure of the same type and line with the same planned onward stops. It had to allow five minutes from the reported arrival. I excluded recorded cancellations and searched up to three hours after the original scheduled departure.')
fig('availability','Figure 1. Pairs with a matching later departure divided by simulated restorations at each site. A missing match leaves the waiting time unknown. Source 14 and results/availability.csv.')
para('The matched timetable difference had a median of 56 minutes and an interquartile range of 54–56 minutes, measured from the hypothetical held departure. Substituting the reported time of the matched alternative also gave a median of 56 minutes. This comparison does not account for route choice or the effects of holding the later train.')
para('The search found 2,233 matches within 60 minutes, 2,414 within 90, 2,837 within 120 and 2,861 within 180. Of the 3,209 restored pairs, 348 remained unmatched. Nine windows extended beyond local archive coverage. Göttingen had matches for just 16 of 40 restored pairs.')
h('Sensitivity to the February dates')
fig('daily','Figure 2. Daily proportion of short gaps restored in simulation. The dashed line marks the pooled 48.45%. The 28 dates contributed different numbers of failures. Source 14 and results/daily.csv.')
para('Resampling 28 dates together across stations, with replacement, produced a 45.98–51.22% percentile range across 10,000 replicates. The range assumes exchangeable dates and excludes uncertainty about policy choice or passenger demand.','S',10.5,13,grey)
end()
page(4,'Where could a delay travel next?','OPERATING TRADE-OFFS')
para('I linked held departures to later arrivals on the same trip using event sequence and time order. At each later station I tested how many gaps would fall below five minutes if zero to four minutes of the hold persisted. I retained local holds at the three study sites and left departures elsewhere unchanged.')
fig('downstream','Figure 3. Simulated restorations and additional short gaps in different station samples. Neither bar counts people. Sources 14 and results/propagation.csv, external_stress.csv.')
para('Of 6,452 linked pairs at additional stations, 886 were already short. With four minutes carried forward, 841 further gaps became short at Braunschweig, 182 at Bremen and 459 at Wolfsburg. No eligible links were identified at the two other named sites. Lack of coverage cannot establish safety there. The model omits cumulative holds, train conflicts and route changes.')
h('An exploratory change to the trigger')
para('The original rule held a train for four minutes if any sampled pair had at most ten minutes of scheduled slack above the five-minute minimum. The revised trigger disregards pairs where the incoming and onward paths share a stop. Once triggered, a hold still affects everyone.')
table([['Trigger','Holds','Train-minutes','Restored pairs','No shared stop*'],['Original','9,882','39,528','3,209','2,180'],['Revised','9,129','36,516','2,974','2,170']],[103,70,114,107,B-394])
para('* Restorations among 4,817 short gaps without a shared stop. The revised trigger saved 3,012 train-minutes and restored 235 fewer gaps overall. It met the 3.75-minute mean at each site, including Hannover (3.63). This retrospective sensitivity check uses the same February data and requires independent testing. The downstream scenarios above use the original rule.','S',10.5,14,grey)
end()
page(5,'What would establish passenger benefit?','PROSPECTIVE EVIDENCE')
table([['Forecast batch','Locked','Eligible','Alerts evaluated','Short gaps found'],['17 Dec primary','84','82','27','0 of 3'],['17 Dec exploratory','31','28','11','1 of 1'],['18 Dec extension','15','Pending','Pending','Pending']],[140,59,68,110,B-377])
para('The primary batch produced 27 false alerts. Ranking the shortest planned margins first achieved average precision of 0.175, compared with 0.049 for the forest. The three short gaps required 9, 15 and 26 extra minutes, beyond the five-minute cap. The later exploratory batch had ten false alerts and shared five departure events with the primary batch. The batches are kept separate.')
h('Forecasts locked on 18 December')
para('The unchanged Random Forest scored nine pairs at Hannover and six at Hildesheim. No Göttingen pair met the filters for the ten-minute arrival window from 13:15 CET. The 15 pairs arose from two arriving trains. Three alerts were recorded, all at Hildesheim. The lock closed at 12:54:25 CET. Rebuilding the inputs from 13 plans matched 225 values and every alert, with no cutoff violations.')
para('This edition freezes the extension at forecast closure. Later observations belong in a dated follow-up. A Hannover baseline response had a server timestamp in the same second as closure. It was excluded from evaluation and replaced by a later request. No passenger outcome is inferred from train reports.')
h('Minimum design for a passenger comparison')
para('Define the intended transfer for each eligible traveller independently of the warning. Link eligible counts, verified boarding, missed transfers and final delay to assigned service blocks. Record which decisions were delivered, overridden or unavailable. Include passengers already aboard affected trains and follow onward losses.')
para('Subject to the applicable approvals, randomly allocate matched time blocks within each station to usual service or decision support. Preserve assignments in analysis and report follow-up, cancellations and spillovers. Estimate the percentage-point reduction as 100 times the difference between ordinary and supported miss proportions. Divide by the ordinary proportion for relative reduction only when it is positive. Use uncertainty intervals that respect matched blocks and show bounds for missing outcomes.')
para('The protocol remains a proposal. No intervention, randomisation, recruitment, approval or passenger effect is claimed. The dissertation retains the original AI disclosure and unsigned declaration.','B',10.5,14,teal)
end()
for i in range(2):
    page(6+i,['Passenger and service evidence','Data sources and research comparisons'][i],'LINKED SOURCE INVENTORY')
    para(['Screened in German and English on 18 December 2026. Select a source name to open the record. The inventory distinguishes public documentation from data actually reused.','Only the identified operational extracts inform the calculations. Other items were screened for compatibility, with no rights to redistribute their underlying records assumed.'][i],'S',11,14,grey)
    for j,item in enumerate(src[i*12:i*12+12],1+i*12):
        label=f"{j:02d}   {item['source']}    /    {item['material']}"
        text(L,y,label,'B',11.4,teal)
        c.linkURL(item['url'],(L,y-3,L+fm.stringWidth(label,'B',11.4),y+11),relative=0,thickness=0)
        y-=14
        para(item['decision'],'S',10.6,12.5,ink,0)
        y-=9
    rule(y+1);y-=14
    para(['Sources 1 and 2 are limited to the questions and periods covered. Source 3 explains why station totals cannot weight individual connections. Source 12 supplies the dated timetable under CC BY 4.0.','Source 14 is attributed under CC BY 4.0. Source 15 describes the DB Timetables licence. Raw extension XML stays local. The full inventory records reuse decisions and source links. Absence from the search cannot prove that no relevant data exist.'][i],'S',10,12,grey)
    end()
c.save()

