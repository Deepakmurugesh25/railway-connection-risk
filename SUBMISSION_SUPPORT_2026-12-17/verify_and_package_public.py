from pathlib import Path
from pypdf import PdfReader
import pypdfium2 as pdf
import re,csv,json,hashlib,zipfile,io
import numpy as np
root=Path.cwd()
w=root/'tmp/pdfs/public_data_draft'
out=root/'output'
full=next(w.glob('*Review.pdf'))
abstract=next(w.glob('*Abstract.pdf'))
p=PdfReader(full);a=PdfReader(abstract)
assert len(p.pages)==95 and len(a.pages)==1
ptexts=[pg.extract_text() for pg in p.pages]
assert ptexts[1]==a.pages[0].extract_text()
links=0
for pg in p.pages:
 for ann in pg.get('/Annots',[]):
  mark=ann.get_object()
  if '/Dest' in mark:
   target=mark['/Dest'][0].get_object()
   assert target['/Type']=='/Page'
   links+=1
  if '/A' in mark:assert mark['/A']['/URI'].startswith('https://')
assert links==117
reader=pdf.PdfDocument(full)
assert len(reader)==95
for i in range(len(reader)):
 page=reader[i]
 im=page.render(scale=.38).to_pil().convert('L')
 ar=np.array(im)
 assert int((ar<170).sum())>110,i
 page.close()
reader.close()
def hashit(b):return hashlib.sha256(b).hexdigest()
def load(p):return json.loads(p.read_bytes())
def save(f,b):
 with f.open('xb') as fd:fd.write(b)
pilot=root/'PHASE_25_IRIS_PILOT_20261217'
extra=pilot/'exploratory'
rep=pilot/load(pilot/'latest.json')['report']
sim=root/'LIVE_PILOT_POLICY_REPLAY_20261218'
assert load(rep/'independent_check.json')['ok']
assert '81%' in ptexts[-1]
assert 'No train was actually held' in ' '.join(ptexts[-2].split())
rawlist=[]
for f in (root/'DATASETS').rglob('*.parquet'):
 name='plan' if 'PLAN' in str(f) else 'change'
 ym='2025-01' if '2025-01' in f.name else '2025-02'
 item='monthly_processed_data_'+name+'/data-'+ym+'.parquet'
 rawlist.append([ym,name,'https://huggingface.co/datasets/piebro/deutsche-bahn-data/blob/main/'+item,f.stat().st_size,hashit(f.read_bytes())])
manifest=io.StringIO()
cw=csv.writer(manifest)
cw.writerow(['month','type','public_file','bytes','sha256'])
cw.writerows(sorted(rawlist))
assert len(rawlist)==4
files={'Archive_files.csv':manifest.getvalue().encode('utf-8-sig')}
for f in [full,abstract]:files[f.name]=f.read_bytes()
for parent,folder,names in [
(pilot,'Primary',['protocol.json','inputs.csv','predictions.csv','predictions_lock.json','live_features_audit.json','independent_check.py','exclusions.json']),
(rep,'Primary',['summary.json','kit_verification.json','all_pairs.csv','evaluation.csv','sources.csv','independent_check.json','supplement.json','departure_clusters.csv']),
(extra,'Exploratory',['design.json','new_lock.json','new_inputs.csv','new_predictions.csv','result.json','followup.csv','benchmark_sources.json','kit_verification.json','evaluation.csv']),
(sim,'Simulated_holds',['short_transfers.csv','audit.json','policy_results.csv','station_results.csv','Transfer_Evaluation.pdf','replay.py']),
(root/'PHASE_24B_HISTORICAL_REPLAY','Historical',['historical_policy_metrics.csv','historical_station_metrics.csv']),
(root/'PHASE_23_EXTENDED_FINAL_RESULTS','Historical',['primary_model_comparison.csv','five_minute_policy_comparison.csv']),
(root/'PHASE_20_INTERVENTION_OPTIMISATION','Historical',['validation_selected_policies.csv'])]:
 for name in names:
  files[folder+'/'+name]=(parent/name).read_bytes()
files['Read_me.txt']=('''Public railway data | Research copy for review
Researcher • STUDENT_ID

The full thesis and the separate abstract use the same text. Section 5.9 and Appendix C cover the live pilot and its limits. All analysis of holding a train was a simulation. The number of passengers helped remains unknown. No private passenger records or account credentials are needed to read the results.

The four source-file hashes correspond to the January and February 2025 plan and change data. Credit Deutsche Bahn via piebro, available under CC BY 4.0. Filtering, feature engineering, matching, aggregation and simulation were performed for this study.
https://huggingface.co/datasets/piebro/deutsche-bahn-data
https://creativecommons.org/licenses/by/4.0/

DB IRIS public XML was collected on 17 December 2026 in Germany. The original XML, exact request times, model and full code remain in the local research folder. A current API call cannot reproduce those historical reports. The CSV and JSON extracts, checksums and offline audit scripts here are supporting evidence. The scripts need the original project layout and dependencies. Read station and event identifiers as text.
https://iris.noncd.db.de/iris-tts/timetable/
https://developers.deutschebahn.com/db-api-marketplace/apis-test/product/228354

The German federal response on rail connections, pp. 5 and 7–8, supplies background only. The 81% statistic concerns DB Fernverkehr connections in Hannover in 2024. The rate cannot supply the missing regional passenger comparison.
https://dserver.bundestag.de/btd/21/025/2102573.pdf
https://www.lnvg.de/spnv/verkehrsnachfrage/datenerhebung-berechnung

The primary and exploratory pilot records are separate. The scripts used the original Random Forest and all 15 features. The second sample was planned after early primary results. The simulation files contain hypothetical times and no evidence of an implemented intervention.

This is an AI-assisted research copy. University ethics clearance and permission for AI use have not been verified. The originality declaration remains unsigned. No emails or submissions were sent. The record checks covered the bibliographic details of all fifteen articles. Full-text verification of each claim remains incomplete.
''').encode('utf8')
audit=dict(pages=len(p.pages),rendered=len(p.pages),internal_links=links,matching_abstract=True,words_estimate_main_chapters=sum(len(t.split()) for t in ptexts[8:70]),count_limit='Local extraction includes tables, captions and page numbers. Turnitin may count differently.',data_scope='Public station plans and updates, public aggregates for context only.',passenger_effect=None,files={n:hashit(b) for n,b in files.items()})
files['Integrity.json']=json.dumps(audit,indent=2).encode('utf8')
compressed=io.BytesIO()
with zipfile.ZipFile(compressed,'w',compression=zipfile.ZIP_DEFLATED) as z:
 for name,b in files.items():z.writestr(name,b)
with zipfile.ZipFile(compressed) as z:
 assert z.testzip() is None
 for name,h in audit['files'].items():assert hashit(z.read(name))==h
paths=[out/'pdf'/full.name,out/'pdf'/abstract.name,out/'Researcher_STUDENT_ID_Public_Data_Evidence.zip']
assert all(not f.exists() for f in paths)
for f,content in zip(paths,[full.read_bytes(),abstract.read_bytes(),compressed.getvalue()]):
 save(f,content)
 assert hashit(f.read_bytes())==hashit(content)
 print(f, f.stat().st_size)
print('Verified',len(files),'files',links,'internal links',audit['words_estimate_main_chapters'],'words')

