from pathlib import Path
import ast, io, re, hashlib, json
from xml.sax.saxutils import escape
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase import pdfmetrics as fm
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_JUSTIFY
from reportlab.platypus import Paragraph
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject, DecodedStreamObject, Fit
from pypdf.constants import PageLabelStyle
from pypdf.annotations import Link

SUP=Path(__file__).resolve().parent
BASE=SUP.parent
SRC=BASE.parent/'THESIS DISSERTATION'/'Thesis_16.pdf'
TPL=BASE.parent/'TEMPLETE FOR THESIS.pdf'
PREV=BASE/'Thesis_16_Template_Aligned_Working_Draft.pdf'
OUT=BASE/'output'/'pdf'
TMP=BASE/'tmp'/'pdfs'/'gisma_layout'
OUT.mkdir(exist_ok=True,parents=True)
TMP.mkdir(exist_ok=True,parents=True)
FULL=OUT/'Researcher_STUDENT_ID_GISMA_Dissertation.pdf'
ONE=OUT/'Researcher_STUDENT_ID_Abstract.pdf'
from matplotlib import get_data_path
MPL=Path(get_data_path())/'fonts'/'ttf'
for alias,ff in [('CM',MPL/'cmr10.ttf'),('CB',MPL/'cmb10.ttf'),('TR','C:/Windows/Fonts/times.ttf'),('TB','C:/Windows/Fonts/timesbd.ttf'),('TI','C:/Windows/Fonts/timesi.ttf')]:
    fm.registerFont(TTFont(alias,str(ff)))
fm.registerFontFamily('TR',normal='TR',bold='TB',italic='TI',boldItalic='TB')
fm.registerFontFamily('CM',normal='CM',bold='CB',italic='CM',boldItalic='CB')
data={k.targets[0].id:ast.literal_eval(k.value) for k in ast.parse((SUP/'assemble_template_aligned_working_pdf.py').read_text(encoding="utf-8")).body if isinstance(k,ast.Assign) and getattr(k.targets[0],"id",None) in ("ABSTRACT","CONTENTS","TITLE","FIGURES","TABLES","KEYWORDS","ABBREVIATIONS")}
template=PdfReader(TPL)
source=PdfReader(SRC)
draft=PdfReader(PREV)
W,H=map(float,template.pages[0].mediabox[2:])
L=56.693
R=W-L
WIDTH=R-L
name='Researcher'
student='STUDENT_ID'
course='MSc Data Science, AI and Digital Business'
supervisor='Supervisor'
title=data['TITLE']
romans=['i','ii','iii','iv','v','vi','vii','viii']
NAV=data['CONTENTS'][-2:]+data['CONTENTS'][:-2]
CHAPTERS={n:s for s,n,d in NAV if type(n)==int and d==0 and s[0].isdigit()}
links=[]
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def replace(page,raw):
    stream=DecodedStreamObject()
    stream.set_data(raw)
    page[NameObject('/Contents')]=stream
def linestring(s,font='TR',size=12):
    return fm.stringWidth(s,font,size)
def text(c,x,y,s,font,size,avail=None,center=False):
    if avail and linestring(s,font,size)>avail:
        size*=avail/linestring(s,font,size)
    c.setFont(font,size)
    if center:
        c.drawCentredString(x,y,s)
    else:
        c.drawString(x,y,s)
def centered(c,y,s,font,size):
    text(c,W/2,y,s,font,size,WIDTH-4,True)
def para(c,body,y,face='TR',size=12,leading=16.5,justify=True):
    sty=ParagraphStyle('copy',fontName=face,fontSize=size,leading=leading,
        alignment=TA_JUSTIFY if justify else TA_LEFT,splitLongWords=False)
    obj=Paragraph(body,sty)
    _,h=obj.wrap(WIDTH,700)
    assert y-h>60,(body,y,h)
    obj.drawOn(c,L,y-h)
    return y-h
def folio(c,s):
    centered(c,26.805,s,'CM',11.955)
def section(c,y,title,indent=L):
    text(c,indent,y,title,'CB',17.2,WIDTH)
def template_base(i):
    p=template.pages[i]
    raw=p.get_contents().get_data()
    if i==0:
        # Keep the university artwork, its original opacity, the official department heading and first rule.
        raw=raw[:raw.index(b'BT\n/F41 24.7871 Tf 91.965')]
    else:
        raw=raw[:raw.index(b']TJ')+3]+b'\nET\n'
    replace(p,raw)
    for k in ['/Annots','/AA']:
        if k in p:del p[k]
    return p
def cover(c):
    split=['Timing-Based Connection Risk','in German Regional Rail:','A Retrospective Machine Learning Study']
    assert ' '.join(split)==title
    centered(c,494.0,split[0],'CB',24.78)
    centered(c,464.1,split[1],'CB',24.78)
    centered(c,434.2,split[2],'CB',21.5)
    c.rect(L,413.1,WIDTH,1.417,stroke=0,fill=1)
    centered(c,379,name,'CB',17.4)
    centered(c,355,student,'CM',14.3)
    centered(c,323.427,'Submitted in partial fulfillment of the requirements for the degree of','CM',14.1)
    centered(c,294.286,course,'CB',17.2)
    centered(c,240.784,'Under supervision of','CM',14.3)
    centered(c,215.629,supervisor,'CB',14.35)
    centered(c,162.127,'December 2026','CM',14.35)
    centered(c,138,'M599 Master’s Dissertation','TR',12.25)
def front(c,i):
    if i==0:
        cover(c)
    elif i==1:
        s=data['ABSTRACT']
        for token in ['The frozen upstream-schedule','In a separate controlled','These are historical']:
            s=s.replace(token,'\n'+token)
        y=638
        for line in s.splitlines():
            y=para(c,escape(line),y,face='CM',size=11.95,leading=15.7)-10
        para(c,'<b>Keywords</b> &nbsp; '+escape(data['KEYWORDS']),y-5,face='CM',size=11.2,leading=15,justify=False)
    elif i==2:
        text(c,L,623,name,'CB',14.2)
        text(c,R-linestring(student,'CM',12.5),623,student,'CM',12.5)
        c.setLineWidth(.45)
        c.line(L,610,R,610)
        section(c,569,'Authorship and AI disclosure')
        y=para(c,'AI assistance was used to develop and edit the manuscript and to prepare the document layout. Section 6 of the M599 Dissertation Module Handbook restricts the use of generative AI in final assignments to the conditions expressly permitted by the assessment guidelines.',550,face='CM',size=11.95,leading=16.5)
        y=para(c,'Permission for this use and ethics approval for the study remain unverified. The candidate has yet to complete the university declaration of originality. This copy is unsigned.',y-13,face='CM',size=11.95,leading=16.5)
    elif i==3:
        s=' '.join(source.pages[1].extract_text().split('Acknowledgements')[-1].split())
        assert s.startswith('I would like to thank')
        para(c,escape(s),638,face='CM',size=11.95,leading=16.5)
    elif i==4:
        para(c,'For everyone whose journey depends on a connecting train.',638,face='CM',size=11.95,leading=16.5,justify=False)
    elif i==5:
        y=643
        for label,n,level in NAV:
            major=level==0
            if major and type(n)==int:y-=2.7
            entry(c,i,label,n,y,'TB' if major else 'TR',10.7 if major else 10.1,16 if level else 0)
            y-=11.35 if major else 10.15
        assert y>45,y
    elif i==6:
        text(c,L,686.318,'List of Figures','CB',24.7871)
        y=640
        for label,n in data['FIGURES']:
            if label.startswith(('Figure 4.1.','Figure 5.1.','Figure A.1.')):y-=6
            f='TR'
            size=10
            if linestring(label,f,size)>WIDTH-35:
                cut=label.rindex(' ',0,85)
                text(c,L,y,label[:cut],f,size)
                links.append((i,(L,y-2,R,y+9),n))
                y-=12
                entry(c,i,label[cut+1:],n,y,f,size,46)
            else:entry(c,i,label,n,y,f,size,0)
            y-=12.05
        assert y>50,y
    elif i==7:
        text(c,L,686.318,'List of Tables','CB',24.7871)
        y=626
        for label,n in data['TABLES']:
            entry(c,i,label,n,y,'TR',11.45,0)
            y-=17.9
        text(c,L,355,'List of Abbreviations','CB',21)
        y=315
        for term,meaning in data['ABBREVIATIONS']:
            text(c,L,y,term,'TB',11.8)
            text(c,L+91,y,meaning,'TR',11.8)
            y-=20
    if i:folio(c,romans[i])
    c.showPage()
def entry(c,i,label,n,y,font,sz,indent):
    x=L+indent
    tag=str(n)
    w=linestring(label,font,sz)
    assert w<WIDTH-29-indent,(label,w)
    text(c,x,y,label,font,sz)
    c.setFont(font,sz)
    c.drawRightString(R,y,tag)
    if (i!=5 or indent>0) and R-x-w>34:
        c.saveState()
        c.setLineCap(1)
        c.setLineWidth(.62)
        c.setDash(.12,3.8)
        c.line(x+w+6,y+.98,R-21,y+.98)
        c.restoreState()
    links.append((i,(L,y-2,R,y+sz-1),n))
def body_overlay(c,page,n):
    raw=page.get_contents().get_data()
    # Remove the old printed folio at the PDF text operator, including the underlying selectable numeral.
    raw,sub=re.subn(rb'[\d.]+ 36\.589 Td /F1 12 Tf[^\n]*',b'',raw)
    assert sub==1,(n,sub)
    folio(c,str(n))
    if n==55:
        raw,sub=re.subn(rb'BT\n258 425\.889 Td /F2 10 Tf[^\n]*\nET',b'%TABLE_HEADER%',raw)
        assert sub==1
        text(c,256,425.89,'Proxy preserved (%)','TB',9.4,83.5)
    h2=[s for s,j,lev in NAV if n==j and lev]
    headRE=rb'/H2<<[^>]*>>BDC\s+q[^\n]*\nBT\s+72\.1 ([\d.]+) Td .*?EMC'
    h2y=[float(y) for y in re.findall(headRE,raw,re.S)]
    assert len(h2y)==len(h2),(n,h2y,h2)
    raw=re.sub(headRE,b'%SECTION_HEADER%',raw,flags=re.S)
    h1pat=rb'/H1<<[^>]*>>BDC\s+q[^\n]*\nBT\s+72\.1 ([\d.]+) Td .*?EMC'
    first=re.findall(h1pat,raw,re.S)
    if n in CHAPTERS:
        ch,heading=CHAPTERS[n].split(' ',1)
        assert len(first)==1
        raw=re.sub(h1pat,b'%CHAPTER_HEADER%',raw,flags=re.S)
        text(c,72.1,686.318,'Chapter '+ch,'CB',24.7871,451)
        text(c,72.1,629.282,heading,'CB',24.7871,451)
        # Retain native text, font, equation runs and line wraps. Adjust only baselines to fit the taller opening.
        expr=rb'([\d.]+) ([\d.]+) Td /F([12]) 12 Tf'
        ys=[float(m[1]) for m in re.findall(expr,raw)]
        start=max(ys)
        end=min(ys)
        scale=min(.80,(541.475-72.1)/(start-end))
        def ymap(y):
            return 541.475+(y-start)*scale
        def put_line(m):
            return m[1]+b' '+('%.3f' % ymap(float(m[2]))).encode('ascii')+b' Td /F'+m[3]+b' 12 Tf'
        raw=re.sub(expr,put_line,raw)
        h2y=[567.762]+[ymap(o)+1.2 for o in h2y[1:]]
    elif first:
        assert n in (63,65,82) and len(first)==1
        raw=re.sub(h1pat,b'%BACK_HEADER%',raw,flags=re.S)
        label=next(s for s,j,lvl in NAV if j==n and lvl==0)
        text(c,72.1,float(first[0]),label,'CB',20,451)
    for s,y in zip(h2,h2y):
        sec,heading=s.split(' ',1)
        text(c,72.1,y,sec,'CB',16.25)
        text(c,72.1+linestring(sec,'CB',16.25)+11.5,y,heading,'CB',16.25,451-linestring(sec,'CB',16.25)-11.5)
    replace(page,raw)
    c.showPage()
def reading_order(page):
    # pypdf resolves font aliases during merge. Place the resulting runs at the source reading positions.
    raw=page.get_contents().get_data()
    before,mark,after=raw.partition(b'Q\nq\n0.1 w\n')
    assert mark
    content=b'q\n0.1 w\n'+after
    runs=re.findall(rb'BT\n.*?\nET',before,flags=re.S)
    printed=runs[1]
    blocks=iter(runs[2:])
    def insert_text(m):
        size=2 if m[0] in (b'%SECTION_HEADER%',b'%CHAPTER_HEADER%') else 1
        return b'q 0 g\n'+b'\n'.join(next(blocks) for _ in range(size))+b'\nQ'
    content=re.sub(rb'%(?:BACK|TABLE|SECTION|CHAPTER)_HEADER%',insert_text,content)
    assert not list(blocks)
    replace(page,content+b'\n/Artifact BMC\nq 0 g\n'+printed+b'\nQ\nEMC\n')
def find_index(n):
    return romans.index(n) if isinstance(n,str) else 7+n
def build():
    buf=io.BytesIO()
    c=Canvas(buf,pagesize=(W,H),pageCompression=1)
    for i in range(8):
        front(c,i)
    for n,page in enumerate(source.pages[5:],1):
        body_overlay(c,page,n)
    c.save()
    buf.seek(0)
    layer=PdfReader(buf)
    out=PdfWriter()
    for i,page in enumerate(layer.pages):
        if i<6:
            original=template_base(i)
            original.merge_page(page)
            page=original
        elif i>=8:
            original=source.pages[i-3]
            original.merge_page(page,over=False)
            reading_order(original)
            page=original
        new=out.add_page(page)
        new.compress_content_streams()
    out.set_page_label(0,7,style=PageLabelStyle.LOWERCASE_ROMAN,start=1)
    out.set_page_label(8,len(out.pages)-1,style=PageLabelStyle.DECIMAL,start=1)
    for i,label in enumerate(['Title page','Abstract','Declaration of Originality','Acknowledgments','Dedication','Contents','List of Figures','List of Tables and Abbreviations']):
        out.add_outline_item(label,i)
    for label,n,level in NAV:
        if isinstance(n,str):
            continue
        if not level:
            parent=out.add_outline_item(label,find_index(n),is_open=False)
        else:
            out.add_outline_item(label,find_index(n),parent=parent)
    for i,rect,n in links:
        out.add_annotation(i,Link(rect=rect,target_page_index=find_index(n),fit=Fit.fit()))
    out.add_metadata({'/Title':title,'/Author':name,'/Subject':'M599 Master’s Dissertation | '+course+' | AI-assisted manuscript, unsigned declaration','/Keywords':'German regional rail, transfer feasibility, machine learning, historical replay'})
    out.write(FULL)
    one=PdfWriter()
    one.add_page(out.pages[1])
    one.add_metadata({'/Author':name,'/Title':title+' | Abstract','/Subject':student+' | M599 Master’s Dissertation | Abstract'})
    one.set_page_label(0,0,style=PageLabelStyle.LOWERCASE_ROMAN,start=2)
    one.write(ONE)
    print(FULL,ONE,len(out.pages),len(links),sep='\n')
if __name__=='__main__':
    build()

