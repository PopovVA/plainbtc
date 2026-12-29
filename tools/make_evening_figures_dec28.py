#!/usr/bin/env python3
"""Mid-article figures for the Dec. 28, 2026 evening articles: Nomura and Laser Digital; Aave and Kelp.
Usage: .venv/bin/python tools/make_evening_figures_dec28.py [slug]
Preserves existing translated alt text and captions.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import json, sys

ROOT = Path(__file__).resolve().parents[1]
FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
SERIF = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
N = "nomura-sells-laser-digital-marex-institutional-crypto-dec-2026"
A = "aave-approves-up-to-63-million-kelp-exploit-debt-dec-2026"

def f(p, s): return ImageFont.truetype(p, s)

def txt(d, xy, s, size=24, bold=False, fill=(30,30,30), anchor=None, width=None, fontpath=None):
    fp = fontpath or (FB if bold else FR)
    ft = f(fp, size)
    while width and d.textlength(s, font=ft) > width and size > 10:
        size -= 1
        ft = f(fp, size)
    d.text(xy, s, font=ft, fill=fill, anchor=anchor)

def footer(d, source, color):
    txt(d, (55, 590), source, 17, fill=color, anchor="lm", width=950)
    txt(d, (1145, 590), "PlainBTC", 19, True, color, anchor="rm")

def nomura_diagram():
    bg=(238, 246, 235); green=(31, 77, 57); light=(255,255,250); orange=(190, 91, 43)
    im=Image.new("RGB",(1200,630),bg); d=ImageDraw.Draw(im)
    txt(d,(55,38),"WHAT CHANGES, AND WHAT STAYS, AFTER THE SALE",34,True,green,width=1090)
    txt(d,(55,88),"Nomura and Marex announced the agreement on Dec. 28, 2026. Closing is expected in the first half of 2027.",21,fill=(70,94,77),width=1090)
    cols=[
      (green,(255,255,250),"CHANGES OWNER","Laser Digital","All shares (100%)","","Transfers from Nomura to Marex",["Secondary trading","Asset management","Venture capital investments"]),
      ((255,255,250),green,"STAYS WITH NOMURA","Nomura Group","Own digital asset","initiatives","Through its Digital Company",["Use of AI in digital assets","Onchain finance","Collaboration with BOOSTRY"]),
      ((244,220,190),(83,57,33),"CONTINUES","Working relationship","Nomura + Laser Digital","","Marex and Nomura may expand",["Existing relationship maintained","New cooperation under discussion","Possible services for Japan"]),
    ]
    # draw with consistent internal rows
    for i,c in enumerate(cols):
        x=55+i*370
        fill, fg, label, name, l1,l2,l3,items=c
        d.rounded_rectangle([x,140,x+350,555],radius=18,fill=fill)
        txt(d,(x+24,164),label,17,True,fg if i else (255,214,160))
        txt(d,(x+24,198),name,31,True,fg,width=305,fontpath=SERIF)
        txt(d,(x+24,258),(l1+" "+l2).strip(),23,True,fg,width=305)
        txt(d,(x+24,294),l3,19,fill=fg,width=305)
        d.line([(x+24,338),(x+326,338)],fill=fg,width=1)
        for j,it in enumerate(items):
            y=365+j*55
            d.ellipse([x+25,y+7,x+36,y+18],fill=fg)
            txt(d,(x+48,y),it,20,fill=fg,width=278)
    footer(d,"Sources: Nomura Holdings and Marex Group announcements, Dec. 28, 2026",green)
    return im

def nomura_fact():
    bg=(255,221,153); brown=(83,43,25); dark=(55,35,29)
    im=Image.new("RGB",(1200,630),bg); d=ImageDraw.Draw(im)
    d.rounded_rectangle([40,38,1160,552],radius=24,fill=(255,246,226))
    txt(d,(85,76),"WHAT NOMURA SAYS REMAINS",22,True,brown)
    txt(d,(78,110),"“",150,True,(224,137,76),fontpath=SERIF)
    lines=["Digital assets remain one of our core","businesses as we pursue opportunities","arising from digital innovation","in financial services."]
    for i,l in enumerate(lines):
        txt(d,(175,145+i*61),l,43,True,dark,width=930,fontpath=SERIF)
    d.line([(85,420),(1115,420)],fill=(225,195,150),width=2)
    txt(d,(85,447),"Kentaro Okuda, President and Group CEO of Nomura Holdings",25,True,brown)
    txt(d,(85,490),"Nomura expects the sale to have a limited impact on its consolidated results.",22,fill=dark)
    footer(d,"Source: Nomura Holdings announcement, Dec. 28, 2026",brown)
    return im

def aave_chart():
    bg=(242,241,250); purple=(64,43,128); mag=(190,65,137); dark=(43,35,75)
    im=Image.new("RGB",(1200,630),bg); d=ImageDraw.Draw(im)
    txt(d,(55,36),"TWO AAVE MARKETS, TWO RECOVERY PLANS",36,True,dark,width=1090)
    txt(d,(55,88),"WETH deficits remaining after the rsETH incident of April 18, 2026",22,fill=(89,80,120))
    # Plot bars to same scale
    maxv=52964; x0=55; maxw=850
    rows=[
      ("Aave V3 Core on Ethereum",52964,purple,"52,964 WETH", "Covered by this proposal: Aave DAO up to 39,639 ETH, plus DeFi United"),
      ("Aave V3 on Arbitrum",29835,mag,"29,835 WETH","Separate track: Aave plans to use ETH tied to the attacker after court proceedings"),
    ]
    for i,(lab,v,col,val,note) in enumerate(rows):
        y=155+i*174
        txt(d,(x0,y),lab,25,True,dark)
        w=maxw*v/maxv
        d.rounded_rectangle([x0,y+42,x0+w,y+108],radius=8,fill=col)
        txt(d,(x0+w+18,y+75),val,27,True,col,anchor="lm")
        txt(d,(x0,y+120),note,20,fill=(70,62,100),width=1090)
    d.rounded_rectangle([55,501,1145,551],radius=10,fill=(226,222,244))
    txt(d,(600,526),"Ethereum Core split: Aave DAO up to 75%   |   DeFi United at least 25%",22,True,purple,anchor="mm",width=1050)
    footer(d,"Source: TokenLogic proposal, Aave Governance Forum, Dec. 17, 2026 (data as of Dec. 16)",(89,80,120))
    return im

def aave_fact():
    bg=(24,67,65); mint=(174,235,210); white=(240,250,245); dark=(15,48,47)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    d.rectangle([0,0,1200,12],fill=mint)
    txt(d,(55,38),"AAVE'S RECOVERY: KEY CONDITIONS",35,True,white)
    txt(d,(55,88),"A voluntary, one-time contribution approved on Dec. 26, 2026",22,fill=mint)
    tiles=[
      ("No AAVE sold","Funded from ETH, bitcoin","and stablecoin holdings"),
      ("No borrowing","The DAO does not take on","debt for this contribution"),
      ("One step remains","Aave Labs to submit a separate","technical proposal"),
      ("29,835 WETH","Separate Arbitrum deficit,","not covered by this plan"),
    ]
    for i,(a,b,c) in enumerate(tiles):
        x=55+(i%2)*555; y=145+(i//2)*170
        d.rounded_rectangle([x,y,x+535,y+150],radius=16,fill=(34,86,82))
        txt(d,(x+26,y+18),a,38,True,mint,width=485)
        txt(d,(x+26,y+76),b,22,fill=white,width=485)
        txt(d,(x+26,y+106),c,22,fill=white,width=485)
    txt(d,(600,530),"The contribution creates no obligation to cover future losses.",24,True,white,anchor="mm",width=1090)
    footer(d,"Sources: Aave Governance Forum (TokenLogic); Cointelegraph, Dec. 28, 2026",mint)
    return im

FIGS={
N:[
 ("nomura_diagram_dec28eve","compare-nomura-laser-digital-sale-dec-2026.webp",nomura_diagram,
  "Three-column diagram: Nomura transfers 100% of Laser Digital to Marex; Nomura keeps its own digital asset initiatives; the companies will continue working together.",
  "What changes and what stays under the agreed sale. Graphic: PlainBTC. Sources: Nomura Holdings and Marex Group, Dec. 28, 2026."),
 ("nomura_fact_dec28eve","fact-nomura-okuda-digital-assets-dec-2026.webp",nomura_fact,
  "Quote card with Nomura CEO Kentaro Okuda saying digital assets remain one of Nomura's core businesses as it pursues opportunities from digital innovation in financial services.",
  "Kentaro Okuda on Nomura's plans after the sale. Graphic: PlainBTC. Source: Nomura Holdings, Dec. 28, 2026."),
],
A:[
 ("aave_chart_dec28eve","chart-aave-weth-deficits-dec-2026.webp",aave_chart,
  "Bar chart comparing WETH deficits: 52,964 WETH on Aave V3 Core on Ethereum, covered by this proposal, and 29,835 WETH on Aave V3 on Arbitrum, handled separately.",
  "The two deficits and their recovery plans. Chart: PlainBTC. Source: TokenLogic, Aave Governance Forum, Dec. 17, 2026."),
 ("aave_fact_dec28eve","fact-aave-recovery-conditions-dec-2026.webp",aave_fact,
  "Fact card: Aave's contribution involves no sale of AAVE and no borrowing, and a separate technical proposal is still needed. It is a voluntary, one-time contribution.",
  "Conditions of Aave's contribution. Graphic: PlainBTC. Sources: Aave Governance Forum and Cointelegraph, December 2026."),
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
        result.append({"id":fid,"src":f"/assets/img/{slug}/{name}","file":name,"w":1200,"h":630,"alt":al,"caption":ca})
        print(name,(out/name).stat().st_size)
    oldp.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")

if __name__=="__main__":
    for s in (sys.argv[1:] or list(FIGS)):
        build(s)
