#!/usr/bin/env python3
"""Mid-article figures for the Dec. 29, 2026 afternoon articles."""
from pathlib import Path
from PIL import Image, ImageDraw
import json, sys
from make_evening_figures_dec28 import txt, footer, SERIF

ROOT = Path(__file__).resolve().parents[1]
C = "judge-stays-cftc-single-stock-perpetuals-kalshi-coinbase-bitnomial-dec-2026"
B = "brasil-bitcoin-suspends-platform-estimated-6-6-million-theft-dec-2026"

def block(d,x,y,w,h,fill):
    d.rounded_rectangle([x,y,x+w,y+h],radius=16,fill=fill)

def cftc_timeline():
    bg=(255,247,239); ink=(73,30,39); red=(190,42,48); brown=(126,91,82)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,35),"From CFTC approvals to the court stay",43,True,ink,fontpath=SERIF,width=1090)
    txt(d,(55,95),"Single-stock perpetual contracts in the United States, 2026",23,fill=brown)
    d.line([(110,166),(110,530)],fill=(225,190,174),width=6)
    rows=[
      ("MAY 29","CFTC approves Kalshi's Bitcoin perpetual as a futures contract",False),
      ("SEP 18","Kalshi, Bitnomial and Coinbase apply to list stock perpetuals",False),
      ("NOV 3","Stock perpetuals are approved; Kalshi launches trading",False),
      ("DEC 7","Bitnomial launches its stock perpetuals",False),
      ("DEC 15","Coinbase launches its stock perpetuals",False),
      ("DEC 29","Federal judge stays the November 3 approvals",True),
    ]
    for i,(date,desc,last) in enumerate(rows):
        y=180+i*69
        d.ellipse([97,y-13,123,y+13],fill=red if last else ink)
        if last: block(d,145,y-30,1000,60,(250,220,207))
        txt(d,(165,y),date,25,True,red if last else ink,anchor="lm")
        txt(d,(310,y),desc,25,last,red if last else ink,anchor="lm",width=810)
    footer(d,"Source: U.S. District Court, S.D.N.Y., Dec. 29, 2026",ink)
    return im

def cftc_margin():
    bg=(255,232,225); ink=(73,30,39); red=(190,42,48); green=(83,100,48)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,35),"Exposure with $2,000 in margin",44,True,ink,fontpath=SERIF)
    txt(d,(55,96),"Comparison described by the court",23,fill=ink)
    # Same horizontal scale for both bars.
    scale=.066
    block(d,55,150,1090,180,(255,252,245))
    txt(d,(85,168),"Buying stock on margin",28,True,ink)
    txt(d,(1115,174),"Initial margin: 50%",23,fill=ink,anchor="ra")
    d.rounded_rectangle([85,232,85+4000*scale,291],radius=8,fill=green)
    txt(d,(100+4000*scale,261),"$4,000",32,True,green,anchor="lm")

    block(d,55,350,1090,205,(255,252,245))
    txt(d,(85,367),"Kalshi stock perpetual",28,True,ink)
    txt(d,(1115,373),"Minimum margin (unhedged): 15% to 15.5%",23,fill=ink,anchor="ra",width=500)
    d.rounded_rectangle([85,424,85+12900*scale,480],radius=8,fill=red)
    d.rectangle([85+12900*scale-8,424,85+13300*scale,480],fill=(226,117,105))
    txt(d,(85,493),"Roughly $12,900 to $13,300",29,True,red)
    footer(d,"Source: U.S. District Court, S.D.N.Y., Dec. 29, 2026. Both bars use the same scale.",ink)
    return im

def brasil_chart():
    bg=(239,248,235); ink=(0,65,53); green=(0,124,86); gold=(240,184,35); coral=(226,91,76)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,34),"Brasil Bitcoin: estimated flows on Dec. 29",43,True,ink,fontpath=SERIF,width=1090)
    txt(d,(55,93),"Approximate amounts in US dollars. The categories overlap and should not be added together.",22,fill=ink,width=1090)
    rows=[
      ("Total estimated theft",6.6,"$6.6M",green),
      ("Reached the wallets after the theft began",3.9,"$3.9M",gold),
      ("Removed in the initial sweep",2.6,"$2.6M",ink),
      ("Taken after the first public alert",2.5,"$2.5M",coral),
    ]
    for i,(name,v,label,col) in enumerate(rows):
        y=145+i*103
        txt(d,(55,y),name,24,True,ink)
        w=950*v/6.6
        d.rounded_rectangle([55,y+36,55+w,y+85],radius=7,fill=col)
        txt(d,(70+w,y+60),label,29,True,ink,anchor="lm")
    footer(d,"Source: Bitquery, Dec. 29, 2026. Exchange has not confirmed loss estimates.",ink)
    return im

def brasil_fact():
    bg=(37,42,39); white=(255,251,235); yellow=(255,211,69); green=(111,211,164); muted=(196,204,193)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,35),"Brasil Bitcoin and its December reserves report",41,True,white,fontpath=SERIF,width=1090)
    block(d,55,120,515,425,(52,89,72))
    txt(d,(90,143),"43%",145,True,yellow,fontpath=SERIF)
    for i,s in enumerate(["About 29 BTC taken on Dec. 29,","compared with the Bitcoin the","exchange reported on Dec. 10."]):
        txt(d,(90,355+i*43),s,27,fill=white,width=450)
    block(d,595,120,550,425,(61,61,57))
    txt(d,(630,148),"Reserves comparison",32,True,green,fontpath=SERIF,width=480)
    lines=[
      ("NOV 30","Court orders reserve disclosure"),
      ("DEC 10","Exchange publishes first report"),
      ("DEC 29","Wallet security incident"),
    ]
    for i,(day,desc) in enumerate(lines):
        y=220+i*72
        txt(d,(630,y),day,21,True,yellow)
        txt(d,(750,y),desc,21,fill=white,width=365)
    for i,s in enumerate(["Balances change daily. Current","reserves and ability to cover","losses remain unclear."]):
        txt(d,(630,440+i*31),s,22,fill=muted,width=480)
    footer(d,"Sources: Bitquery; Cointelegraph citing Finsiders, Dec. 29, 2026",white)
    return im

FIGS={
C:[
 ("cftc_timeline_dec29","timeline-cftc-stock-perpetuals-dec29-2026.webp",cftc_timeline,
  "Timeline from the CFTC's May 29, 2026 approval of a Bitcoin perpetual to the Dec. 29 court stay of single-stock perpetual approvals.",
  "How US single-stock perpetuals launched and were suspended. Graphic: PlainBTC. Source: U.S. District Court, S.D.N.Y., Dec. 29, 2026."),
 ("cftc_margin_dec29","chart-cftc-stock-perpetual-margin-dec29-2026.webp",cftc_margin,
  "Bar chart comparing exposure with $2,000 in margin: $4,000 when buying stock on margin and roughly $12,900 to $13,300 through a Kalshi stock perpetual.",
  "Margin requirements and resulting exposure. Chart: PlainBTC. Source: U.S. District Court, S.D.N.Y., Dec. 29, 2026."),
],
B:[
 ("brasil_chart_dec29","chart-brasil-bitcoin-flows-dec29-2026.webp",brasil_chart,
  "Bar chart of Bitquery estimates: $6.6 million total theft, $3.9 million that arrived after the theft began, $2.6 million in the initial sweep and $2.5 million after the first public alert.",
  "Overlapping estimates of funds removed from Brasil Bitcoin wallets. Chart: PlainBTC. Source: Bitquery, Dec. 29, 2026."),
 ("brasil_fact_dec29","fact-brasil-bitcoin-reserves-dec29-2026.webp",brasil_fact,
  "Fact card showing that about 29 BTC taken from Brasil Bitcoin equaled 43% of the Bitcoin in its Dec. 10 reserves report, alongside a timeline of reserve disclosure.",
  "The theft compared with Brasil Bitcoin's earlier reserves report. Graphic: PlainBTC. Sources: Bitquery and Cointelegraph."),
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
        al.setdefault("en",alt); ca.setdefault("en",cap)
        result.append({"id":fid,"src":"/assets/img/%s/%s" % (slug,name),"file":name,"w":1200,"h":630,"alt":al,"caption":ca})
        print(name,(out/name).stat().st_size)
    oldp.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")

if __name__=="__main__":
    for s in (sys.argv[1:] or list(FIGS)):
        build(s)
