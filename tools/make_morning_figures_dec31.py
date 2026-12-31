"""Mid-article figures for the Dec. 31, 2026 morning articles."""
from pathlib import Path
from PIL import Image, ImageDraw
import json, sys

ROOT = Path(__file__).resolve().parents[1]
E = "bitcoin-etfs-first-year-net-outflows-2026-53-2-million-inflow-dec-31-2026"
C = "crypto-com-warns-exchange-transaction-data-scylladb-breach-dec-2026"

def helpers():
    from make_evening_figures_dec28 import txt, footer, SERIF
    return txt, footer, SERIF

def load():
    return json.loads((ROOT/"tools/data/farside-btc-etf-dec31-2026.json").read_text())

def annual():
    txt,footer,SERIF=helpers()
    data=load()
    bg=(239,245,227);ink=(40,57,37);green=(67,112,53);red=(183,65,78)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,32),"US spot Bitcoin ETF net flows by year",44,True,ink,fontpath=SERIF)
    txt(d,(55,94),"Sum of daily net flows, in US dollars. 2026 includes data through Dec. 30.",23,fill=ink)
    x0=190;scale=730/35245.9
    d.line([(x0,145),(x0,540)],fill=ink,width=3)
    for i,(yr,v) in enumerate(sorted(data["annual"].items())):
        y=160+i*125
        txt(d,(60,y+41),yr,38,True,ink,anchor="lm",fontpath=SERIF)
        width=abs(v)*scale
        d.rectangle([x0,y,x0+width,y+82],fill=green if v>0 else red)
        lab=("+ $" if v>0 else "- $")+format(abs(v)/1000,".2f")+" billion"
        lab=lab.replace(" ","",1)
        txt(d,(x0+width+16,y+41),lab,29,True,green if v>0 else red,anchor="lm",width=1140-x0-width-16)
    footer(d,"Source: Farside Investors daily Bitcoin ETF flow data. Calculations: PlainBTC.",ink)
    return im

def monthly():
    txt,footer,SERIF=helpers()
    data=load()
    bg=(255,250,240);ink=(73,40,64);green=(41,133,111);red=(190,75,105)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,30),"US spot Bitcoin ETF flows in each month of 2026",42,True,ink,fontpath=SERIF,width=1090)
    txt(d,(55,91),"US$ billion. December covers trading through Dec. 30, 2026.",23,fill=ink)
    zero=275;scale=35
    d.line([(55,zero),(1145,zero)],fill=ink,width=2)
    names=["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
    step=1090/12
    for i,(k,v) in enumerate(sorted(data["monthly_2026"].items())):
        cx=55+step*(i+.5); b=v/1000
        y=zero-b*scale
        d.rectangle([cx-29,min(y,zero),cx+29,max(y,zero)],fill=green if v>0 else red)
        lab=("%+.2f"%b)
        if v>0:txt(d,(cx,y-10),lab,20,True,green,anchor="ms")
        else:txt(d,(cx,y+10),lab,20,True,red,anchor="mt")
        txt(d,(cx,552),names[i],21,True,ink,anchor="mm")
    footer(d,"Source: Farside Investors daily Bitcoin ETF flow data. Calculations: PlainBTC.",ink)
    return im

def timeline():
    txt,footer,SERIF=helpers()
    bg=(250,231,220);ink=(78,42,38);accent=(156,62,46);paper=(255,250,244)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,34),"From the ScyllaDB incident to Crypto.com's warning",40,True,ink,fontpath=SERIF,width=1090)
    txt(d,(55,94),"December 2026",23,fill=ink)
    rows=[
      ("16","", "Start of the attack","Unauthorized access to Scylla Cloud begins."),
      ("19","", "Last attacker access","ScyllaDB reports that the attack ended on Dec. 19 (UTC)."),
      ("20","", "ScyllaDB public update","ScyllaDB says it notified 11 of its customers."),
      ("29","", "Crypto.com security team","Crypto.com says its security team became aware of the incident."),
      ("31","", "Customers alerted","Crypto.com contacts potentially affected Exchange customers."),
    ]
    d.line([(115,165),(115,535)],fill=(210,165,146),width=5)
    for i,(day,_,title,desc) in enumerate(rows):
        y=158+i*90
        d.ellipse([80,y-34,150,y+34],fill=accent if i<3 else (64,91,82))
        txt(d,(115,y),day,27,True,paper,anchor="mm")
        txt(d,(180,y-30),title,26,True,ink)
        txt(d,(180,y+4),desc,21,fill=ink,width=950)
    footer(d,"Sources: ScyllaDB incident letter; Blockrora report on Crypto.com's email.",ink)
    return im

def fact():
    txt,footer,SERIF=helpers()
    bg=(235,230,246);ink=(55,43,83);purple=(99,73,151);white=(255,253,255)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,34),"What Crypto.com said about customer information",40,True,ink,fontpath=SERIF,width=1090)
    d.rounded_rectangle([55,113,1145,292],radius=18,fill=purple)
    txt(d,(88,137),"POSSIBLY AFFECTED",21,True,(239,230,255))
    txt(d,(88,177),"Transaction data of certain Exchange customers",38,True,white,fontpath=SERIF,width=1025)
    txt(d,(88,237),"Crypto.com has not disclosed the number of affected customers.",23,fill=white,width=1025)
    for i,(a,b) in enumerate([
       ("Customer funds","Safe, never at risk"),
       ("Passwords","Not impacted"),
       ("Credit card information","Not impacted")]):
        x=55+i*370
        d.rounded_rectangle([x,315,x+350,540],radius=18,fill=white)
        cx=x+175
        d.line([(cx-20,365),(cx-5,380),(cx+24,347)],fill=(45,128,102),width=7,joint="curve")
        txt(d,(cx,420),a,27,True,ink,anchor="mm",width=320)
        txt(d,(cx,470),b,23,fill=ink,anchor="mm",width=320)
    footer(d,"Sources: Crypto.com on X, Dec. 31, 2026; Crypto.com customer email as reported by Blockrora.",ink)
    return im

FIGS={
E:[
("etf_annual_dec31","chart-bitcoin-etf-annual-flows-dec31-2026.webp",annual,
"Bar chart showing US spot Bitcoin ETF net inflows of $35.25 billion in 2024 and $21.35 billion in 2025, and net outflows of $7.26 billion in 2026 through Dec. 30.",
"Annual net flows into and out of US spot Bitcoin ETFs. Graphic and calculations: PlainBTC. Data: Farside Investors."),
("etf_monthly_dec31","chart-bitcoin-etf-monthly-flows-dec31-2026.webp",monthly,
"Bar chart of monthly US spot Bitcoin ETF net flows in 2026, with the largest outflow in November at $6.20 billion and December outflows of $1.51 billion through Dec. 30.",
"Monthly net flows in 2026, in billions of US dollars. Graphic and calculations: PlainBTC. Data: Farside Investors."),
],
C:[
("cdc_timeline_dec31","timeline-cryptocom-scylladb-dec31-2026.webp",timeline,
"Timeline from the start of the ScyllaDB incident on Dec. 16, 2026 to Crypto.com's customer notification on Dec. 31, 2026.",
"Timeline of the incident and customer notifications. Graphic: PlainBTC. Sources: ScyllaDB and Blockrora."),
("cdc_data_dec31","fact-cryptocom-data-dec31-2026.webp",fact,
"Fact card showing that certain Exchange customers' transaction data may have been affected, while Crypto.com says funds, passwords and credit card information were not.",
"Crypto.com's statements about the affected data. Graphic: PlainBTC. Sources: Crypto.com and Blockrora."),
]}

def build(slug):
    oldp=ROOT/"i18n"/"content"/slug/"figures.json"
    old={x["id"]:x for x in json.loads(oldp.read_text())} if oldp.exists() else {}
    out=ROOT/"assets"/"img"/slug;out.mkdir(parents=True,exist_ok=True)
    result=[]
    for fid,name,fn,alt,cap in FIGS[slug]:
        fn().save(out/name,"WEBP",quality=86,method=6)
        prev=old.get(fid,{})
        al=dict(prev.get("alt",{}));ca=dict(prev.get("caption",{}))
        al["en"]=alt;ca["en"]=cap
        result.append({"id":fid,"src":"/assets/img/%s/%s"%(slug,name),"file":name,"w":1200,"h":630,"alt":al,"caption":ca})
        print(name,(out/name).stat().st_size)
    oldp.write_text(json.dumps(result,ensure_ascii=False,indent=2)+chr(10))

if __name__=="__main__":
    sys.path.insert(0,str(ROOT/"tools"))
    for s in (sys.argv[1:] or list(FIGS)):
        build(s)
