from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps
import os, random, math

OUT = os.path.join(os.path.dirname(__file__), "petlog-prototype-v2.png")
REF = r"C:\Users\Lexie\AppData\Local\Temp\codex-clipboard-15b67ae5-bd81-482f-9b11-67eb9eb7caa4.png"

W, H = 3200, 1900
BG = "#EFE8DE"
PAPER = "#F7F3EA"
SURFACE = "#FFFDF8"
INK = "#302B27"
MUTED = "#7D746B"
LINE = "#DED7CC"
CORAL = "#C96F58"
CORAL_PALE = "#F3DDD4"
ALMOND = "#E7C98D"
ALMOND_PALE = "#F3E8D2"
BLUE = "#9AAEB2"
BLUE_PALE = "#E5ECEC"
BRICK = "#B95C4F"
CALM = "#58797A"

FONT_REG = r"C:\Windows\Fonts\NotoSansSC-VF.ttf"
FONT_BOLD = r"C:\Windows\Fonts\msyhbd.ttc"


def font(size, bold=False):
    return ImageFont.truetype(FONT_BOLD if bold else FONT_REG, size)


def txt(draw, xy, text, size, fill=INK, bold=False, anchor=None, spacing=4):
    draw.multiline_text(xy, text, font=font(size, bold), fill=fill, anchor=anchor, spacing=spacing)


def rr(draw, box, radius, fill, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def line(draw, points, fill=LINE, width=2, joint="curve"):
    draw.line(points, fill=fill, width=width, joint=joint)


def crop_fit(img, size, focus=(0.5, 0.5)):
    return ImageOps.fit(img, size, method=Image.Resampling.LANCZOS, centering=focus)


def paste_round(base, img, box, radius=18):
    x1, y1, x2, y2 = box
    w, h = x2 - x1, y2 - y1
    fitted = crop_fit(img, (w, h))
    mask = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle((0, 0, w, h), radius=radius, fill=255)
    base.paste(fitted, (x1, y1), mask)


def circle_image(base, img, center, diameter):
    x, y = center
    fitted = crop_fit(img, (diameter, diameter), focus=(0.5, 0.45))
    mask = Image.new("L", (diameter, diameter), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, diameter, diameter), fill=255)
    base.paste(fitted, (x - diameter // 2, y - diameter // 2), mask)


def icon(draw, kind, x, y, color=INK, scale=1.0):
    s = scale
    if kind == "bell":
        draw.arc((x-10*s, y-10*s, x+10*s, y+11*s), 190, 350, fill=color, width=max(2, int(2*s)))
        line(draw, [(x-10*s, y+4*s), (x+10*s, y+4*s)], color, max(2, int(2*s)))
        draw.ellipse((x-2*s, y+6*s, x+2*s, y+10*s), fill=color)
    elif kind == "camera":
        rr(draw, (x-14*s, y-9*s, x+14*s, y+10*s), 5*s, None, color, max(2, int(2*s)))
        draw.ellipse((x-5*s, y-5*s, x+5*s, y+5*s), outline=color, width=max(2, int(2*s)))
        rr(draw, (x-7*s, y-13*s, x+3*s, y-8*s), 2*s, color)
    elif kind == "mic":
        rr(draw, (x-5*s, y-13*s, x+5*s, y+4*s), 5*s, None, color, max(2, int(2*s)))
        draw.arc((x-10*s, y-2*s, x+10*s, y+12*s), 0, 180, fill=color, width=max(2, int(2*s)))
        line(draw, [(x, y+12*s), (x, y+17*s)], color, max(2, int(2*s)))
        line(draw, [(x-5*s, y+17*s), (x+5*s, y+17*s)], color, max(2, int(2*s)))
    elif kind == "play":
        draw.polygon([(x-4*s, y-7*s), (x+8*s, y), (x-4*s, y+7*s)], fill=color)
    elif kind == "full":
        line(draw, [(x-10*s,y-4*s),(x-10*s,y-10*s),(x-4*s,y-10*s)], color, max(2,int(2*s)))
        line(draw, [(x+10*s,y-4*s),(x+10*s,y-10*s),(x+4*s,y-10*s)], color, max(2,int(2*s)))
        line(draw, [(x-10*s,y+4*s),(x-10*s,y+10*s),(x-4*s,y+10*s)], color, max(2,int(2*s)))
        line(draw, [(x+10*s,y+4*s),(x+10*s,y+10*s),(x+4*s,y+10*s)], color, max(2,int(2*s)))
    elif kind == "calendar":
        rr(draw, (x-11*s,y-9*s,x+11*s,y+11*s), 3*s, None, color, max(2,int(2*s)))
        line(draw, [(x-11*s,y-3*s),(x+11*s,y-3*s)], color, max(2,int(2*s)))
        line(draw, [(x-6*s,y-13*s),(x-6*s,y-6*s)], color, max(2,int(2*s)))
        line(draw, [(x+6*s,y-13*s),(x+6*s,y-6*s)], color, max(2,int(2*s)))
    elif kind == "arrow":
        line(draw, [(x-5*s,y-8*s),(x+3*s,y),(x-5*s,y+8*s)], color, max(2,int(2*s)))
    elif kind == "plus":
        line(draw, [(x-8*s,y),(x+8*s,y)], color, max(2,int(2*s)))
        line(draw, [(x,y-8*s),(x,y+8*s)], color, max(2,int(2*s)))
    elif kind == "heart":
        draw.arc((x-11*s,y-10*s,x,y), 180, 360, fill=color, width=max(2,int(2*s)))
        draw.arc((x,y-10*s,x+11*s,y), 180, 360, fill=color, width=max(2,int(2*s)))
        line(draw, [(x-11*s,y-2*s),(x,y+11*s),(x+11*s,y-2*s)], color, max(2,int(2*s)))
    elif kind == "drop":
        draw.polygon([(x,y-12*s),(x-8*s,y+1*s),(x-6*s,y+8*s),(x,y+11*s),(x+6*s,y+8*s),(x+8*s,y+1*s)], outline=color, fill=None)
    elif kind == "gear":
        draw.ellipse((x-9*s,y-9*s,x+9*s,y+9*s), outline=color, width=max(2,int(2*s)))
        draw.ellipse((x-3*s,y-3*s,x+3*s,y+3*s), outline=color, width=max(2,int(2*s)))
        for a in range(0, 360, 45):
            r1, r2 = 10*s, 14*s
            x1, y1 = x + math.cos(math.radians(a))*r1, y + math.sin(math.radians(a))*r1
            x2, y2 = x + math.cos(math.radians(a))*r2, y + math.sin(math.radians(a))*r2
            line(draw, [(x1,y1),(x2,y2)], color, max(2,int(2*s)))
    elif kind == "home":
        line(draw, [(x-12*s,y-1*s),(x,y-12*s),(x+12*s,y-1*s)], color, max(2,int(2*s)))
        line(draw, [(x-9*s,y-2*s),(x-9*s,y+11*s),(x+9*s,y+11*s),(x+9*s,y-2*s)], color, max(2,int(2*s)))
    elif kind == "book":
        rr(draw, (x-12*s,y-12*s,x+12*s,y+12*s), 2*s, None, color, max(2,int(2*s)))
        line(draw, [(x,y-10*s),(x,y+10*s)], color, max(2,int(2*s)))
    elif kind == "person":
        draw.ellipse((x-5*s,y-12*s,x+5*s,y-2*s), outline=color, width=max(2,int(2*s)))
        draw.arc((x-12*s,y+1*s,x+12*s,y+16*s), 180, 360, fill=color, width=max(2,int(2*s)))


def screen_shadow(canvas, box, radius=38):
    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    x1,y1,x2,y2 = box
    sd.rounded_rectangle((x1+8,y1+16,x2+8,y2+16), radius=radius, fill=(76,60,45,40))
    shadow = shadow.filter(ImageFilter.GaussianBlur(20))
    canvas.alpha_composite(shadow)


def nav(draw, x, y, active):
    rr(draw, (x, y, x+540, y+82), 0, SURFACE)
    line(draw, [(x, y), (x+540, y)], LINE, 2)
    items = [("home", "看护"), ("camera", "Vlog"), ("book", "档案"), ("person", "我的")]
    for i, (kind, label) in enumerate(items):
        cx = x + 68 + i*135
        col = CORAL if i == active else MUTED
        icon(draw, kind, cx, y+26, col, 0.8)
        txt(draw, (cx, y+56), label, 17, col, bold=i==active, anchor="mm")


def header_status(draw, x, y):
    txt(draw, (x+26, y+19), "9:41", 15, INK, bold=True)
    txt(draw, (x+468, y+19), "▮▮▮  ◉", 12, INK, anchor="ra")


def top_rule(draw, x, y, title, right_kind=None):
    txt(draw, (x+30, y+68), title, 30, INK, bold=True)
    if right_kind:
        icon(draw, right_kind, x+510, y+76, INK, 0.9)


def draw_photo_strip(draw, x, y, w, labels):
    rr(draw, (x, y, x+w, y+54), 12, BLUE_PALE)
    txt(draw, (x+16, y+28), "9月", 18, INK, bold=True, anchor="lm")
    for i, lab in enumerate(labels):
        cx = x+110+i*64
        if lab == "8":
            draw.ellipse((cx-20,y+7,cx+20,y+47), fill=CORAL)
            txt(draw, (cx, y+27), lab, 16, SURFACE, bold=True, anchor="mm")
        else:
            txt(draw, (cx, y+27), lab, 15, MUTED, anchor="mm")


def graph(draw, x, y, w, h):
    for i in range(4):
        yy = y + i*h/3
        line(draw, [(x,yy),(x+w,yy)], LINE, 1)
    for i in range(4):
        xx = x + i*w/3
        line(draw, [(xx,y),(xx,y+h)], LINE, 1)
    vals = [0.70,0.63,0.62,0.56,0.53,0.43,0.35,0.26,0.14]
    pts=[]
    for i,v in enumerate(vals):
        px=x+i*w/(len(vals)-1)
        py=y+v*h
        pts.append((px,py))
    line(draw, pts, CORAL, 4)
    for px,py in pts:
        draw.ellipse((px-5,py-5,px+5,py+5), fill=SURFACE, outline=CORAL, width=3)
    txt(draw, (x, y+h+26), "6月", 14, MUTED)
    txt(draw, (x+w/2-22, y+h+26), "7月", 14, MUTED)
    txt(draw, (x+w-30, y+h+26), "9月", 14, MUTED)


def record_row(draw, x, y, icon_kind, title, detail, accent=INK):
    icon(draw, icon_kind, x+18, y+25, accent, 0.7)
    txt(draw, (x+50, y+12), title, 17, INK, bold=True)
    txt(draw, (x+50, y+38), detail, 14, MUTED)
    icon(draw, "arrow", x+500, y+25, MUTED, 0.65)
    line(draw, [(x+50,y+66),(x+510,y+66)], LINE, 1)


def build():
    random.seed(7)
    canvas = Image.new("RGBA", (W,H), BG)
    draw = ImageDraw.Draw(canvas)
    for _ in range(18000):
        x, y = random.randrange(W), random.randrange(H)
        c = (110, 92, 70, random.randrange(3, 12))
        draw.point((x,y), fill=c)

    ref = Image.open(REF).convert("RGB")
    hero = ref.crop((330,145,594,382))
    avatar = ref.crop((38,118,92,174))
    avatar2 = ref.crop((332,119,388,173))

    txt(draw, (90, 65), "PetLog", 40, INK, bold=True)
    txt(draw, (90, 112), "Quiet Companionship · 移动端视觉原型", 18, MUTED)
    txt(draw, (2810, 76), "WARM / EDITORIAL / TRUSTED", 14, MUTED, anchor="ra")
    swatches = [(CORAL,"陶土珊瑚"),(ALMOND,"杏仁米"),(BLUE,"雾霾蓝"),(INK,"炭褐")]
    sx = 2500
    for i,(col,label) in enumerate(swatches):
        draw.ellipse((sx+i*80,100,sx+26+i*80,126), fill=col)
        txt(draw, (sx+i*80, 136), label, 12, MUTED, anchor="ma")

    xs = [90, 825, 1560, 2295]
    sy, sw, sh = 185, 600, 1180
    for x in xs:
        screen_shadow(canvas, (x,sy,x+sw,sy+sh), 34)
        rr(draw, (x,sy,x+sw,sy+sh), 34, PAPER)

    x,y=xs[0],sy
    header_status(draw,x,y)
    txt(draw,(x+30,y+64),"PetLog",27,INK,bold=True)
    line(draw,[(x+146,y+62),(x+154,y+52),(x+164,y+62)],CORAL,3)
    icon(draw,"bell",x+530,y+74,INK,0.9)
    circle_image(canvas, avatar, (x+58,y+143), 58)
    txt(draw,(x+100,y+118),"可乐",22,INK,bold=True)
    txt(draw,(x+156,y+124),"⌄",18,MUTED)
    txt(draw,(x+100,y+150),"英国短毛猫 · 3 岁 · 4.2kg",14,MUTED)
    txt(draw,(x+100,y+176),"在客厅休息 · 2 分钟前",14,CALM)
    rr(draw,(x+418,y+112,x+558,y+154),20,CORAL_PALE)
    txt(draw,(x+488,y+133),"安心在线",14,CORAL,bold=True,anchor="mm")
    paste_round(canvas, hero, (x+30,y+205,x+570,y+495), 20)
    rr(draw,(x+48,y+223,x+164,y+260),18,(48,43,39,190))
    txt(draw,(x+106,y+242),"客厅摄像头",14,SURFACE,bold=True,anchor="mm")
    rr(draw,(x+478,y+223,x+550,y+260),16,(48,43,39,190))
    draw.ellipse((x+490,y+237,x+498,y+245),fill=CORAL)
    txt(draw,(x+524,y+242),"LIVE",13,SURFACE,bold=True,anchor="mm")
    rr(draw,(x+30,y+432,x+570,y+495),0,(48,43,39,200))
    for cx,kind,label in [(x+120,"mic","对讲"),(x+300,"camera","抓拍"),(x+480,"full","全屏")]:
        icon(draw,kind,cx,y+458,SURFACE,0.75)
        txt(draw,(cx,y+482),label,12,SURFACE,anchor="mm")
    rr(draw,(x+30,y+518,x+570,y+602),18,SURFACE,LINE,1)
    stats=[("状态","安静休息"),("室温","25°C"),("湿度","55%"),("空气","良好")]
    for i,(lab,val) in enumerate(stats):
        cx=x+76+i*132
        txt(draw,(cx,y+540),lab,12,MUTED,anchor="ma")
        txt(draw,(cx,y+574),val,16,CALM if i==3 else INK,bold=i in (0,3),anchor="ma")
        if i<3: line(draw,[(cx+68,y+534),(cx+68,y+586)],LINE,1)
    rr(draw,(x+30,y+622,x+570,y+752),18,ALMOND_PALE)
    icon(draw,"drop",x+62,y+660,BRICK,0.8)
    txt(draw,(x+94,y+646),"今天饮水量比平时低 18%",17,BRICK,bold=True)
    txt(draw,(x+94,y+677),"09:24 · 建议关注 · 先检查饮水器",13,MUTED)
    rr(draw,(x+388,y+700,x+478,y+735),16,SURFACE,LINE,1)
    txt(draw,(x+433,y+717),"查看原因",12,INK,anchor="mm")
    rr(draw,(x+486,y+700,x+552,y+735),16,CORAL)
    txt(draw,(x+519,y+717),"处理",12,SURFACE,bold=True,anchor="mm")
    txt(draw,(x+30,y+790),"快捷照护",19,INK,bold=True)
    quick=[("mic","对讲"),("heart","熟悉声音"),("drop","投喂零食"),("gear","环境调节")]
    for i,(kind,label) in enumerate(quick):
        cx=x+74+i*140
        draw.ellipse((cx-29,y+817,cx+29,y+875),fill=SURFACE,outline=LINE,width=1)
        icon(draw,kind,cx,y+846,CORAL,0.65)
        txt(draw,(cx,y+897),label,12,MUTED,anchor="ma")
    nav(draw,x+30,y+1068,0)

    x,y=xs[1],sy
    header_status(draw,x,y)
    top_rule(draw,x,y,"可乐的日记","calendar")
    txt(draw,(x+30,y+112),"9月8日 · 星期一",16,MUTED)
    paste_round(canvas, hero, (x+30,y+160,x+570,y+480), 22)
    rr(draw,(x+52,y+184,x+190,y+222),18,(255,253,248,225))
    draw.ellipse((x+65,y+199,x+73,y+207),fill=CORAL)
    txt(draw,(x+126,y+203),"今日自动整理",13,INK,bold=True,anchor="mm")
    draw.ellipse((x+66,y+386,x+124,y+444),fill=(48,43,39,215))
    icon(draw,"play",x+95,y+415,SURFACE,1.0)
    rr(draw,(x+420,y+416,x+548,y+457),18,(48,43,39,200))
    txt(draw,(x+484,y+436),"01:18",14,SURFACE,bold=True,anchor="mm")
    txt(draw,(x+54,y+451),"阳光、午睡，还有一次成功的偷吃",15,SURFACE,bold=True)
    txt(draw,(x+30,y+520),"往期日记",21,INK,bold=True)
    draw_photo_strip(draw,x+30,y+560,540,["5","6","7","8","9","10","11"])
    vlog_rows=[("慵懒的周日","9月7日 · 00:42"),("躲猫猫大师","9月6日 · 00:35"),("元气早晨","9月5日 · 00:29")]
    for i,(title,detail) in enumerate(vlog_rows):
        yy=y+646+i*112
        paste_round(canvas,hero,(x+30,yy,x+132,yy+82),14)
        txt(draw,(x+156,yy+14),title,17,INK,bold=True)
        txt(draw,(x+156,yy+47),detail,14,MUTED)
        icon(draw,"arrow",x+540,yy+41,MUTED,0.7)
        line(draw,[(x+156,yy+96),(x+570,yy+96)],LINE,1)
    txt(draw,(x+30,y+1014),"把每一天，留成可回看的小片段。",15,CORAL)
    nav(draw,x+30,y+1068,1)

    x,y=xs[2],sy
    header_status(draw,x,y)
    top_rule(draw,x,y,"档案","book")
    circle_image(canvas,avatar,(x+70,y+139),62)
    txt(draw,(x+116,y+113),"可乐",22,INK,bold=True)
    txt(draw,(x+116,y+145),"英国短毛猫 · 3 岁 · 4.2kg",14,MUTED)
    txt(draw,(x+116,y+170),"已绝育 · 最近更新 2 分钟前",14,MUTED)
    icon(draw,"plus",x+526,y+142,CORAL,0.7)
    rr(draw,(x+30,y+210,x+570,y+322),18,BLUE_PALE)
    txt(draw,(x+54,y+236),"最近整体状态稳定，但体重在过去三个月",16,INK,bold=True)
    txt(draw,(x+54,y+264),"上升约 8%",16,INK,bold=True)
    txt(draw,(x+54,y+295),"来源：体重与日常记录 · 更新于 9月8日 09:24",12,MUTED)
    rr(draw,(x+426,y+267,x+548,y+304),18,SURFACE,LINE,1)
    txt(draw,(x+487,y+285),"查看解读",13,CALM,bold=True,anchor="mm")
    for i,(lab,active) in enumerate([("体重",1),("体温",0),("排便",0)]):
        xx=x+30+i*180
        txt(draw,(xx+90,y+362),lab,15,CORAL if active else MUTED,bold=active,anchor="mm")
        if active: line(draw,[(xx+40,y+385),(xx+140,y+385)],CORAL,3)
    txt(draw,(x+30,y+420),"体重",15,MUTED)
    txt(draw,(x+30,y+448),"4.2kg",30,INK,bold=True)
    txt(draw,(x+438,y+430),"较上月",13,MUTED)
    txt(draw,(x+438,y+456),"+8% ↑",18,CORAL,bold=True)
    graph(draw,x+42,y+500,490,155)
    txt(draw,(x+30,y+725),"档案记录",20,INK,bold=True)
    rows=[("heart","体重记录","最近 9月8日 · 4.2kg"),("drop","疫苗记录","下次 11月20日"),("gear","驱虫记录","最近 9月1日 · 已完成"),("book","饮食记录","皇家 · 40g/餐")]
    for i,(kind,title,detail) in enumerate(rows):
        record_row(draw,x+30,y+755+i*72,kind,title,detail,CORAL if i==0 else CALM)
    rr(draw,(x+30,y+1052,x+570,y+1094),20,SURFACE,LINE,1)
    txt(draw,(x+300,y+1073),"⌄  一键导出",14,CALM,bold=True,anchor="mm")
    nav(draw,x+30,y+1068,2)

    x,y=xs[3],sy
    header_status(draw,x,y)
    top_rule(draw,x,y,"我的")
    circle_image(canvas,avatar2,(x+68,y+139),70)
    txt(draw,(x+122,y+116),"梁欣",22,INK,bold=True)
    txt(draw,(x+122,y+151),"liangxin@xxx.com",14,MUTED)
    icon(draw,"arrow",x+532,y+140,MUTED,0.7)
    txt(draw,(x+30,y+250),"我的宠物",19,INK,bold=True)
    pets=[("可乐",avatar,True),("豆豆",avatar2,False)]
    for i,(name,img,selected) in enumerate(pets):
        bx=x+30+i*148
        rr(draw,(bx,y+284,bx+126,y+400),18,SURFACE,CORAL if selected else LINE,2 if selected else 1)
        circle_image(canvas,img,(bx+63,y+330),50)
        txt(draw,(bx+63,y+380),name,14,CORAL if selected else INK,bold=selected,anchor="mm")
    bx=x+326
    rr(draw,(bx,y+284,bx+126,y+400),18,SURFACE,LINE,1)
    icon(draw,"plus",bx+63,y+330,CORAL,0.8)
    txt(draw,(bx+63,y+380),"添加宠物",13,MUTED,anchor="mm")
    txt(draw,(x+30,y+455),"设备与联动",19,INK,bold=True)
    settings=[("camera","摄像头管理","2 台设备"),("gear","智能设备","空调 · 净化器"),("person","家庭成员共享","2 位成员"),("bell","通知设置",""),("home","免打扰时段","22:00–07:00"),("heart","帮助与反馈",""),("book","关于 PetLog","")]
    for i,(kind,title,detail) in enumerate(settings):
        yy=y+493+i*72
        if i==3: txt(draw,(x+30,yy-20),"设置",19,INK,bold=True); yy+=22
        icon(draw,kind,x+54,yy+18,CALM if i<3 else MUTED,0.75)
        txt(draw,(x+92,yy+4),title,17,INK,bold=True if i<3 else False)
        if detail: txt(draw,(x+500,yy+11),detail,13,MUTED,anchor="ra")
        icon(draw,"arrow",x+548,yy+18,MUTED,0.6)
        line(draw,[(x+92,yy+50),(x+570,yy+50)],LINE,1)
    txt(draw,(x+30,y+1016),"退出登录",14,BRICK)
    nav(draw,x+30,y+1068,3)

    txt(draw,(90, 1420), "关键状态组件", 24, INK, bold=True)
    txt(draw,(90, 1462), "Bottom sheet / empty state / health insight · 同一套品牌语言", 15, MUTED)
    cards=[(90,1530,660,178,"宠物切换","可乐  · 已选中\n豆豆  · 3.6kg\n＋ 添加宠物",BLUE_PALE),(790,1530,660,178,"异常提醒详情","今天饮水比平时低 18%\n建议今晚继续观察\n查看记录      已处理",ALMOND_PALE),(1490,1530,660,178,"无设备状态","还没有连接摄像头\n连接后，可以远程看看可乐\n添加摄像头",SURFACE),(2190,1530,920,178,"添加健康记录","记录类型  疫苗       日期  2025-09-08\n备注  请输入备注                 取消    保存记录",SURFACE)]
    for cx,cy,cw,ch,title,body,fill in cards:
        rr(draw,(cx,cy,cx+cw,cy+ch),20,fill,LINE,1)
        txt(draw,(cx+24,cy+25),title,18,INK,bold=True)
        txt(draw,(cx+24,cy+64),body,15,MUTED,spacing=12)
        if title=="异常提醒详情":
            draw.ellipse((cx+cw-54,cy+24,cx+cw-30,cy+48),fill=CORAL_PALE)
            icon(draw,"drop",cx+cw-42,cy+36,BRICK,0.55)
        if title=="无设备状态":
            icon(draw,"camera",cx+cw-55,cy+38,CALM,0.8)
    txt(draw,(3110,1825),"warm / quiet / everyday",14,MUTED,anchor="ra")
    canvas.convert("RGB").save(OUT, quality=95)
    print(OUT)


if __name__ == "__main__":
    build()
