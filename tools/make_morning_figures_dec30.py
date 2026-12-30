#!/usr/bin/env python3
"""Mid-article figures for the Dec. 30, 2026 morning articles."""
from pathlib import Path
from PIL import Image, ImageDraw
import json, sys
from make_evening_figures_dec28 import txt, footer, SERIF

ROOT = Path(__file__).resolve().parents[1]
T = "bittensor-halts-230000-tao-attack-recovered-repayment-dec-2026"
K = "south-korea-ftc-blocks-naver-financial-dunamu-upbit-merger-dec-2026"

def tao_prices():
    bg=(255,247,224); ink=(80,35,24); orange=(218,111,38); brown=(110,73,54); green=(26,126,105); white=(255,253,245)
    im=Image.new("RGB",(1200,630),bg); d=ImageDraw.Draw(im)
    txt(d,(55,35),"Wrapped TAO fell much further than native TAO",42,True,ink,fontpath=SERIF,width=1090)
    txt(d,(55,96),"Selected reported prices on Dec. 30, 2026 (USD)",24,fill=ink)
    rows=[
      ("Wrapped TAO at 4:45 a.m. UTC",175,brown),
      ("Wrapped TAO during the plunge",40,orange),
      ("Wrapped TAO at 9:20 a.m. UTC",119,brown),
      ("Native TAO at 9:20 a.m. UTC",163,green),
    ]
    for i,(label,val,col) in enumerate(rows):
        y=151+i*100
        txt(d,(58,y),label,23,True,ink)
        w=900*val/175
        d.rounded_rectangle([58,y+34,58+w,y+78],radius=9,fill=col)
        txt(d,(74+w,y+56),("$" if i not in (1,) else "about $")+str(val),27,True,ink,anchor="lm")
    footer(d,"Source: CoinGecko data reported by Cointelegraph, Dec. 30, 2026.",ink)
    return im

def tao_recovery():
    bg=(238,232,220); ink=(55,43,39); red=(177,57,49); green=(24,125,100); white=(255,252,245)
    im=Image.new("RGB",(1200,630),bg); d=ImageDraw.Draw(im)
    txt(d,(55,35),"Bittensor co-founder's account of the attack",42,True,ink,fontpath=SERIF,width=1090)
    cards=[
      ("230,000","TAO, approximately","moved by the attacker","from large accounts",red),
      ("91,000","TAO","recovered and","to be returned",green),
    ]
    for i,(n,a,b,c,col) in enumerate(cards):
        x=55+i*365
        d.rounded_rectangle([x,120,x+345,375],radius=22,fill=col)
        txt(d,(x+28,145),n,70,True,white,fontpath=SERIF,width=290)
        txt(d,(x+30,232),a,24,fill=white,width=290)
        txt(d,(x+30,285),b,27,True,white,width=290)
        txt(d,(x+30,323),c,27,True,white,width=290)
    d.rounded_rectangle([785,120,1145,375],radius=22,fill=ink)
    txt(d,(815,147),"Runtimes",29,fill=white)
    txt(d,(815,190),"606 + 607",57,True,white,fontpath=SERIF,width=305)
    for i,l in enumerate(["Disabled proof-based","key migrations; cleared","six invalid bindings"]):
        txt(d,(815,267+i*32),l,23,fill=white,width=305)
    d.rounded_rectangle([55,397,1145,550],radius=22,fill=white)
    txt(d,(85,419),"Repayment pledge",25,True,green)
    txt(d,(85,460),"Jacob Steeves said he is personally committed to repaying affected users",25,fill=ink,width=1030)
    txt(d,(85,499),"in TAO over the coming weeks, as a voluntary payment.",25,fill=ink,width=1030)
    footer(d,"Sources: Unchained; Bittensor code update on GitHub. Dec. 30, 2026.",ink)
    return im

def upbit_shares():
    bg=(222,243,249); ink=(19,66,89); green=(0,139,87); blue=(35,118,160); white=(255,255,250); gray=(199,222,230)
    im=Image.new("RGB",(1200,630),bg); d=ImageDraw.Draw(im)
    txt(d,(55,35),"Market positions cited by South Korea's regulator",42,True,ink,fontpath=SERIF,width=1090)
    txt(d,(55,96),"Share of domestic markets",24,fill=ink)
    d.rounded_rectangle([55,145,1145,310],radius=22,fill=white)
    txt(d,(85,166),"Upbit (Dunamu): cryptocurrency trading",27,True,ink)
    txt(d,(1115,164),"70%",42,True,blue,anchor="ra")
    d.rounded_rectangle([85,218,1115,253],radius=8,fill=gray)
    d.rounded_rectangle([85,218,85+1030*.70,253],radius=8,fill=blue)
    txt(d,(85,268),"13 million users",20,fill=ink)
    d.rounded_rectangle([55,330,1145,495],radius=22,fill=white)
    txt(d,(85,350),"Naver: four markets",27,True,ink,width=700)
    txt(d,(1115,348),"52% to 62%",42,True,green,anchor="ra")
    d.rounded_rectangle([85,403,1115,438],radius=8,fill=gray)
    d.rounded_rectangle([85,403,85+1030*.52,438],radius=8,fill=green)
    d.rectangle([85+1030*.52-8,397,85+1030*.62,444],fill=(238,157,68))
    txt(d,(85,453),"37 million registered portal users. Markets: payments, search, online ads and unlisted stocks.",20,fill=ink,width=1030)
    txt(d,(55,525),"The regulator cited competition concerns in eight of the ten markets it reviewed.",24,True,ink,width=1090)
    footer(d,"Sources: Korea Fair Trade Commission via Yonhap News Agency; Digital Times.",ink)
    return im

def upbit_timeline():
    bg=(250,235,220); ink=(73,48,37); red=(190,62,53); teal=(30,113,111); white=(255,251,244)
    im=Image.new("RGB",(1200,630),bg); d=ImageDraw.Draw(im)
    txt(d,(55,35),"Naver Financial and Dunamu: the proposed share swap",40,True,ink,fontpath=SERIF,width=1090)
    events=[
      ("Nov. 27, 2025","Merger announced","Each Dunamu share was to be exchanged for about 2.54 Naver Financial shares.",teal),
      ("Earlier review","Conditional approval suggested","An FTC examiner recommended approval if the companies adopted corrective measures.",teal),
      ("Dec. 30, 2026","Merger blocked","The FTC says corrective measures alone could not prevent anticompetitive behavior effectively.",red),
      ("After the decision","Companies to renegotiate","The companies agreed to renegotiate their share-swap agreement. Partnerships remain possible.",ink),
    ]
    d.line([(284,145),(284,510)],fill=(220,191,166),width=5)
    for i,(date,title,desc,col) in enumerate(events):
        y=112+i*112
        txt(d,(250,y+46),date,23,True,col,anchor="rm",width=195)
        d.ellipse([270,y+32,298,y+60],fill=col)
        d.rounded_rectangle([325,y,1145,y+96],radius=16,fill=white)
        txt(d,(350,y+9),title,26,True,col,width=770)
        words=desc.split(); lines=[""]
        for w in words:
            test=(lines[-1]+" "+w).strip()
            from make_evening_figures_dec28 import f, FR
            if d.textlength(test,font=f(FR,21))>765: lines.append(w)
            else: lines[-1]=test
        for j,l in enumerate(lines):
            txt(d,(350,y+43+j*23),l,20,fill=ink,width=770)
    footer(d,"Sources: Yonhap News Agency; Cointelegraph. Dec. 30, 2026.",ink)
    return im

FIGS={
T:[
 ("tao_prices_dec30","chart-wrapped-tao-prices-dec30-2026.webp",tao_prices,
  "Bar chart showing wrapped TAO at $175, about $40 and then $119, compared with native TAO at $163 on Dec. 30, 2026.",
  "Selected TAO and wrapped TAO prices during the incident. Graphic: PlainBTC. Source: CoinGecko data via Cointelegraph, Dec. 30, 2026."),
 ("tao_recovery_dec30","fact-bittensor-recovery-dec30-2026.webp",tao_recovery,
  "Fact card showing about 230,000 TAO moved in the attack, 91,000 TAO recovered, and a pledge to repay affected users.",
  "Bittensor's response to the attack. Graphic: PlainBTC. Sources: Unchained and Bittensor on GitHub, Dec. 30, 2026."),
],
K:[
 ("upbit_shares_dec30","chart-naver-upbit-market-shares-dec30-2026.webp",upbit_shares,
  "Bar chart showing Upbit with 70% of South Korean cryptocurrency trading and Naver with 52% to 62% across four markets.",
  "Market shares cited by the regulator. Graphic: PlainBTC. Sources: Yonhap News Agency and Digital Times, Dec. 30, 2026."),
 ("upbit_timeline_dec30","timeline-naver-dunamu-merger-dec30-2026.webp",upbit_timeline,
  "Timeline from the Nov. 27, 2025 merger announcement to the Dec. 30, 2026 rejection and the companies' plan to renegotiate.",
  "Key stages of the proposed Naver Financial and Dunamu merger. Graphic: PlainBTC. Sources: Yonhap News Agency and Cointelegraph."),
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
