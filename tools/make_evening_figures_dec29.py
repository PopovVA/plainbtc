#!/usr/bin/env python3
"""Mid-article figures for the Dec. 29, 2026 evening articles."""
from pathlib import Path
from PIL import Image, ImageDraw
import json, sys
from make_evening_figures_dec28 import txt, footer, SERIF

ROOT = Path(__file__).resolve().parents[1]
E = "ethereum-pauses-automatic-attester-slashings-jan-7-2027-dec-2026"
B = "bitmart-liquidators-founder-dispute-unauthorized-transfers-dec-2026"

def eth_fact():
    bg=(226,248,240); ink=(20,64,58); teal=(0,117,101); pink=(205,70,91); white=(255,255,250)
    im=Image.new("RGB",(1200,630),bg); d=ImageDraw.Draw(im)
    txt(d,(55,35),"The potential risk behind Ethereum's precaution",42,True,ink,fontpath=SERIF,width=1090)
    d.rounded_rectangle([55,120,520,550],radius=24,fill=teal)
    txt(d,(85,150),"Up to",30,fill=white)
    txt(d,(82,190),"131,072",86,True,white,fontpath=SERIF,width=405)
    for i,l in enumerate(["validators could be","affected by one","forged proof if BLS","signatures weakened"]):
        txt(d,(88,320+i*46),l,30,fill=white,width=400)

    steps=[
      ("1","Validators sign votes with BLS signatures"),
      ("2","Many signatures combine into one"),
      ("3","A weakened signature could allow a forgery"),
      ("4","More than one third of stake slashed:"),
    ]
    for i,(n,s) in enumerate(steps):
        y=120+i*110
        d.rounded_rectangle([545,y,1145,y+100],radius=18,fill=white)
        d.ellipse([568,y+25,618,y+75],fill=pink if i==3 else ink)
        txt(d,(593,y+50),n,24,True,white,anchor="mm")
        txt(d,(640,y+(37 if i==3 else 50)),s,23,True,ink,anchor="lm",width=480)
        if i==3: txt(d,(640,y+69),"Ethereum would lose the ability to finalize",23,fill=ink,anchor="lm",width=480)
    footer(d,"Source: EIP-8560. The risk is potential, not a reported attack.",ink)
    return im

def eth_rules():
    bg=(255,241,229); ink=(73,40,55); orange=(177,72,47); green=(28,112,91); white=(255,252,247)
    im=Image.new("RGB",(1200,630),bg); d=ImageDraw.Draw(im)
    txt(d,(55,35),"Ethereum validator rules from Jan. 7, 2027",42,True,ink,fontpath=SERIF,width=1090)
    txt(d,(55,94),"Starts at 06:27:35 UTC (12:27 a.m. CST)",24,fill=ink)
    # columns
    d.rounded_rectangle([55,148,588,548],radius=22,fill=white)
    d.rounded_rectangle([612,148,1145,548],radius=22,fill=white)
    # pause icon
    d.ellipse([85,177,145,237],fill=orange)
    d.rectangle([104,191,112,223],fill=white); d.rectangle([119,191,127,223],fill=white)
    txt(d,(165,207),"Temporarily paused",32,True,orange,anchor="lm",fontpath=SERIF,width=395)
    d.ellipse([642,177,702,237],fill=green)
    d.line([(657,207),(671,221),(689,193)],fill=white,width=6)
    txt(d,(722,207),"Still in effect",32,True,green,anchor="lm",fontpath=SERIF,width=395)
    left=[
      ("Automatic attester slashing",""),
      ("Nodes ignore these penalties",""),
      ("and reject blocks containing them",""),
      ("Expected to return with Izar",""),
      ("in the first quarter of 2027",""),
    ]
    right=[
      ("Proposer slashing",""),
      ("Proposing two blocks for one slot",""),
      ("is still punishable",""),
      ("Validators must keep",""),
      ("slashing protection enabled",""),
    ]
    for x,rows,col in [(85,left,orange),(642,right,green)]:
        for i,(s,_) in enumerate(rows):
            y=[275,337,372,452,487][i]
            txt(d,(x,y),s,28 if i==0 else 24,i==0,col if i==0 else ink,width=475)
    footer(d,"Source: Ethereum Foundation, Dec. 29, 2026",ink)
    return im

def bm_timeline():
    bg=(250,239,219); ink=(77,42,39); red=(180,62,49); brown=(139,99,78); white=(255,251,241)
    im=Image.new("RGB",(1200,630),bg); d=ImageDraw.Draw(im)
    txt(d,(55,35),"BitMart's provisional liquidation",44,True,ink,fontpath=SERIF)
    txt(d,(55,94),"Grand Court of the Cayman Islands, cause FSD 360 of 2026",23,fill=brown)
    rows=[
      ("DEC 8, 2026","Court appoints three provisional liquidators",False),
      ("DEC 14, 2026","Company lawyers ask to delay handing over keys",False),
      ("DEC 23, 2026","Founder Sheldon Xia reports an alleged theft",False),
      ("DEC 27, 2026","Liquidators report unauthorized asset transfers",True),
      ("JAN 6, 2027","Liquidators due to file preliminary court report",False),
      ("JAN 20, 2027","Hearing on the winding-up petition",True),
    ]
    d.line([(275,156),(275,535)],fill=(214,181,151),width=5)
    for i,(day,s,hi) in enumerate(rows):
        y=165+i*72
        if hi: d.rounded_rectangle([305,y-29,1145,y+29],radius=12,fill=(244,214,192))
        d.ellipse([264,y-11,286,y+11],fill=red if hi else ink)
        txt(d,(245,y),day,22,True,red if hi else ink,anchor="rm",width=190)
        txt(d,(327,y),s,25,hi,ink,anchor="lm",width=795)
    footer(d,"Source: BitMart provisional liquidators, notices of Dec. 14 and Dec. 27, 2026",ink)
    return im

def bm_facts():
    bg=(107,35,66); white=(255,247,237); pink=(255,190,190); peach=(255,218,157)
    im=Image.new("RGB",(1200,630),bg); d=ImageDraw.Draw(im)
    txt(d,(55,35),"BitMart: what the liquidators tell customers",42,True,white,fontpath=SERIF,width=1090)
    cards=[
      ("Withdrawals","Unavailable","No change has been","announced to withdrawals."),
      ("Recovery","Unknown","Too early to say how much","will be recovered or when."),
      ("Claims","Not open","No claims are being accepted","and no deadline has been set."),
    ]
    for i,(a,b,c,e) in enumerate(cards):
        x=55+i*370
        d.rounded_rectangle([x,122,x+350,365],radius=20,fill=white)
        txt(d,(x+25,145),a,24,True,(139,52,87))
        txt(d,(x+25,190),b,54,True,bg,fontpath=SERIF,width=300)
        txt(d,(x+25,278),c,21,fill=(77,42,39),width=305)
        txt(d,(x+25,308),e,21,fill=(77,42,39),width=305)
    d.rounded_rectangle([55,390,1145,550],radius=20,fill=(132,48,84))
    txt(d,(85,412),"The liquidators will never ask for:",27,True,peach)
    txt(d,(85,462),"passwords, private keys, seed phrases or payment",31,True,white,width=1030)
    footer(d,"Source: official BitMart provisional liquidation website, Dec. 29, 2026",white)
    return im

FIGS={
E:[
 ("eth_slashing_fact_dec29","fact-ethereum-aggregate-slashing-dec29-2026.webp",eth_fact,
  "Fact card explaining that one forged proof could affect up to 131,072 Ethereum validators if BLS signatures weakened.",
  "The potential risk described in Ethereum's upgrade proposal. Graphic: PlainBTC. Source: EIP-8560."),
 ("eth_slashing_rules_dec29","rules-ethereum-slashing-pause-dec29-2026.webp",eth_rules,
  "Comparison showing automatic attester slashing paused from Jan. 7, 2027, while proposer slashing and slashing protection remain in effect.",
  "Which Ethereum validator rules change on Jan. 7. Graphic: PlainBTC. Source: Ethereum Foundation, Dec. 29, 2026."),
],
B:[
 ("bitmart_timeline_dec29","timeline-bitmart-liquidation-dec29-2026.webp",bm_timeline,
  "Timeline of BitMart's provisional liquidation from the Dec. 8, 2026 court appointment to the Jan. 20, 2027 court hearing.",
  "Key dates in BitMart's provisional liquidation. Graphic: PlainBTC. Source: BitMart provisional liquidators."),
 ("bitmart_status_dec29","fact-bitmart-customer-status-dec29-2026.webp",bm_facts,
  "Fact card stating that BitMart withdrawals are unavailable, recovery is unknown and claims are not open, with a warning that liquidators never request passwords, keys or payment.",
  "What BitMart customers should know. Graphic: PlainBTC. Source: official BitMart provisional liquidation website, Dec. 29, 2026."),
]}

def build(slug):
    oldp=ROOT/"i18n"/"content"/slug/"figures.json"
    old={x["id"]:x for x in json.loads(oldp.read_text())} if oldp.exists() else {}
    out=ROOT/"assets"/"img"/slug; out.mkdir(parents=True,exist_ok=True)
    result=[]
    for fid,name,fn,alt,cap in FIGS[slug]:
        fn().save(out/name,"WEBP",quality=86,method=6)
        prev=old.get(fid,{})
        al=dict(prev.get("alt",{})); ca=dict(prev.get("caption",{}))
        al["en"]=alt; ca["en"]=cap
        result.append({"id":fid,"src":"/assets/img/%s/%s" % (slug,name),"file":name,"w":1200,"h":630,"alt":al,"caption":ca})
        print(name,(out/name).stat().st_size)
    oldp.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")

if __name__=="__main__":
    for s in (sys.argv[1:] or list(FIGS)):
        build(s)
