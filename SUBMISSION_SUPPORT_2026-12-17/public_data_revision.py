from pathlib import Path
import gisma_layout as g
import re, json,io,hashlib,csv,sys
from pypdf import PdfReader,PdfWriter
from pypdf.annotations import Link
from pypdf.generic import Fit
from pypdf.constants import PageLabelStyle
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph
from reportlab.lib.enums import TA_JUSTIFY, TA_LEFT
from xml.sax.saxutils import escape
ROOT=g.BASE
WORK=ROOT/'tmp'/'pdfs'/'public_data_draft'
WORK.mkdir(exist_ok=True,parents=True)
PILOT=ROOT/'PHASE_25_IRIS_PILOT_20261217'
POL=ROOT/'LIVE_PILOT_POLICY_REPLAY_20261218'
outfolder=ROOT/'output'/'pdf'
old=PdfReader(g.FULL)
def rd(p):return json.loads(p.read_text(encoding='utf8'))
def readcsv(p):
    with p.open(encoding='utf-8-sig',newline='') as fp:return list(csv.DictReader(fp))
def dig(p):return hashlib.sha256(p.read_bytes()).hexdigest()
idx=rd(PILOT/'latest.json')
REPD=PILOT/idx['report']
assert dig(REPD/'summary.json')==idx['summary_sha256'] and idx['stage']=='final'
assert rd(REPD/'independent_check.json')['ok']
for k,h in rd(POL/'audit.json')['sha256'].items():assert dig(ROOT/k)==h,k
s=rd(REPD/'summary.json');x=rd(PILOT/'exploratory'/'result.json')
for m,v in [(s['all'],[84,82,0,27,3,52]),(x['overall'],[31,28,1,10,0,17])]:
    assert [m[k] for k in ('locked','eligible','tp','fp','fn','tn')]==v
assert [float(i['minimum_extra_minutes_for_5']) for i in readcsv(POL/'short_transfers.csv')]==[15,9,26,4]
assert idx['snapshots']==53 and s['passenger_effect']==None and not s['dispatched']
public_inputs=[
('January 2025','Plan',2180611,'8268c8138ceeaa67db23018036701d5feea4fba3885428f168b5b924c6dee688'),
('January 2025','Change',4031268,'6cbcdd49a7800d6c5b57f1ef4fc759e48bb2d80960b0dbac5ec3b312b8a70084'),
('February 2025','Plan',2010079,'ae7f4c9de919f5296b1d782ebe8e2e025729891bd257e103a7f5a3c74412aecb'),
('February 2025','Change',3705154,'1243ab2fb699a79528b818463f2b71289b03716381dc93fe3768298fdc349a49')]
assert set(dig(p) for p in (ROOT/'DATASETS').rglob('*.parquet'))=={v[3] for v in public_inputs}
buf=io.BytesIO()
c=Canvas(buf,pagesize=(g.W,g.H))
W,H=g.W,g.H
L=72.1;R=W-L;B=R-L
PAGES=[];z=0;pos=0;bottoms={};uri=[]
title='Timing-Based Connection Risk in German Regional Rail'
subtitle='Historical Evaluation and a Live Pilot'
nav=g.NAV.copy()
nav.insert(next(i for i,t in enumerate(nav) if t[0].startswith('6 Conclusion')),('5.9 Prospective test using public station reports',56,1))
nav.append(('Appendix C - Public data, live predictions and policy replay',83,0))
tabs=g.data['TABLES'].copy()
tabs[0]=('Table 1.1. Research questions and evidence',8)
tabs += [('Table C.1. Public archive inputs',83),('Table C.2. Primary pilot results by station',84),('Table C.3. Separate exploratory comparison',85),('Table C.4. Simulated holds and reported gaps',86)]
def draw(y,t,font='TR',size=12,x=L,width=B):g.text(c,x,y,t,font,size,width)
def start(n,chapter=None,heading=None):
    global z,pos
    z=n
    PAGES.append(n)
    pos=764
    if chapter:
        draw(686.318,'Chapter '+str(chapter),'CB',24.78)
        draw(629.282,heading,'CB',24.78)
        pos=585
    elif heading:
        draw(745,heading,'CB',20.5)
        pos=711
def end():
    bottoms[z]=round(pos,1)
    if pos<43:print('OVERFLOW',z,pos)
    g.folio(c,str(z));c.showPage()
def head(t):
    global pos
    draw(pos-16,t,'CB',16.25)
    pos-=32
def para(t,size=12,lead=18.8,space=12,bold=False,align=TA_JUSTIFY):
    global pos
    st=ParagraphStyle('copy',fontName='TB' if bold else 'TR',fontSize=size,leading=lead,alignment=align,splitLongWords=True)
    obj=Paragraph(escape(t),st)
    _,h=obj.wrap(B,750)
    obj.drawOn(c,L,pos-h)
    pos-=h+space
def prose(t,**opts):
    for line in t.strip().split('\n'):
        if line.startswith('#'):head(line[1:])
        elif line.startswith('*'):para(line[1:],bold=True,space=5,align=TA_LEFT)
        elif line:para(line,**opts)
def grid(widths,lines,sz=10.6,lead=13.7,pad=5.0):
    global pos
    assert abs(sum(widths)-B)<1
    for i,parts in enumerate(lines):
        assert len(parts)==len(widths),(parts,widths)
        objs=[Paragraph(escape(str(t)),ParagraphStyle('t',fontName='TB' if i==0 else 'TR',fontSize=sz,leading=lead,alignment=TA_LEFT,splitLongWords=True)) for t in parts]
        hh=[item.wrap(w-10,800)[1] for item,w in zip(objs,widths)]
        high=max(hh)+2*pad
        c.saveState()
        c.setFillColorRGB(*((.86,.89,.92) if i==0 else (.954,.963,.97) if i%2==0 else (1,1,1)))
        c.rect(L,pos-high,B,high,fill=1,stroke=0)
        c.setLineWidth(.3);c.setStrokeGray(.58);c.line(L,pos-high,R,pos-high)
        if i==0:c.line(L,pos,R,pos)
        c.restoreState()
        left=L
        for item,w,h in zip(objs,widths,hh):
            item.drawOn(c,left+5,pos-pad-h);left+=w
        pos-=high
    pos-=15
def ref(t,url):
    global pos
    para(t,size=11,lead=14.7,space=2,align=TA_LEFT)
    y=pos
    para(url,size=9.9,lead=12.3,space=11,align=TA_LEFT)
    uri.append((z,(L,pos+10,R,y),url))
def frontpage(i):
    PAGES.append(i-7)
    if i==0:
        for y,t,font,size in [(494,'Timing-Based Connection Risk','CB',24.78),(464.1,'in German Regional Rail','CB',24.78),(430.5,subtitle,'CB',20.8),(379,g.name,'CB',17.4),(355,g.student,'CM',14.3),(323.427,'Submitted in partial fulfillment of the requirements for the degree of','CM',14.1),(294.286,g.course,'CB',17.2),(240.784,'Under supervision of','CM',14.3),(215.629,g.supervisor,'CB',14.35),(162.127,'December 2026','CM',14.35),(138,'M599 Master’s Dissertation','TR',12.25)]:g.centered(c,y,t,font,size)
        c.rect(g.L,409.1,g.WIDTH,1.417,stroke=0,fill=1)
    if i==1:
        y=638
        for t in abstract.splitlines():y=g.para(c,escape(t),y,face='CM',size=11.95,leading=15.65)-9
        g.para(c,'<b>Keywords</b> &nbsp; regional rail, transfer feasibility, Random Forest, public timetables, prospective prediction, holding simulation.',y,face='CM',size=11.1,leading=14,justify=False)
    if i==2:
        g.text(c,g.L,623,g.name,'CB',14.2)
        g.text(c,g.R-g.linestring(g.student,'CM',12.5),623,g.student,'CM',12.5)
        c.setLineWidth(.45);c.line(g.L,610,g.R,610)
        g.section(c,569,'Authorship and use of AI')
        y=g.para(c,'Generative AI assisted with manuscript drafting and editing, Python code, public source checks, data processing, interpretation, figures and document preparation. This research copy draws on public railway records and aggregates. No passengers were recruited and no operational instructions were issued.',550,face='CM',size=11.95,leading=17)
        g.para(c,'Sections 5 and 6 of the M599 Dissertation Module Handbook address ethics review for secondary data and the permitted use of AI. The available records do not confirm approval or permission for this work. The candidate’s declaration of originality remains unsigned.',y-14,face='CM',size=11.95,leading=17)
    if i==5:
        y=646
        for label,n,level in nav:
            if not level and type(n)==int:y-=2.2
            g.entry(c,i,label,n,y,'TB' if not level else 'TR',10.5 if not level else 10,16 if level else 0)
            y-=11.1 if not level else 9.95
        print('contents end',y)
    if i==7:
        g.text(c,g.L,686.318,'List of Tables','CB',24.78)
        y=636
        for label,n in tabs:
            g.entry(c,i,label,n,y,'TR',11.35,0)
            y-=17
        g.text(c,g.L,322,'List of Abbreviations','CB',21)
        y=288
        for term,meaning in g.data['ABBREVIATIONS']:
            g.text(c,g.L,y,term,'TB',11.65);g.text(c,g.L+91,y,meaning,'TR',11.65);y-=19
    if i:g.folio(c,g.romans[i])
    c.showPage()
abstract="""A passenger changing trains can lose a connection even when the arriving train is only a few minutes late. This study asks how well public railway data can identify such risks and how much additional departure time could restore a feasible transfer. It examines regional services at Hannover Hbf, Hildesheim Hbf and Göttingen. A reported gap below five minutes defines a timing failure. Passenger boarding was unobserved.
A Random Forest using 15 schedule predictors achieved average precision of 0.3938 and ROC AUC of 0.8281 on 10,468 January 2025 test pairs. In February, the same model achieved 0.3976 and 0.8254 on 70,898 pairs at the three stations. At additional stations, precision fell to 6.87% at the original threshold. A February simulation restored 48.45% of 6,624 short gaps under a timetable rule that met the pooled holding target but exceeded a local target.
On 17 December 2026, the model scored 84 transfers before scheduled arrival. Later public station reports allowed evaluation of 82. The model missed all three short gaps and raised 27 false alerts. Ranking shorter scheduled transfers first gave higher average precision on this sample. In a separate exploratory batch, the model detected the only short gap among 28 evaluated pairs and raised ten false alerts.
None of the twelve holding policies could restore a five-minute gap in the first batch. In the later batch, a simulated four-minute hold restored one gap. No operational action was taken. The results show the limits of transferring a historical alert threshold to live service. The effect on passengers remains unknown."""
for i in [0,1,2,5,7]:frontpage(i)
PAGES.append(-1);g.front(c,6)
start(3)
prose("""#1.2 Problem statement
The prediction problem concerns two trains at a particular station. An incoming arrival and an outgoing departure form a candidate pair if the trips differ and the scheduled interval is between five and sixty minutes. One arrival can generate several candidate departures. The count of pairs therefore describes the timetable and carries no information about how many people intend to change trains.
The five-minute rule makes the target reproducible. It also introduces a discontinuity. A traveller with a four-minute transfer and a traveller with a five-minute transfer might face almost identical physical conditions. Their journeys would receive different timing labels. This motivates the sensitivity analysis of minimum transfer assumptions.
A second difficulty is reconstructing what a forecaster knew. The final update for an incoming service may explain precisely why a transfer failed. If the update arrived after the warning deadline, using it as a predictor would exaggerate the value of advance information. The analysis separates the timetable information used to issue scores from the reports used to assess them.
#1.3 Research motivation
A warning has practical value only if it arrives early enough to inform a decision. A missed departure on a frequent service might have a convenient replacement. A similar gap on an infrequent route could leave a long wait. The potential cost of an alert also depends on how many other services compete for attention. The study therefore measures data coverage, false alerts and the next comparable scheduled departure alongside ranking performance.""",lead=19.2)
end()
start(4)
prose("""A railway network offers several possible sources of information. Station centrality describes a position in the network, while the length of the scheduled approach describes a particular incoming service. At a small number of stations, structural measures may largely identify the station itself. Comparing feature groups on the same historical pairs helps separate the value of these signals.
The design also connects a prediction to a possible decision. A high score can be a poor reason to hold a train when the incoming service is so late that a short hold could never restore the connection. Conversely, a small change in departure time can matter greatly when a connection falls just below the minimum interval.
#1.4 Research gap
Prior research examines timetable propagation (Goverde, 2010), updating predictions as information arrives (Corman and Kecman, 2018), and rerouting travellers when services are disrupted (Dollevoet et al., 2012). Transfer reliability and multi-leg arrival prediction are also established research topics (Stratil-Sauer and Breyer, 2026; Ahmadi, Ludwig and Leopold, 2026).
For the three German stations, the empirical question is how these ideas perform under the limits of publicly accessible data. Can a fixed schedule model retain its ranking and alert precision when the period or station changes? Can any of the selected holding rules restore transfers within a local time budget? Answering these questions together reveals where a timing forecast ceases to be useful for a decision.""".replace('2026; Ahmadi','2026 and Ahmadi'),lead=19.5)
end()
start(5)
prose("""#1.5 Research aim
This study evaluates whether public schedules and station reports can identify regional train connections at risk of falling below a minimum transfer interval. It examines the benefit of adding network and upstream schedule information, the effect of different warning deadlines and the time cost of simulated local holds.
The principal geographical focus is Hannover Hbf, Hildesheim Hbf and Göttingen. Extending the evaluation to other stations tests how far conclusions from this group travel. A separate prospective check at the original stations examines whether the same fitted pipeline can issue predictions in advance and whether its threshold remains informative during live service.
#1.6 Research objectives
O1. Construct transfer opportunities from scheduled regional train events and determine how the minimum transfer assumption changes the measured rate of timing failures.
O2. Compare timetable predictors with features derived from a historical service graph and the scheduled approach of the incoming train.
O3. Examine the relationship between warning time, feature availability, sample coverage and predictive performance.
O4. Estimate the potential timetable consequences of an infeasible transfer by measuring the gap to a later comparable service under controlled delays.
O5. Compare holding rules under a common cost definition, counting the extra minutes once per local departure and evaluating the effect on all sampled transfers that share it.""",lead=19.8)
end()
start(6)
prose("""O6. Retain the selected models and thresholds for later-period and additional-station tests. Replay the selected holding policies on reported February timings without retuning them.
#1.7 Research questions
RQ1. How do small arrival delays, scheduled transfer margins and transfer assumptions affect timing feasibility and potential recovery gaps?
RQ2. What predictive value do station-network and upstream schedule features add beyond a timetable baseline?
RQ3. How do earlier prediction cutoffs, a later month and additional station identifiers affect coverage and model performance?
RQ4. How do alternative local holding strategies trade potential connection preservation against additional holding cost?
#1.8 Research significance and originality
The empirical contribution is a sequence of comparisons under one definition of timing failure. The first comparison tests whether additional features improve prediction on a common sample. The second examines how a fixed model behaves as the available information and population change. The final comparison asks what action could have changed the timing of the sampled connections within a specified budget.
A separate December pilot follows the original historical analysis. Recording the scores before the incoming trains were due provides a direct check on the separation of forecasts and later reports. This extension contributes evidence to RQ3 and RQ4. It does not measure changes in passenger behaviour.""",lead=19.8)
end()
start(7)
prose("""#1.9 Scope and limitations
The main analysis uses January and February 2025 schedules and changes. The additional-station evaluation covers six identifiers for five named stations. The live test covers one evening at the original three stations. The data describe possible interchanges. They contain no individual journeys, boarding decisions, physical walking routes or records of passenger demand for these transfers. Holding rules assume fixed arrivals and omit capacity limits, network propagation and dispatch constraints.
#1.10 Dissertation structure
Chapters 2 and 3 set out the concepts and related research. Chapter 4 describes data preparation, warning cutoffs, model selection and outcome checks. Chapter 5 reports the historical comparisons and the prospective test. Chapter 6 answers the research questions and identifies limits on operational use. Appendices A–C contain supplementary figures, the evidence register and the public-data analysis of the December pilot.""",lead=17.9)
assert pos>348,pos
draw(160.7,'Figure 1.2. Dissertation roadmap linking the six chapters and supporting evidence.','TR',11,106,407)
end()
start(8)
prose("""Table 1.1 links each question to the unit of analysis and the evidence used to answer it. The distinction between a transfer, a departure and a passenger is central to interpretation. Several transfer pairs can share the same outgoing train. A single simulated hold changes all these pairs at once and incurs a single local cost.""")
para('Table 1.1. Research questions and evidence',bold=True,space=7)
grid([80,177,B-257],[['Question','Comparison','Evidence'],['RQ1','Transfer margins, delay scenarios and later service gaps','Phases 8, 9 and 14. Label sensitivity and conditional recovery gaps.'],['RQ2','Feature groups on the same forecast target','Phases 11–13 and 19. Model comparisons and feature ablation.'],['RQ3','Warning times and transfer across periods or stations','Phases 18 and 21–22, with a later public-feed check in Appendix C.'],['RQ4','Gaps restored and additional departure minutes','Phases 17, 20 and 24B, with a separate replay on the December records.']],11.2,15.2,7)
prose("""The historical experiments and the later pilot have different sampling frames. The original model and its decision threshold were preserved throughout the later comparisons. The exploratory follow-up was designed after early results from the main live batch became available. Its estimates are reported separately.""")
end()
start(15,3,'Related work and research gap')
prose("""#3.1 Literature search and screening
This narrative review brings together fifteen publications covering delay prediction, transfer reliability, service networks and delay management. Selection focused on the outcome each study predicts, when information becomes available and how the work evaluates a prediction or a decision. The comparison draws on bibliographic records, accessible abstracts and available text. It makes no claim to systematic or exhaustive coverage.
A useful comparison requires a common unit of analysis. A train arrival forecast describes one event. An interchange depends on two events and a transfer requirement. A passenger journey may depend on several interchanges and a choice of routes after a disruption. These units call for different forms of evaluation.
#3.2 Railway delay prediction
Goverde (2010) models the transmission of delays through a timetable. Interactions between scheduled events help explain why a delay may propagate beyond its origin. Corman and Kecman (2018) use Bayesian networks to predict delays as information becomes available. Their work illustrates the value of specifying the information available at the time of a prediction.
The present experiment fixes the latest permissible input time in advance. It examines how much information can be obtained from schedules alone, then uses later station updates to assess the reported transfer interval.""",lead=17.5,space=9)
end()
start(16)
prose("""Oneto et al. (2018) examine train-delay prediction using large railway datasets. Spanninger et al. (2022) review approaches to prediction across the field. Read together, these studies motivate a distinction between the amount of information available to train a model and the information available when that model has to produce a forecast.
A large event archive can make the first problem easier while leaving the second unresolved. Suppose an arrival appears in the archive alongside an update recorded ten minutes before the train is due. A forecaster working fifteen minutes in advance could have used the original plan but could not yet have seen the update. A random split of completed events would provide little protection against this timing error.
The same reasoning applies to early warning comparisons. Moving the deadline from fifteen to forty-five minutes can remove observations whose schedules entered the archive later. A difference in performance between the two remaining samples may reflect a different mix of services. A matched comparison instead asks how the same connections behave when assessed under both deadlines.
These distinctions motivate three reporting choices in this study. Each horizon has a coverage measure. Model comparisons use shared target definitions and explicit chronological splits. Finally, the test on later station reports records the local time at which the required schedules were actually received. This allows the study to compare the information available in a retrospective archive with the inputs received during a prospective batch.""",lead=20.25)
end()
start(17)
prose("""#3.3 Passenger connections and network-aware approaches
Stratil-Sauer and Breyer (2026) connect transfer reliability with a probabilistic account of delays across a journey. Ahmadi, Ludwig and Leopold (2026) address transfer feasibility within multi-leg arrival prediction. These studies motivate the more specific question examined here. How well can a single local transfer be classified from public schedule information when the final itinerary is unknown?
A graph can represent several kinds of dependency. Li et al. (2024) investigate the evolution of railway delays using a heterogeneous graph neural network. The present study uses a fixed service graph and conventional classifiers, making it possible to measure the incremental contribution of a small number of network attributes. It offers no comparison against a trained graph neural network on the same sample.
Dekker (2021) examines geographic patterns of delay, while Daniotti et al. (2024) study systemic risk in delay cascades. Both perspectives matter when interpreting a model learned at three stations. Relationships among services can extend beyond those stations, and a local intervention could pass a delay to another part of the network.
The empirical design addresses these concerns in two different ways. Testing additional stations offers evidence about geographical transfer. Counting the time added to local departures provides one component of intervention cost. It leaves downstream propagation unmeasured.""",lead=20)
end()
start(18)
prose("""Cats and Hijner (2021) examine the cascading effects of passenger delays. The distinction between a train delay and the delay experienced at the end of a journey matters here. An initial disruption can lead to different final outcomes for people who arrive on the same train and then take different routes.
Johansson and Peterson (2024) examine platform allocation in relation to reliable railway interchanges. In the present data, the model can distinguish some planned platform attributes. A shared platform identifier cannot establish the walking distance a particular traveller faces, and two different identifiers may refer to tracks with a short interchange. The five-minute requirement therefore provides a common analytical convention with known limitations.
Transfer definitions also matter for comparisons between studies. The work of Stratil-Sauer and Breyer (2026) combines transfer reliability and the consequences of delay across a journey. Ahmadi, Ludwig and Leopold (2026) consider transfer feasibility in estimating multi-leg arrivals. Here, a pair is eligible for construction when its scheduled interval lies between five and sixty minutes. Its final label depends on the interval between reported event times.
Changing either definition alters the risk set. For example, increasing the minimum scheduled interval removes some of the pairs most vulnerable to modest incoming delays. An apparent improvement in precision across two studies could therefore arise from different sampling rules. Within this study, the same classifier comparisons use a common eligibility rule and the sensitivity analysis varies the transfer assumption explicitly.""",lead=19.9)
end()
start(19)
prose("""#3.4 Early warning, rerouting and holding
A delayed feeder creates two related decisions. A dispatcher may consider whether a connecting service can wait. A traveller may consider whether switching to a different journey is preferable. Dollevoet et al. (2012) incorporate the possibility of passenger rerouting into delay management. This broadens the objective beyond preserving the originally scheduled interchange.
König (2020) reviews railway delay management and the tension between maintaining connections and controlling delay propagation. A waiting train gives passengers on a delayed service more time to transfer. The same wait consumes time for those already on board and can narrow margins for later connections. Evaluating only the protected transfer would omit these costs.
König and Schön (2021) examine rerouting with train capacity constraints. A later departure may exist in the timetable even though it cannot accommodate the passengers who need it. In this dissertation the interval to a comparable later departure is a recovery indicator. It cannot establish that a specific traveller could use that departure or would reach a destination at a particular time.
Lemnian et al. (2014) address early disposition decisions for passenger rerouting. Their work motivates an explicit warning horizon. The empirical comparison here assesses how many pairs can be scored at a given horizon and whether the same model ranks eligible pairs differently when an earlier cutoff is imposed.""",lead=20.1)
end()
start(20)
prose("""The intervention comparison has two units. The decision concerns an outgoing train at one station. The potential benefit concerns each incoming service that could connect with it. If three incoming trains feed one departure, a four-minute hold adds four minutes to the departure. Counting that cost once for each pair would incorrectly charge twelve minutes.
The same example explains why timing benefits cannot be converted into passenger savings. A restored connection could carry many people, one person or none. The number of travellers who would have boarded the train without a hold is also unknown. An improvement measured in candidate pairs can coexist with an increase in total passenger delay.
This study compares fixed-duration holds triggered by timetable slack, model risk or a combination of the two. The replay holds incoming times constant and charges every selected departure for the prescribed minutes. Two policies that restore the same number of gaps can produce very different costs if one triggers on many more departures.
A second limitation arises when a missed transfer has an attractive alternative. A traveller might reach the destination sooner by rerouting even if the original connection could be restored. The comparable-departure analysis in Chapter 5 provides information about the spacing of services. It does not optimise passenger routes or change the holding policy in response to individual journeys. This narrower comparison keeps the required information visible and permits a common calculation across all selected policies.""",lead=20.35)
end()
start(21)
prose("""#3.5 Generalisation and validation
Different validation designs answer different questions. Holding out a later period tests how the historical model performs when service conditions change. Evaluating additional stations introduces differences in timetable structure and the distribution of station features. A test that changes both the month and the station cannot attribute a performance change exclusively to either factor.
The distinction is relevant to the geographical patterns discussed by Dekker (2021) and the transfer evaluation of Stratil-Sauer and Breyer (2026). The present comparison retains the original classifiers and thresholds for the February evaluations. The three-station comparison changes the period while preserving the original sites. The additional-station cohort introduces a second source of change.
A ranking measure and a decision rule can respond differently to these changes. The model may continue to place most short gaps above longer ones while flagging many more transfers than a station can reasonably review. Comparing precision, recall and the number of alerts at the original threshold therefore provides evidence that ranking alone cannot supply.
#3.6 Critical synthesis and bounded contribution
The prior work supports a progression from forecasting one train event to evaluating a transfer, then to making a decision that may affect many travellers. The quality of the evidence changes at each step. The available railway records directly describe the timetable and updates. More assumptions are required to evaluate passenger consequences.""",lead=19.6)
end()
start(22)
prose("""Two questions guide the synthesis. First, what can the public archive reveal about the risk of a short transfer before a train arrives? Second, if the reported gap falls below the assumed minimum, how much additional departure time would be needed to restore that gap?
The first question favours a common comparison across feature groups and decision horizons. A network attribute can appear informative when it mainly identifies a station with a particular timetable. An upstream feature may be useful for some services but absent for others. A later-month comparison and an additional-station test allow these limitations to appear in the evidence.
The second question places a physical constraint on the interpretation of a warning. A model can identify the highest-risk pair correctly even when every permitted hold is too short to help. In that case the result remains informative for prediction, but a decision rule based only on score may consume time without restoring the connection.
The contribution of this study is to examine these two questions using the same definitions across historical tests, a short prospective check and a separate simulation. The literature comparison in Table 3.1 identifies what each research tradition contributes to this design. Differences in outcomes, information sets and operating conditions prevent a numerical ranking of the published methods against this study’s classifier.""",lead=20.5)
end()
start(23)
para('Table 3.1. Literature comparison register',bold=True)
grid([152,B-152],[
['Publication','Relevance to the experimental design'],
['Goverde (2010)','Timetable propagation motivates the distinction between local timing and effects on later services.'],
['Dollevoet et al. (2012)','Passenger rerouting broadens the objective beyond preserving a specific scheduled transfer.'],
['Lemnian et al. (2014)','Early disposition decisions require information before the event being predicted.'],
['Corman and Kecman (2018)','Bayesian updating offers a comparison with fixed-time schedule prediction.'],
['Oneto et al. (2018)','Large railway datasets raise questions of input availability and forecast targets.'],
['König (2020)','Waiting decisions trade connection protection against potential delay propagation.'],
['König and Schön (2021)','Capacity constrains the use of alternative services.'],
['Cats and Hijner (2021)','Passenger delay cascades require journey information beyond local train times.'],
['Dekker (2021)','Geographic variation motivates tests at other stations.'],
['Spanninger et al. (2022)','Train-delay prediction approaches differ in horizon and information requirements.'],
['Li et al. (2024)','A heterogeneous graph represents interactions beyond the station summaries used here.'],
['Daniotti et al. (2024)','Systemic risk motivates an explicit caveat about delay propagation beyond a single departure.'],
['Johansson and Peterson (2024)','Platform allocation affects interchange reliability. A platform category omits walking distance.'],
['Ahmadi, Ludwig and Leopold (2026)','Multi-leg arrival prediction incorporates feasibility into a broader journey outcome.'],
['Stratil-Sauer and Breyer (2026)','Combining transfer reliability and journey delay requires a more detailed outcome model.']],10.5,13.3,5.5)
para('The register summarises methodological relevance. Coverage of the full text varies across publications. The experimental results in Chapters 4–6 come from the project data and code.',10.6,14.4)
end()
start(24,4,'Approach and research methodology')
prose("""#4.1 Design and data provenance
The historical analysis uses public Deutsche Bahn timetable records compiled by piebro (n.d.). The archive separates plans from changes. The January 2025 files contain 2,180,611 plan records and 4,031,268 changes. The February files contain 2,010,079 plan records and 3,705,154 changes. Each plan file has 26 columns and each change file has 41. The four local file sizes and SHA-256 digests match the public archive metadata. Appendix C records the sources and transformations.
The analysis first pairs regional services at a common station. The scheduled interval determines candidate eligibility. Historical timetable snapshots provide the predictors available at the specified warning cutoff. Later reported times determine whether the transfer falls below the five-minute requirement. An absent update leaves the timing uncertain.
A separate prospective pilot used the public DB IRIS Timetables service on 17 December 2026. Scores were recorded before scheduled arrivals and checked against station reports retrieved later. The same fitted Random Forest, feature definitions and threshold were used without retraining. Section 5.9 reports the results and Appendix C describes the checks.
Both analyses use reported train times. A later update can still contain an estimate. The holding experiments change departure times arithmetically and leave incoming times fixed. The resulting difference measures how many reported gaps meet the assumed minimum under that scenario. No passenger-level record enters the analysis.""",lead=17.9,space=10)
end()
start(27)
prose("""otherwise. The code leaves excluded pairs unlabelled. Of 270,170 January candidates, 244,891 had eligible timing outcomes, 20,412 showed cancellation evidence, 4,690 had uncertain timing, 132 lacked outcomes and 45 fell outside the delay limits. Among eligible pairs, 13,934 had a gap below five minutes and 230,957 met the assumed minimum.
Two filters affect interpretation. Reliable timing updates may be more common for some services than for others. A schedule must also have been available at the prediction cutoff. The supervised sample therefore represents only a subset of the eligible outcomes. Phases 8 and 9 document the outcome distribution and the sensitivity to alternative transfer requirements.
#4.3 Network construction
Phase 10 constructed a directed service graph from 346,288 usable regional events recorded from 1 to 7 January 2025. Using a period before the supervised partitions limits the risk of carrying information about later movements into graph features. The procedure grouped event identifiers by trip and ordered their stops by sequence. Observed movements between stations generated directed edges and their frequencies.
The graph contains 131 station identifiers and 474 directed edges. Consecutive recorded stops can be separated by unobserved stops. The edges therefore describe service connectivity. Figure 4.2 illustrates this distinction.
The graph features include incoming and outgoing degree, normalised degree centralities, betweenness, PageRank, incoming and outgoing service frequencies and historical station event counts. Availability indicators identify pairs for which the relevant station or upstream attributes could be matched.""",lead=18.9)
end()
start(35)
prose("""The historical cohorts contain 10,468, 70,898 and 562,207 pairs, respectively. Their sum of 643,573 counts transfer opportunities across the three evaluations. The additional-station comparison changes the period as well as the location relative to the January test. Prevalence, coverage and station composition can affect the results. The primary model remained fixed across these evaluations.
#4.9 Ethics and reproducibility
The empirical inputs were publicly accessible schedules, station reports and published aggregates. The study used no passenger identifiers, individual itineraries or private operator records. The prospective scores stayed on the research computer. There was no passenger recruitment, contact with travellers, dispatch instruction or physical intervention.
The GISMA Dissertation Module Handbook addresses secondary-data ethics review in Section 5 and permitted AI use in Section 6. Public access to a dataset establishes neither university clearance nor permission to use AI in assessment. The available documentation did not establish those permissions. The unsigned declaration describes the assistance used.
The project retains source hashes, processing reports, feature definitions and a model registry. The original fitted classifier and its 15 predictors reproduced the archived January classifications. The December pilot separately retained raw XML, receipt times, prediction logs and outcome checks. Appendix B identifies these materials. The historical pipeline was not independently rerun from start to finish.
The public records used in both periods support comparisons of timing risk. No direct estimate of the number of people helped by an operational change can be derived from these inputs.""",lead=19.45)
end()
start(46)
prose("""for this dataset. At 30 minutes the available sample is smaller, and at 45 minutes it supports exploratory analysis only. No pair had the required information at 60 minutes. Figure A.16 shows the native cohorts, whose composition and prevalence vary by horizon.""",lead=16.5)
para('Table 5.2. Prediction horizon coverage',size=11.6,bold=True,space=6)
grid([87,78,90,75,B-330],[['Horizon','Train','Validation','Test','Test coverage'],['15 min','27,663','9,022','10,468','100.00%'],['30 min','9,225','2,909','3,663','34.99%'],['45 min','1,253','457','519','4.96%'],['60 min','0','0','0','0.00%']],10.6,12.0,4)
assert pos>518,pos
pos=210
para('Figure 5.7. Matched-cohort average-precision differences at earlier prediction cutoffs.',size=11,lead=14.5,align=TA_LEFT)
para('Figure 5.7 shows zero differences in average precision to the stored precision on matched samples. At 45 minutes the matched test set contains just 519 pairs, compared with 3,663 at 30 minutes. Equivalent rankings among comparable pairs can therefore coexist with a substantial loss of coverage.',lead=17.9)
end()
start(55)
para('bound for these twelve policies on the observed February cohort. It describes a change in timing feasibility under the assumed holds. The replay reuses the original February evaluation sample and leaves network costs unmeasured. Figure A.20 compares the associated holding budgets.',lead=17.6)
para('A separate calculation applied the January validation target at each station. Seven of the twelve policies met the pooled target. Only four met it at every station. The fixed three-minute rule restored 2,735 of 6,624 short gaps (41.29%) and met the 3.75-minute target at all three stations. The timetable rule slack_4_10 restored more gaps overall but required a mean 3.91 minutes per departure at Hannover. These are descriptive checks of previously selected policies.',lead=17.6)
para('Table 5.5. Historical replay policy results',bold=True,space=6)
historic=readcsv(ROOT/'PHASE_24B_HISTORICAL_REPLAY'/'historical_policy_metrics.csv')
grid([109,81,94,83,B-367],[['Rule','Gaps restored','Restored (%)','Hold (min)','Pooled target']]+[[('No extra hold' if item['family']=='none' else item['policy']),f"{int(item['preserved_connections']):,}",f"{float(item['reduction_pct']):.2f}",f"{int(float(item['total_holding_minutes'])):,}",'Exceeded' if item['budget_exceeded']=='True' else ('Reference' if item['family']=='none' else 'Met')] for item in historic],10.7,13.4,5.2)
para('The denominator is 6,624 timing failures in the original three-station cohort. Each simulated hold is counted once per local departure. The last column compares the mean additional minutes with the policy-specific budget.',size=10.6,lead=14.2)
end()
start(56)
pos=481
para('Figure 5.12. Historical timing replay of preservation against added local holding time.',size=11,lead=14.4,align=TA_LEFT)
para('The risk-only rule restored 3,470 gaps (52.39%) but exceeded its pooled target. The timetable rule restored 3,209 (48.45%) within the pooled target while exceeding a local one. Five of twelve selected policies exceeded their pooled targets.',lead=16.8,space=10)
head('5.9 Prospective test using public station reports')
prose("""On 17 December 2026 the model scored 84 pairs at the three original stations. The first batch was locked at 18:30 Central European Time. The 16 incoming stops were due between 18:49 and 19:46. Later reports allowed evaluation of 82 pairs. A cancelled departure excluded two. The model missed all three reported gaps below five minutes and raised 27 false alerts. Average precision was 0.049, compared with 0.175 for ranking shorter scheduled transfers first.
A second batch was designed after early results from the first were known. It involved different pairs but shared five station events. Of 31 scored pairs, 28 had eligible outcomes. The model detected the single short gap and raised ten false alerts. This exploratory result cannot establish reliable performance.
The subsequent replay used all twelve existing policies. None restored the three primary gaps. Three rules restored the one short gap in the exploratory sample at different costs. Appendix C gives the calculations and explains why passenger effects remain unknown.""",lead=16.7,space=7)
end()
start(57,6,'Conclusion and future research')
prose("""#6.1 Answers to the research questions
*RQ1. Connection vulnerability and recovery
In January, the fraction of reported gaps below five minutes fell from 28.90% for scheduled intervals of five to ten minutes to 0.42% for intervals above 45 and up to 60 minutes. In the controlled five-minute delay scenario, 1,922 of 10,468 test pairs became infeasible. Among the 1,762 with a comparable later departure, the median scheduled gap was 60 minutes. This measures potential exposure to a long wait. The actual waiting time of passengers was unobserved.
*RQ2. Incremental predictive value
The upstream-schedule Random Forest achieved AP of 0.3938 and ROC AUC of 0.8281 on the chronological January test cohort. The paired AP interval for the comparison with the timetable baseline included zero. Some configurations, particularly logistic regression and XGBoost, benefited from upstream schedule information. The results provide limited support for adding static station attributes in a three-station training sample.
*RQ3. Warning horizons and transferability
The 15-minute cutoff supported the largest sample. Matched comparisons at earlier cutoffs yielded nearly identical rankings where the inputs remained unchanged, while coverage fell sharply. No pair qualified at 60 minutes. The original model retained similar pooled ranking performance in February at the three original stations.""",lead=17.25,space=8)
end()
start(58)
prose("""At additional stations, precision fell to 6.87% despite a ROC AUC of 0.8213 and recall of 89.23%. In the primary live batch, every alert occurred at Hannover or Hildesheim, while all three short gaps were at Göttingen. This result identifies a practical failure of the fixed threshold on that evening. Two of the three short gaps shared an arrival, so the evidence comes from very few distinct disruptions.
*RQ4. Preservation and holding cost
In the controlled five-minute arrival-delay experiment at a mean holding target of 3.75 minutes, the hybrid rule restored 1,730 of 1,922 infeasible pairs. It matched the risk-only count with 420 fewer holding minutes. On the February replay, the most effective policy that met its assumed target at every station restored 2,735 of 6,624 short gaps (41.29%). A more generous timetable rule met its pooled target while exceeding a local one.
The prospective records explain one reason why historical estimates can be misleading in a different sample. The three short gaps in the primary pilot required nine, fifteen and twenty-six extra minutes to reach the minimum. The longest permitted hold was five minutes. Even perfect identification of those three pairs could not have restored their timing feasibility under the tested rules.
#6.2 Research contribution and implications
The study evaluates forecasts and possible decisions against a common timing definition. It demonstrates that useful ranking on historical data, reliable threshold behaviour in another setting and a feasible response to an alert are separate empirical questions.""",lead=19.3)
end()
start(59)
prose("""The distinction between predicting and acting can be seen in the later Hannover case. The model flagged a pair with a twelve-minute scheduled interval. The later reports left one minute. A four-minute hold was sufficient arithmetically, but applying the timetable rule throughout that sample would have required four holds and sixteen additional departure minutes. The rule also affected three departures at Hildesheim without restoring another observed gap.
This distinction places the results alongside the passenger-oriented delay management work discussed in Section 3.4. The value of a decision depends on passenger demand, the alternatives available to travellers, and constraints on the held service. These quantities cannot be recovered from station timetables alone.
#6.3 Limitations
The outcome is a timing convention. A connection between two trains can be feasible for some travellers and infeasible for others. The archive identifies no intended journeys, walking durations, abandoned trips or completed boardings. Reported event times can still be estimates. Cancellations and unreliable updates were excluded from the binary label, even though cancellations may cause severe disruption.
The model is also conditional on timetable availability. In the original January analysis only 47,153 of 244,891 eligible timing outcomes entered the supervised sample. The archived upstream schedule fields were missing for 62.88% of training records. A static service graph represents observed movements during the reference period, leaving physical infrastructure and the propagation of new delays outside the model.""",lead=20.0)
end()
start(60)
prose("""The original chronological test covered five dates. Its reuse in later exploratory comparisons limits the independence of those analyses. The February evaluation spans one additional month. Two Hamburg identifiers account for a large portion of the geographical test. Variation in prevalence and data selection complicates comparisons of average precision.
The live sample covered one evening, with 24 distinct evaluable departures in the primary batch. The model used schedule predictors and did not update its scores in response to emerging delays. A second comparison used changed times as a separate benchmark. Its design followed a review of early results, limiting what it can establish about future performance.
The simulated policies add minutes to reported departures, keep arrivals fixed and assume that departure status is available at the decision time. They omit platform conflicts, crew and rolling-stock constraints, onward connections and effects on passengers already on board. Actual services may already reflect operational decisions. No claim about the net benefit of holding trains follows from this replay.
#6.4 Future research and concluding statement
A larger evaluation could use the same public plan and change feeds over multiple weeks. It should specify stations, dates, eligibility, missing-data handling and comparisons before collecting outcomes. Sampling across peak periods, weekends and disruption levels would help establish whether the poor detection on 17 December was typical. Separate development dates would be needed for threshold adjustment or recalibration.""",lead=20.25)
end()
start(61)
prose("""Three design choices would make the next public-data evaluation more informative. First, record the information available at the warning deadline for every candidate, including cases with no usable update. This would establish both the opportunity to issue a warning and the share of warnings that can subsequently be checked.
Second, compare the frozen schedule model with a simple ranking by scheduled transfer time and a separate rule based on reported changes. The latter can abstain when reports are incomplete. Reporting its accuracy only on the subset with changed times would hide the services for which it cannot issue a decision.
Third, distinguish the value of an alert from the feasibility of the proposed response. A rule limited to five minutes cannot help a transfer that needs nine additional minutes. Comparing the distribution of required holds with the policy cap makes that limit measurable even without an intervention.
*Conclusion
Public timetable data support a reproducible study of transfer risk and the timing consequences of local holding rules. Historical performance did not guarantee reliable alerts in live service. The prospective pilot demonstrated the ability to record predictions in advance, and its negative primary result is a reason to withhold operational recommendations.
The question of actual passenger benefit remains open. Answering it would require information about intended and completed transfers and a credible comparison of service with and without the intervention. The public data analysed here provide no such comparison.""",lead=20.6)
end()
start(62)
para('Table 6.1. Limitations and future validation',bold=True)
grid([182,B-182],[['Limitation','What a later evaluation would need'],['No observed passenger journeys','Evidence of intended transfers, completed boardings and final journey outcomes.'],['Reported times can be estimates','Independent confirmation of physical arrival and departure events.'],['Earlier warning reduces coverage','Measurements of schedule and update availability at each cutoff, including abstentions.'],['Five January test dates and one live evening','Predefined dates covering several weeks, diverse service conditions and more distinct disruption events.'],['Station features and population shift','Additional development stations and a separate geographical test with station-level reporting.'],['Fixed threshold and uncalibrated scores','Calibration on an independent development sample, followed by prospective assessment at a frozen threshold.'],['Local holds with no propagated effects','Feasible operating decisions, platform conflicts, capacity, affected passengers and downstream delays.'],['No implemented intervention','A credible comparison of actual outcomes under the intervention and ordinary service.']],11.4,16.5,8)
para('Repeated station reports improve the evidence for timing, but they cannot recover the choices or outcomes of an individual traveller. Passenger-weighted statistics published for other service types are kept separate in Appendix C.',lead=18.8)
end()
rawrefs=old.pages[70].extract_text().split('Ahmadi, E.',1)[1].rsplit('\n63',1)[0]+'\n'+old.pages[71].extract_text().split('Administrative sources')[0]
rawrefs=re.sub(r'piebro \(n\.d\.\).*?14 December 2026\)\.', '',rawrefs,flags=re.S)
citations=re.findall(r'(.*?)\s*(https://doi.org/\S+)',('Ahmadi, E.'+rawrefs).strip(),re.S)
assert len(citations)==15,len(citations)
for n,records in [(63,citations[:8]),(64,citations[8:])]:
    start(n,heading='References' if n==63 else 'References (continued)')
    for t,u in records:
        if u.endswith('2022.100312'):
            ref('piebro (n.d.) Deutsche Bahn Train Data. Monthly timetable plans and changes, January and February 2025. Hugging Face. Based on Deutsche Bahn data, CC BY 4.0. Accessed 17 December 2026.','https://huggingface.co/datasets/piebro/deutsche-bahn-data')
        ref(' '.join(t.split()),u)
    if n==64:para('The public railway feeds, methodological documentation and parliamentary statistics used in the supplementary evaluation are listed with their source links in Appendix C, p. 87. The programme requirements refer to the GISMA Dissertation Module Handbook, Sections 4–6.',10.9,14.4)
    end()
start(82,heading='Appendix B - Evidence and reproducibility')
para('Table B.1. Source and evidence register',bold=True)
grid([152,B-152],[['Material','Purpose and availability'],['Public rail data','Monthly plans and changes for January and February 2025. All four files were available for the source checks in Appendix C.'],['Historical processing','Numbered project scripts and processing reports establish the event, pairing, eligibility and prediction rules.'],['Fitted model','C_upstream_schedule__Random_Forest. The original model and registry were available locally. No retraining was required for the prospective tests.'],['Prediction evidence','The project’s Phase 23 exports contain selection counts, chronological and external metrics, and the original figure inventory.'],['Holding rules','The 12 Phase 20 policies were selected using the validation sample. Phase 24B records February results by departure and station.'],['Prospective evidence','Local copies of plan and change XML, receipt logs, frozen forecasts, checksums and a separate evaluation table for each batch.'],['Public passenger context','The German government’s published figures concern other populations and are used only for context.'],['Institutional documents','GISMA dissertation handbook and supplied thesis template. The declaration is unsigned.']],10.8,14.1,5)
prose("""*Reproduction and scope
The local model file has SHA-256 digest""",size=11.4,lead=16.7,space=4)
para(rd(PILOT/'protocol.json')['hashes']['frozen_model'],10.4,14,9,align=TA_LEFT)
para('A repeat score calculation for the 10,468 January test pairs reproduced every stored classification. Independent reconstruction of the 84 primary pilot rows matched all 1,260 predictor values and every alert. These checks cover model consistency and recorded inputs. They do not establish completeness of the public reports or actual passenger outcomes.',11.4,16)
para('The local project contains modelling artefacts and derived results. The empirical railway inputs are publicly accessible. No private passenger data, booking records or operator intervention logs were used.',11.4,16)
end()
start(83,heading='Appendix C - Public data, live predictions and policy replay')
head('C.1 Data sources and information timing')
para('The historical analysis uses monthly public plan and change files from the piebro archive of Deutsche Bahn records. The row counts below were read from Parquet metadata. Local lengths and SHA-256 hashes were checked against the public file listings. The digest prefixes identify the versions analysed.',lead=17.7)
para('Table C.1. Public archive inputs',bold=True,space=5)
grid([117,91,92,B-300],[['Period','File type','Rows','SHA-256 prefix']]+[[t,f,f'{k:,}',d[:16]] for t,f,k,d in public_inputs],11.2,14.9,5.7)
prose("""The historical pipeline filtered station events, constructed regional service pairs and derived transfer times, upstream attributes and model inputs. The December pilot separately captured 26 public IRIS plan snapshots, including 17 used to reconstruct earlier stops. No API credentials, passenger accounts or operator-restricted datasets were used to obtain these inputs.
Scheduled arrivals at Hannover Hbf, Hildesheim Hbf and Göttingen were eligible from 18:49 inclusive to 19:49 exclusive on 17 December 2026, Central European Time. The two trips had to differ. The scheduled interval had to lie between five and sixty minutes. The original regional category names were retained. Unrecognised categories were omitted. The pilot also required known planned platforms and an unambiguous approach path.
The last required schedule reached the local machine before the forecast cutoff for every pair. The primary file closed at 18:30:07, between 18.88 and 75.88 minutes before the scheduled arrivals. Fifteen minutes was the minimum lead requirement. The logs distinguish the actual scoring time from that deadline. Locally recorded hashes support integrity checks but cannot independently certify the computer clock.""",size=11.65,lead=17.3)
end()
start(84,heading='C.2 Primary prospective evaluation')
prose("""The model retained all 15 schedule predictors and the original decision threshold of 0.1895913412, rounded here for display. It scored 84 pairs involving 16 incoming and 25 outgoing stops. The software logged alerts without sending them to operational staff or passengers. Later updates were used only to assign timing outcomes.
The collector received 53 of 54 expected station reports, including the initial check after scoring. A Hannover request timed out at 20:01. The last reports arrived at 21:21. For each stop, the analysis matched the station identifier, complete event identifier and arrival or departure role. The request, server and receipt times each had to reach the later of the scheduled and reported event times. Signed delays were limited to −10 through +180 minutes. Missing times remained unknown. A cancelled departure at Göttingen excluded two pairs.""",size=11.55,lead=16.5)
para('Table C.2. Primary pilot results by station',bold=True,space=6)
grid([111,54,60,74,63,B-362],[['Station','Scored','Tested','Short gaps','Detected','False alerts']]+[[name,v['locked'],v['eligible'],v['positive'],v['tp'],v['fp']] for name,v in list(s['by_station'].items())+[('Overall',s['all'])]],10.7,14.1,5.4)
prose("""The 82 evaluable pairs gave 52 true negatives, 27 false positives, three false negatives and no true positives. Precision, recall and F1 were all zero. Average precision was 0.049 and ROC AUC was 0.519. With shorter scheduled transfers ranked first, the corresponding values were 0.175 and 0.897. Only three of the 82 pairs were positive. Two shared a delayed arrival. The comparison cannot support a general claim of superiority.
Only 22 pairs also met the earlier archive-hour availability convention. None had a reported gap below five minutes. This subset excluded Göttingen, so it cannot establish whether the two rankings discriminate among the cases of concern. The main batch used actual receipt times, which allowed schedules already available to the forecaster to enter the test.""",size=11.4,lead=16.7)
end()
start(85,heading='C.3 Exploratory check with a live update rule')
prose("""After the first two short transfers appeared at Göttingen, an additional comparison examined the contribution of contemporaneous changes. Its design was recorded before the later arrivals. The additional observations were analysed separately because the question followed inspection of the first batch and five station events were shared.
The software screened all three stations for incoming services due from 20:12 to just before 21:00, with departures before 21:00. Hannover contributed 21 pairs and Hildesheim ten. No Göttingen pair qualified. The model forecasts and comparison decisions were locked at 19:53:41. A separate rule used the 19:51 station update to flag reported transfer intervals below five minutes. It abstained on nine pairs with insufficient usable information. The original model continued to use schedules alone.""",size=11.8,lead=17.3)
para('Table C.3. Separate exploratory comparison',bold=True,space=6)
grid([160,64,61,83,B-368],[['Method and sample','Scored','Tested','True alerts','False alerts'],['Random Forest, full batch',31,28,1,10],['Random Forest, shared pairs',22,22,1,8],['Update rule, shared pairs',22,22,0,0]],10.8,14.4,6.2)
prose("""A single cancelled incoming service at Hildesheim excluded three pairs. On the full evaluable sample, the Random Forest detected the sole short gap and produced 10 false alerts. Precision was 1/11 or 9.09%. A recall of one out of one is too imprecise to establish reliable detection. The last two rows compare the same 22 pairs. The update rule missed the only short gap.
At Hannover, train 83480 was due at 20:12 and train 82833 was due to depart at 20:24. The 19:51 update still allowed eight minutes to change trains. Later reports placed arrival at 20:23 and departure at 20:24. The Random Forest had flagged the pair. One correct warning cannot reverse the negative primary result, and no records show how many travellers intended to make this connection.""",size=11.8,lead=17.3)
end()
start(86,heading='C.4 What the holding rules could change')
prose("""This post-hoc replay applied the twelve policies previously selected on January validation data. Each batch was analysed separately, using the same no-extra-hold reference. The decision time was five minutes before scheduled departure. A train reported as having already left by then could receive no additional hold.
For each local departure the rules used the highest sampled risk score, the smallest scheduled slack, or both. The simulation added the prescribed minutes once to the departure. The required extra time for a short gap is five minutes minus that gap. A negative interval indicates that the departure was reported before the arrival.""",size=11.7,lead=17.3)
para('Table C.4. Simulated holds and reported gaps',bold=True,space=6)
grid([112,80,82,82,B-356],[['Sample and site','Incoming','Outgoing','Gap (min)','Needed (min)']]+[[('Göttingen' if row['batch']=='primary' else 'Hannover'),row['arrival_number'],row['departure_number'],str(int(float(row['reported_transfer_minutes']))).replace('-','−'),int(float(row['minimum_extra_minutes_for_5']))] for row in readcsv(POL/'short_transfers.csv')],10.7,14.6,5.4)
prose("""All three primary shortfalls exceeded the five-minute cap. None of the policies restored any of them. In the separate Hannover case, the one-minute gap reached five minutes with four additional minutes. Three of the twelve policies restored this gap.
The timetable rule slack_4_10 added four minutes to each of four departures. One was at Hannover and three were at Hildesheim. It consumed 16 train-minutes and met the study’s mean holding targets at both stations. Two risk-based rules, risk_5_2 and risk_5_0, consumed 45 and 50 train-minutes respectively. Both exceeded their pooled targets. All three rules restored the same single gap.
A second calculation grouped the inputs by departure and reproduced the number of held trains, added minutes and restored gaps for both batches. These are simulated changes to recorded timings. No train was actually held by this project, and the analysis cannot measure passenger-minutes saved or lost.""",size=11.6,lead=17.1)
end()
start(87,heading='C.5 Passenger evidence and public sources')
prose("""The German government’s reply to parliamentary question 5 in Drucksache 21/2573 reports a passenger-weighted connection success rate of 81% for transfers between DB Fernverkehr services at Hannover Hbf in 2024. The response states that DB InfraGO lacked information on missed passenger connections in regional rail. The long-distance rate cannot serve as a regional control group. The table gives no corresponding rate for Göttingen or Hildesheim.
The same reply reports 143,998 daily travellers at Hannover Hbf and 23,514 at Göttingen in 2024 (question 12). Hildesheim is outside that table’s five listed stations for Lower Saxony. Counts of station users include people who do not transfer. Multiplying them by a failure rate would mix populations and create an unsupported estimate. LNVG’s methodological note explains why counts alone miss transfer behaviour.""",size=11.5,lead=16.4)
head('Public data and documentation')
ref('Deutscher Bundestag (2025) Qualität und Verlässlichkeit des Schienenverkehrs an Verkehrsknoten. Federal government reply, 21/2573, 4 November, pp. 5 and 7–8.','https://dserver.bundestag.de/btd/21/025/2102573.pdf')
ref('Landesnahverkehrsgesellschaft Niedersachsen (n.d.) Datenerhebung und Berechnung. Passenger counting and survey methods.','https://www.lnvg.de/spnv/verkehrsnachfrage/datenerhebung-berechnung')
ref('Deutsche Bahn / DB InfraGO AG (n.d.) IRIS Timetables. Public plan and full-change XML captured 17 December 2026. The study filtered, matched and aggregated the station records.','https://iris.noncd.db.de/iris-tts/timetable/')
ref('Deutsche Bahn API Marketplace (n.d.) Timetables. Product and licence information.','https://developers.deutschebahn.com/db-api-marketplace/apis-test/product/228354')
ref('Highsource (n.d.) IRIS Timetables schema mirror. The changed time attribute can represent an estimate or a reported actual time.','https://github.com/highsource/iris-tts-rest/blob/master/iris-tts-rest-swagger-v1.yaml')
ref('piebro (n.d.) Deutsche Bahn Data. Collection and monthly processing documentation.','https://github.com/piebro/deutsche-bahn-data')
ref('Creative Commons (n.d.) Attribution 4.0 International. The railway inputs were transformed as described in Section 4.1 and this appendix. Web records checked 17 December 2026, CET.','https://creativecommons.org/licenses/by/4.0/')
end()
c.save();buf.seek(0)
layer=PdfReader(buf)
assert len(PAGES)==len(set(PAGES))==len(layer.pages)
newpages=dict(zip(PAGES,layer.pages))
w=PdfWriter()
for phys in range(1,96):
    n=phys-8
    if n not in newpages:
        p=old.pages[phys-1]
    elif n in [7,46,56]:
        p=old.pages[phys-1]
        m=re.findall(rb'[\d.]+ 0 0 [\d.]+ [\d.]+ [\d.]+ cm\s*/Im[^ ]+ Do',p.get_contents().get_data())
        assert len(m)==1
        g.replace(p,b'q\n'+(b'1 0 0 1 0 73 cm\n' if n==7 else b'')+m[0]+b'\nQ\n')
        p.merge_page(newpages[n])
    elif phys in [1,2,3,6]:
        p=g.template_base(phys-1)
        p.merge_page(newpages[n])
    else:p=newpages[n]
    if '/Annots' in p:del p['/Annots']
    pg=w.add_page(p)
    if n in newpages:pg.compress_content_streams()
w.set_page_label(0,7,style=PageLabelStyle.LOWERCASE_ROMAN,start=1)
w.set_page_label(8,len(w.pages)-1,style=PageLabelStyle.DECIMAL,start=1)
for i,t in enumerate(['Title page','Abstract','Declaration of Originality','Acknowledgments','Dedication','Contents','List of Figures','List of Tables and Abbreviations']):w.add_outline_item(t,i)
for label,n,level in nav:
    if isinstance(n,str):continue
    if not level:parent=w.add_outline_item(label,g.find_index(n),is_open=False)
    else:w.add_outline_item(label,g.find_index(n),parent=parent)
for n in range(84,88):
    t={84:'C.2 Primary prospective evaluation',85:'C.3 Exploratory comparison',86:'C.4 Policy replay',87:'C.5 Passenger evidence and public sources'}[n]
    w.add_outline_item(t,g.find_index(n),parent=parent)
for i,rect,n in g.links:w.add_annotation(i,Link(rect=rect,target_page_index=g.find_index(n),fit=Fit.fit()))
for n,rect,url in uri:w.add_annotation(g.find_index(n),Link(rect=rect,url=url))
w.add_metadata({'/Title':title+' — '+subtitle,'/Author':g.name,'/Subject':'M599 • Research copy • AI-assisted • Unsigned declaration'})
fname='Researcher_STUDENT_ID_Public_Data_Review.pdf'
aname='Researcher_STUDENT_ID_Public_Data_Abstract.pdf'
w.write(WORK/fname)
one=PdfWriter()
one.add_page(w.pages[1])
one.set_page_label(0,0,style=PageLabelStyle.LOWERCASE_ROMAN,start=2)
one.add_metadata({'/Title':title+' — Abstract','/Author':g.name})
one.write(WORK/aname)
report=PdfReader(WORK/fname)
pp=[p.extract_text() for p in report.pages]
print('bottom positions',bottoms)
print('pages, main chapter words, abstract',len(pp),sum(len(t.split()) for t in pp[8:70]),len(abstract.split()))
print('links',len(g.links),len(uri))
assert len(pp)==95 and len(set(re.findall(r'https://doi.org/\S+',pp[70]+pp[71])))==15
assert pp[1]==PdfReader(WORK/aname).pages[0].extract_text()
assert all(t.strip() for t in pp)
assert all(report.page_labels[i]==str(i-7) for i in range(8,95))
assert all(t in pp[0] for t in [g.name,g.course,g.student]) and 'For everyone whose journey' in pp[4]
for k in ['No prospective real-time validation','Not available in current container','the student must read','The proposed questions remain','the student should','not available in the accessible archive']:assert k not in ' '.join(' '.join(pp).split()),k
assert all(t in pp[5] for t in ['5.9','Appendix C']) and 'C.4.' in pp[7]
print('text checks passed')

