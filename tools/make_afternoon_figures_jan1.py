"""Mid-article figures for the Jan. 1, 2027 afternoon articles."""
from pathlib import Path
from PIL import Image, ImageDraw
import json

ROOT = Path(__file__).resolve().parents[1]
A = "north-carolina-crypto-atm-limits-refunds-scam-warnings-jan-2027"
B = "hong-kong-canada-singapore-start-crypto-tax-reporting-carf-jan-2027"

def helpers():
    from make_evening_figures_dec28 import txt, footer, SERIF
    return txt, footer, SERIF

def nc_chart():
    txt,footer,S=helpers()
    bg=(237,228,251);ink=(65,31,91);pur=(112,51,139);pink=(204,78,116);white=(255,251,246)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,36),"North Carolina crypto ATM daily limits",49,True,ink,fontpath=S,width=1090)
    txt(d,(55,108),"Effective Jan. 1, 2027; combined across one operator's kiosks",26,fill=ink)
    rows=[
      ("New customers","Full refund for confirmed fraud reported within 30 days",2000,"$2,000",pink),
      ("Existing customers","Fee refund for confirmed fraud reported within 30 days",5000,"$5,000",pur),
    ]
    for i,(name,note,v,label,c) in enumerate(rows):
        y=165+i*174
        d.rounded_rectangle([55,y,1145,y+153],radius=18,fill=white)
        txt(d,(82,y+16),name,29,True,ink)
        txt(d,(1118,y+19),note,22,fill=ink,anchor="ra")
        end=82+880*v/5000
        d.rounded_rectangle([82,y+70,end,y+126],radius=10,fill=c)
        txt(d,(end+20,y+98),label,39,True,ink,anchor="lm")
    txt(d,(55,529),"Existing customer limit: more than 30 days using the operator's services.",25,fill=ink)
    footer(d,"Sources: North Carolina General Statutes, G.S. 53-457; WFAE.",ink)
    return im

def nc_fact():
    txt,footer,S=helpers()
    bg=(55,36,76);white=(255,249,239);lime=(211,239,157);pink=(255,181,197);lav=(77,53,103)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,39),"North Carolina crypto ATM scam losses in 2025",44,True,white,fontpath=S,width=1090)
    cards=[
      ("$12.6 million","Total reported losses",lime),
      ("Nearly 500","People who reported losses",pink),
      ("$25,600","Average loss per person",white),
    ]
    for i,(big,sub,c) in enumerate(cards):
        x=55+i*370
        d.rounded_rectangle([x,135,x+350,345],radius=20,fill=c)
        txt(d,(x+175,215),big,49,True,bg,anchor="mm",fontpath=S,width=315)
        txt(d,(x+175,287),sub,25,fill=bg,anchor="mm",width=315)
    d.rounded_rectangle([55,378,1145,538],radius=20,fill=lav)
    txt(d,(85,401),"A common scam",27,True,lime)
    txt(d,(85,447),"A caller pretends to be a government official or police officer",28,fill=white,width=1020)
    txt(d,(85,487),"and threatens arrest over supposed unpaid taxes or fines.",28,fill=white,width=1020)
    footer(d,"Sources: FBI figures and AARP, as reported by WFAE, Dec. 28, 2026.",white)
    return im

def carf_flow():
    txt,footer,S=helpers()
    bg=(255,243,222);ink=(105,32,61);red=(137,39,75);gold=(255,211,132);white=(255,253,247);teal=(31,105,102)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,36),"How crypto transaction data reaches tax authorities",45,True,ink,fontpath=S,width=1090)
    txt(d,(55,105),"Crypto-Asset Reporting Framework (CARF), developed by the OECD",26,fill=ink)
    steps=[
      (["Customer"],["Provides tax residence","and identification details"],white),
      (["Crypto platform"],["Collects and verifies","customer and trade data"],gold),
      (["Local tax","authority"],["Receives reports","from the platform"],red),
      (["Partner","authorities"],["Can receive information","from local authorities"],teal),
    ]
    for i,(title,sub,c) in enumerate(steps):
        x=55+i*280
        fg=white if i>=2 else ink
        d.rounded_rectangle([x,158,x+250,405],radius=18,fill=c)
        d.rounded_rectangle([x+104,178,x+146,230],radius=5,outline=fg,width=3)
        for k in range(3):
            d.line([(x+114,192+k*13),(x+136,192+k*13)],fill=fg,width=3)
        if len(title)==1:
            txt(d,(x+125,267),title[0],27,True,fg,anchor="mm",width=225)
        else:
            for j,w in enumerate(title):
                txt(d,(x+125,251+j*31),w,27,True,fg,anchor="mm",width=225)
        for j,l in enumerate(sub):
            txt(d,(x+125,334+j*29),l,19,fill=fg,anchor="mm",width=226)
        if i<3:
            ax=x+253
            d.line([(ax,281),(ax+19,281)],fill=ink,width=3)
            d.polygon([(ax+24,281),(ax+14,273),(ax+14,289)],fill=ink)
    d.rounded_rectangle([55,429,1145,545],radius=18,fill=ink)
    txt(d,(600,461),"Reportable crypto activity",27,True,gold,anchor="mm")
    txt(d,(600,508),"Buying and selling     |     Swapping one crypto for another     |     Transfers, including to external wallets",24,fill=white,anchor="mm",width=1040)
    footer(d,"Sources: Canada Revenue Agency, Hong Kong Inland Revenue Department, The Defiant.",ink)
    return im

def carf_timeline():
    txt,footer,S=helpers()
    bg=(220,243,240);ink=(28,76,77);teal=(28,119,114);red=(137,39,75);white=(255,253,246)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,35),"Crypto tax reporting: key dates",49,True,ink,fontpath=S,width=1090)
    txt(d,(55,105),"Data collection begins in 2027; providers file their first reports in 2028",26,fill=ink)
    cols=[55,335,735]
    d.rounded_rectangle([55,158,1145,224],radius=12,fill=ink)
    for x,h in zip(cols,["Jurisdiction","Existing customer declarations","First platform filings"]):
        txt(d,(x+25,191),h,23,True,white,anchor="lm",width=380)
    rows=[
      ("Hong Kong","Jan. 1, 2028","Early June 2028 (expected)"),
      ("Canada","Dec. 31, 2027","May 1, 2028"),
      ("Singapore","Dec. 31, 2027","May 31, 2028"),
    ]
    for i,row in enumerate(rows):
        y=238+i*103
        d.rounded_rectangle([55,y,1145,y+89],radius=12,fill=white)
        for j,(x,val) in enumerate(zip(cols,row)):
            txt(d,(x+25,y+44),val,29 if j==0 else 27,j!=1,red if j==0 else ink,anchor="lm",width=390)
    footer(d,"Sources: The Defiant, Jan. 1, 2027; Inland Revenue Authority of Singapore.",ink)
    return im

FIGS={
A:[
("nc_kiosk_limits_chart_jan1","chart-nc-kiosk-daily-limits-jan1-2027.webp",nc_chart,
"Bar chart comparing North Carolina's daily crypto ATM limits: $2,000 for new customers and $5,000 for existing customers, with refund rules for each.",
"Daily limits and fraud refund rules for North Carolina crypto kiosks. Graphic: PlainBTC. Data: North Carolina General Statutes and WFAE."),
("nc_kiosk_losses_fact_jan1","fact-nc-kiosk-scam-losses-jan1-2027.webp",nc_fact,
"Fact card showing that nearly 500 North Carolinians reported losing $12.6 million to crypto ATM scams in 2025, an average of $25,600 per person.",
"Reported crypto ATM scam losses in North Carolina in 2025. Graphic: PlainBTC. Data: WFAE, citing the FBI and AARP."),
],
B:[
("carf_data_flow_fact_jan1","fact-carf-data-flow-jan1-2027.webp",carf_flow,
"Diagram showing customer and crypto transaction information moving from customers to crypto platforms, then to local and partner tax authorities.",
"How information moves under the Crypto-Asset Reporting Framework. Graphic: PlainBTC. Data: Canada Revenue Agency, Hong Kong Inland Revenue Department and The Defiant."),
("carf_timeline_jan1","chart-carf-timeline-jan1-2027.webp",carf_timeline,
"Table of customer declaration deadlines and first platform filing dates for Hong Kong, Canada and Singapore.",
"Deadlines for existing customers and crypto platforms. Graphic: PlainBTC. Data: The Defiant and Inland Revenue Authority of Singapore."),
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
