"""
健康档案 PDF 导出（reportlab + 内置中文字体 STSong-Light，无需字体文件）。
输出：宠物基本信息 + AI 分析摘要 + 体重记录表 + 各模块记录分组表。
"""
from datetime import date as date_cls
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..models import HealthProfile, HealthRecord, Pet, WeightEntry

_FONT = "STSong-Light"

BRAND = colors.HexColor("#E8622A")
INK = colors.HexColor("#1F2430")
INK2 = colors.HexColor("#5A6172")
LINE = colors.HexColor("#ECEEF3")

KIND_LABEL = {
    "vaccine": "疫苗", "deworm": "驱虫", "diet": "饮食", "exam": "体检",
    "medical": "就医", "temp": "体温", "poop": "排便", "note": "记录",
}


def _styles() -> dict:
    return {
        "h1": ParagraphStyle("h1", fontName=_FONT, fontSize=18, textColor=BRAND, leading=24),
        "h2": ParagraphStyle("h2", fontName=_FONT, fontSize=12, textColor=INK, leading=18, spaceBefore=8, spaceAfter=4),
        "body": ParagraphStyle("body", fontName=_FONT, fontSize=9, textColor=INK2, leading=14),
        "cell": ParagraphStyle("cell", fontName=_FONT, fontSize=8, textColor=INK, leading=11),
    }


def _meta_text(r: HealthRecord) -> str:
    parts = []
    if r.kind == "temp" and r.temp_c is not None:
        parts.append(f"{r.temp_c}℃")
    if r.kind == "poop" and r.stool_score is not None:
        parts.append(f"评分 {r.stool_score}/5")
    if r.kind == "deworm" and r.deworm_scope:
        parts.append({"internal": "体内", "external": "体外", "both": "内外"}.get(r.deworm_scope, ""))
    if r.food_status:
        parts.append("正在吃" if r.food_status == "current" else "吃过")
    if r.next_due_date:
        parts.append(f"下次 {r.next_due_date}")
    return " · ".join(x for x in parts if x)


def build_health_pdf(
    pet: Pet,
    profile: HealthProfile,
    weights: list[WeightEntry],
    records: list[HealthRecord],
) -> bytes:
    """组装健康档案 PDF，返回文件字节。"""
    pdfmetrics.registerFont(UnicodeCIDFont(_FONT))
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
        title=f"PetLog 健康档案 - {pet.name}",
    )
    st = _styles()
    story = []

    # 标题
    story.append(Paragraph("PetLog 健康档案", st["h1"]))
    story.append(Paragraph(f"导出日期 {date_cls.today().isoformat()} · {pet.name} 的一生数据资产", st["body"]))
    story.append(Spacer(1, 6))

    # 基本信息
    sex = "公" if pet.sex == "male" else "母"
    neuter = "已绝育" if pet.neutered is True else "未绝育" if pet.neutered is False else "未知"
    species = "猫" if pet.species == "cat" else "狗"
    info = [
        ["宠物", f"{pet.name}（{pet.breed} · {species}）"],
        ["性别 / 绝育", f"{sex} · {neuter}"],
        ["年龄 / 体重", f"{pet.age_years} 岁 · {pet.weight_kg}kg"],
    ]
    t = Table(info, colWidths=[70, 380])
    t.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), _FONT, 9),
        ("TEXTCOLOR", (0, 0), (0, -1), INK2),
        ("TEXTCOLOR", (1, 0), (1, -1), INK),
        ("LINEBELOW", (0, 0), (-1, -1), 0.5, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(t)

    # AI 分析
    if profile.insight:
        ins = profile.insight
        story.append(Paragraph("AI 健康分析", st["h2"]))
        story.append(Paragraph(
            f"{ins.get('summary', '')}（健康分 {ins.get('score', '-')} · {ins.get('priority', '')}）",
            st["body"],
        ))
        for s in ins.get("signals", []):
            story.append(Paragraph(f"· [{s.get('level', '')}] {s.get('text', '')}", st["body"]))

    # 体重记录
    story.append(Paragraph(f"体重记录（{len(weights)} 条）", st["h2"]))
    if weights:
        rows = [["日期", "体重 (kg)"]] + [[w.date, f"{w.kg}"] for w in weights]
        t = Table(rows, colWidths=[225, 225], repeatRows=1)
        t.setStyle(TableStyle([
            ("FONT", (0, 0), (-1, -1), _FONT, 8),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#FFF1EA")),
            ("TEXTCOLOR", (0, 0), (-1, 0), BRAND),
            ("GRID", (0, 0), (-1, -1), 0.5, LINE),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        story.append(t)
    else:
        story.append(Paragraph("暂无体重记录", st["body"]))

    # 各模块记录
    story.append(Paragraph(f"健康记录（{len(records)} 条）", st["h2"]))
    if records:
        rows = [["类型", "日期", "标题", "详情"]]
        for r in sorted(records, key=lambda x: x.date, reverse=True):
            detail = " · ".join(x for x in [_meta_text(r), r.note] if x)
            rows.append([
                KIND_LABEL.get(r.kind, "记录"), r.date,
                Paragraph(r.title, st["cell"]), Paragraph(detail or "-", st["cell"]),
            ])
        t = Table(rows, colWidths=[40, 70, 165, 175], repeatRows=1)
        t.setStyle(TableStyle([
            ("FONT", (0, 0), (-1, -1), _FONT, 8),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#FFF1EA")),
            ("TEXTCOLOR", (0, 0), (-1, 0), BRAND),
            ("GRID", (0, 0), (-1, -1), 0.5, LINE),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        story.append(t)
    else:
        story.append(Paragraph("暂无健康记录", st["body"]))

    story.append(Spacer(1, 10))
    story.append(Paragraph("本报告由 PetLog 生成 · AI 分析仅供参考，不能替代执业兽医诊断", st["body"]))

    doc.build(story)
    return buf.getvalue()
