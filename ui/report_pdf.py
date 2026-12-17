"""A4 인쇄용 구매전략서. 긴 의견과 출처는 다음 페이지로 이어서 표시."""
from io import BytesIO
from pathlib import Path
import os


def render_pdf(d):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen.canvas import Canvas

    folder = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    if (folder / "malgun.ttf").is_file():
        regular, bold = "ReportMalgun", "ReportMalgunBold"
        for name, file in [(regular, "malgun.ttf"), (bold, "malgunbd.ttf")]:
            if name not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(name, str(folder / file)))
    else:
        regular = bold = "HYSMyeongJo-Medium"
        pdfmetrics.registerFont(UnicodeCIDFont(regular))

    output = BytesIO()
    c = Canvas(output, pagesize=A4)
    c.setTitle("배추 구매전략 보고서")
    width, height = A4
    ink, green, muted, light = "#18362E", "#10513F", "#516960", "#E8F5ED"
    left, right = 34, width-34
    span = right-left

    def box(x,y,w,h,color):
        c.setFillColor(color)
        c.rect(x,height-y-h,w,h,fill=1,stroke=0)

    def text(x,y,s,size=10,heavy=False,color=ink,align="left",limit=None):
        font = bold if heavy else regular
        if limit:
            size = min(size, size*limit/max(1,pdfmetrics.stringWidth(s,font,size)))
        c.setFont(font,size)
        c.setFillColor(color)
        fn = {"left":c.drawString,"right":c.drawRightString,"center":c.drawCentredString}[align]
        fn(x,height-y,s)

    def foot():
        box(left,798,span,0.6,"#BACEC3")
        text(left,815,"배추 구매 도우미   /   연습용 데이터" if d["practice"] else "배추 구매 도우미",9,True,green)
        text(right,815,f'{d["state"]}    ·    {c.getPageNumber():02d}',9,True,green,"right")

    def room(y, amount):
        if y+amount < 792:
            return y
        foot()
        c.showPage()
        text(left,40,d["title"],10,True,green)
        return 68

    def paragraph(y,content,max_width=span,size=9.5):
        for raw in content.splitlines():
            words = raw.split()
            line = ""
            for word in words:
                trial = (line+" "+word).strip()
                if pdfmetrics.stringWidth(trial,regular,size)>max_width:
                    if line:
                        y=room(y,14)
                        text(left,y,line,size)
                        y+=14
                    line=""
                    for ch in word:
                        if pdfmetrics.stringWidth(line+ch,regular,size)>max_width:
                            y=room(y,14)
                            text(left,y,line,size)
                            y+=14
                            line=""
                        line+=ch
                else:
                    line=trial
            if line:
                y=room(y,14)
                text(left,y,line,size)
                y+=14
        return y

    box(left,31,span,3,green)
    text(left,63,"배추 구매전략 보고서",21,True)
    text(right,61,d["state"],13,True,green,"right")
    text(left,84,d["title"],9.5,False,muted)
    text(right,84,d["decision"],8.5,False,muted,"right",200)
    box(left,99,span,70,green)
    for i,(label,value,unit) in enumerate(d["metrics"]):
        x=left+15+i*span/3
        text(x,122,label,9.5,False,"#D6EFE2")
        text(x,151,value+" "+unit,18,True,"#CBF48B" if i==2 else "#FFFFFF",limit=span/3-25)
    text(left,195,"배추 가격 전망",12,True)
    text(right,195,d["range_text"],9,False,muted,"right")
    prices=d["prices"]
    delta=max(prices)-min(prices)
    points=[(left+28+i*(span-56)/4, 257-36*(v-min(prices))/delta if delta else 239)
            for i,v in enumerate(prices)]
    c.setStrokeColor(green)
    c.setLineWidth(1.7)
    for i,(x,y) in enumerate(points):
        if i:
            px,py=points[i-1]
            c.line(px,height-py,x,height-y)
        c.setFillColor(green)
        c.circle(x,height-y,2.9,fill=1,stroke=0)
        text(x,y-8,f"{prices[i]:,}",10,True,green,"center")
        text(x,275,f"{i}주 뒤" if i else "기준 주",9,False,muted,"center")
    box(left,287,span,0.6,"#CAD9D0")
    text(left,306,"공급 위험  "+d["risk"],11,True,"#A43C20" if d["risk"]=="높음" else green)
    y=paragraph(323,d["reasons"])
    for index,(title,columns,rows) in enumerate(d["tables"]):
        y=room(y,56+19*len(rows))
        text(left,y+14,title,12,True)
        text(right,y+14,d["delivery"] if index else d["totals"],9,False,muted,"right")
        y+=23
        positions=[0,.32,.55,.79,1] if not index else [0,.43,.76,1]
        for n,row in enumerate([columns]+rows):
            focus=row[0] in ("기준","이번 주")
            if focus or not n:
                box(left,y,span,19,light if focus else "#F2F5F3")
            for i,value in enumerate(row):
                x=left+positions[i]*span+(-8 if i else 8)
                text(x,y+13,value,9 if not n else 9.5,focus or not n,green if focus else ink,"right" if i else "left")
            y+=19
            box(left,y,span,.35,"#CFDCD4")
        y+=7
    y=room(y,49)
    text(left,y+13,"구매 의견",12,True)
    text(right,y+13,d["mode"],9,False,muted,"right")
    y=paragraph(y+31,d["note"])
    y=room(y,38)
    text(left,y+12,d["source_title"],10,True,green)
    y+=28
    if not d["sources"]:
        text(left,y,"해당 기간에 일치하는 자료가 없습니다.",9,False,muted)
    for title,source,day,url in d["sources"]:
        y=room(y,14)
        text(left,y,title,9,False,green if url else ink,limit=span-196)
        text(right,y,source+"   "+day,8,False,muted,"right",189)
        if url:
            c.linkURL(url,(left,height-y-3,right,height-y+10),relative=0)
        y+=14
    foot()
    c.save()
    return output.getvalue()
