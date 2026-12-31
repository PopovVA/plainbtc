"""Mid-article figures for the Dec. 31, 2026 afternoon articles."""
from pathlib import Path
from PIL import Image, ImageDraw
import json, sys

ROOT = Path(__file__).resolve().parents[1]
P = "justin-drake-urges-privacy-protocol-withdrawals-500-million-bn254-risk-dec-31-2026"
I = "us-seizes-nearly-475-million-iranian-crypto-compensation-victims-dec-31-2026"

def helpers():
    from make_evening_figures_dec28 import txt, footer, SERIF
    return txt, footer, SERIF

def privacy_chart():
    txt,footer,SERIF=helpers()
    bg=(225,244,235);ink=(20,65,62);teal=(28,128,115);pur=(111,78,157)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,32),"Funds in Ethereum privacy protocols",44,True,ink,fontpath=SERIF)
    txt(d,(55,94),"Selected protocols using BN254, Dec. 31, 2026, 1:15 a.m. ET",23,fill=ink)
    rows=[("Tornado Cash",338.62,pur),("RAILGUN",82.9,teal),("Privacy Pools v1",7.67,teal),("Privacy Pools v2",1.52,teal)]
    x0=310
    for i,(name,v,c) in enumerate(rows):
        y=155+i*98
        txt(d,(55,y+32),name,28,True,ink,anchor="lm",width=245)
        w=v/338.62*610
        d.rectangle([x0,y,x0+w,y+64],fill=c)
        txt(d,(x0+w+15,y+32),"$"+("%.1f"%v if v==82.9 else "%.2f"%v)+" million",26,True,ink,anchor="lm")
    footer(d,"Source: ETHBEAT data reported by crypto.news, Dec. 31, 2026.",ink)
    return im

def privacy_status():
    txt,footer,SERIF=helpers()
    bg=(255,238,185);ink=(65,45,56);white=(255,252,241);red=(174,66,65);green=(38,119,105)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,34),"Can these privacy protocols change their cryptography?",40,True,ink,fontpath=SERIF,width=1090)
    rows=[
      ("Tornado Cash","Cannot upgrade","Drake says users need to withdraw individually.",red),
      ("Privacy Pools v1","Cannot upgrade","New deposits may stop soon; no confirmed date.",red),
      ("RAILGUN","Migration planned","Switch to BLS12-381 could take about a month.",ink),
      ("Privacy Pools v2","Can be upgraded","0xbow is adding an independent second check.",green),
    ]
    for i,(a,b,c,col) in enumerate(rows):
        y=125+i*108
        d.rounded_rectangle([55,y,1145,y+94],radius=14,fill=white)
        d.rounded_rectangle([55,y,70,y+94],radius=5,fill=col)
        txt(d,(94,y+47),a,29,True,ink,anchor="lm",width=270)
        txt(d,(385,y+14),b,27,True,col,width=730)
        txt(d,(385,y+53),c,22,fill=ink,width=730)
    footer(d,"Sources: Cointelegraph, crypto.news and Unchained, Dec. 31, 2026.",ink)
    return im

def iran_chart():
    txt,footer,SERIF=helpers()
    bg=(250,224,215);ink=(89,40,49);a=(163,66,76);b=(235,153,76)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,34),"Iran-linked cryptocurrency reported by the US in 2026",40,True,ink,fontpath=SERIF,width=1090)
    txt(d,(55,94),"Amounts announced by US Central Command on Dec. 31, 2026",23,fill=ink)
    x0=110;full=980
    split=full*350/475
    txt(d,(x0,157),"Nearly $475 million in total",43,True,ink,fontpath=SERIF)
    d.rectangle([x0,230,x0+split,365],fill=a)
    d.rectangle([x0+split,230,x0+full,365],fill=b)
    txt(d,(x0+split/2,297),"$350 million",46,True,(255,255,250),anchor="mm")
    txt(d,(x0+split+(full-split)/2,297),"$125 million",31,True,ink,anchor="mm",width=full-split-20)
    d.rounded_rectangle([110,402,650,548],radius=15,fill=(255,247,240))
    d.rounded_rectangle([670,402,1090,548],radius=15,fill=(255,247,240))
    d.rectangle([135,429,159,453],fill=a)
    txt(d,(175,426),"Announced in October",27,True,ink,width=450)
    txt(d,(135,481),"Previously frozen cryptocurrency",23,fill=ink,width=490)
    d.rectangle([695,429,719,453],fill=b)
    txt(d,(735,426),"Additional seizure",27,True,ink,width=330)
    txt(d,(695,481),"Over the past two months",23,fill=ink,width=370)
    footer(d,"Source: US Central Command, Dec. 31, 2026.",ink)
    return im

def iran_timeline():
    txt,footer,SERIF=helpers()
    bg=(233,239,231);ink=(43,61,67);blue=(46,104,123);white=(255,255,249)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,34),"From a court judgment to compensation payments",40,True,ink,fontpath=SERIF,width=1090)
    txt(d,(55,94),"Key dates in the recovery of Iran-linked USDT, 2026",23,fill=ink)
    rows=[
      ("Oct. 20","Court judgment","Judge allows claimants to pursue USDT in six wallets."),
      ("Nov. 23","Sale authorized","US Marshals Service authorized to sell the USDT."),
      ("Dec. 17","Tokens destroyed","Tether destroys about 474.3 million USDT."),
      ("Dec. 31","Payments announced","CENTCOM says the money is being distributed."),
    ]
    d.line([(140,170),(140,500)],fill=(157,184,181),width=5)
    for i,(date,title,desc) in enumerate(rows):
        y=143+i*106
        d.rounded_rectangle([55,y,225,y+81],radius=12,fill=blue if i<3 else (176,94,52))
        txt(d,(140,y+40),date,27,True,white,anchor="mm")
        d.rounded_rectangle([245,y,1145,y+81],radius=12,fill=white)
        txt(d,(270,y+40),title,26,True,ink,anchor="lm",width=350)
        txt(d,(630,y+40),desc,22,fill=ink,anchor="lm",width=490)
    footer(d,"Sources: CryptoSlate, Dec. 19, 2026; US Central Command, Dec. 31, 2026.",ink)
    return im

FIGS={
P:[
("privacy_chart_dec31","chart-ethereum-privacy-pools-dec31-2026.webp",privacy_chart,
"Bar chart of funds in Ethereum privacy protocols on Dec. 31, 2026: Tornado Cash $338.62 million, RAILGUN $82.9 million, Privacy Pools v1 $7.67 million and Privacy Pools v2 $1.52 million.",
"Funds in selected Ethereum privacy protocols on Dec. 31, 2026. Graphic: PlainBTC. Data: ETHBEAT via crypto.news."),
("privacy_status_dec31","fact-privacy-protocols-upgrade-status-dec31-2026.webp",privacy_status,
"Fact card comparing upgrade options: Tornado Cash and Privacy Pools v1 cannot upgrade, RAILGUN plans a migration, and Privacy Pools v2 can be upgraded.",
"Upgrade options for the privacy protocols named by Justin Drake. Graphic: PlainBTC. Sources: Cointelegraph, crypto.news and Unchained."),
],
I:[
("iran_chart_dec31","chart-iranian-crypto-seizure-dec31-2026.webp",iran_chart,
"Stacked bar showing nearly $475 million in Iran-linked crypto in 2026, consisting of $350 million announced frozen in October and another $125 million seized over the past two months.",
"Iran-linked cryptocurrency announced by US Central Command in 2026. Graphic: PlainBTC. Data: US Central Command."),
("iran_timeline_dec31","timeline-iranian-usdt-recovery-dec31-2026.webp",iran_timeline,
"Timeline from the Oct. 20, 2026 court judgment to the Dec. 31, 2026 announcement that money seized from Iran-linked crypto was being distributed.",
"Timeline of court decisions, token destruction and compensation payments. Graphic: PlainBTC. Sources: CryptoSlate and US Central Command."),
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
