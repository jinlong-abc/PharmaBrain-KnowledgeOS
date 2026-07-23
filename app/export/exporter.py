"""
结果导出：将 QueryResult 导出为用户选择的格式。

支持：CSV / Excel / JSON / Word / Markdown
"""
from __future__ import annotations

import io
import json
import tempfile
from datetime import datetime
from pathlib import Path

from app.engine.engine import QueryResult


def _timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def export(result: QueryResult, fmt: str) -> str:
    """
    将查询结果导出为指定格式，返回临时文件路径。
    fmt: "csv" | "excel" | "json" | "word" | "markdown"
    """
    fmt = fmt.lower().strip()
    dispatch = {
        "csv":      _to_csv,
        "excel":    _to_excel,
        "json":     _to_json,
        "word":     _to_word,
        "markdown": _to_markdown,
        "md":       _to_markdown,
    }
    if fmt not in dispatch:
        raise ValueError(f"不支持的格式：{fmt}")
    return dispatch[fmt](result)


# ── CSV ───────────────────────────────────────────────────────────

def _to_csv(result: QueryResult) -> str:
    import csv
    path = _tmp_path("csv")
    rows = result.raw_data
    if not rows:
        rows = [{"answer": result.answer}]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    return path


# ── Excel ─────────────────────────────────────────────────────────

def _to_excel(result: QueryResult) -> str:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment

    wb = openpyxl.Workbook()

    # Sheet1: 查询摘要
    ws_info = wb.active
    ws_info.title = "查询摘要"
    header_font = Font(bold=True)
    header_fill = PatternFill("solid", fgColor="4472C4")
    header_font_white = Font(bold=True, color="FFFFFF")

    info_rows = [
        ("问题", result.question),
        ("策略", result.strategy_used),
        ("LLM", result.llm_provider),
        ("来源", result.source_detail),
        ("Token消耗", f"输入 {result.tokens_in} / 输出 {result.tokens_out}"),
        ("耗时", f"{result.duration_ms} ms"),
        ("", ""),
        ("AI回答", result.answer),
    ]
    for row in info_rows:
        ws_info.append(row)
    ws_info.column_dimensions["A"].width = 14
    ws_info.column_dimensions["B"].width = 80
    ws_info["B8"].alignment = Alignment(wrap_text=True)
    ws_info.row_dimensions[8].height = max(60, len(result.answer) // 3)

    # Sheet2: 原始数据
    if result.raw_data:
        ws_data = wb.create_sheet("原始数据")
        headers = list(result.raw_data[0].keys())
        ws_data.append(headers)
        for cell in ws_data[1]:
            cell.font = header_font_white
            cell.fill = header_fill
        for row in result.raw_data:
            ws_data.append([str(row.get(h, "")) for h in headers])
        for col in ws_data.columns:
            ws_data.column_dimensions[col[0].column_letter].width = 20

    path = _tmp_path("xlsx")
    wb.save(path)
    return path


# ── JSON ──────────────────────────────────────────────────────────

def _to_json(result: QueryResult) -> str:
    data = {
        "question":      result.question,
        "answer":        result.answer,
        "strategy_used": result.strategy_used,
        "source_detail": result.source_detail,
        "llm_provider":  result.llm_provider,
        "tokens_in":     result.tokens_in,
        "tokens_out":    result.tokens_out,
        "duration_ms":   result.duration_ms,
        "result_count":  len(result.raw_data),
        "raw_data":      result.raw_data,
        "exported_at":   datetime.now().isoformat(),
    }
    path = _tmp_path("json")
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


# ── Word ──────────────────────────────────────────────────────────

def _to_word(result: QueryResult) -> str:
    from docx import Document
    from docx.shared import Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    doc = Document()

    # 标题
    title = doc.add_heading("PharmaBrain 查询报告", level=1)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # 查询信息表
    doc.add_heading("查询信息", level=2)
    table = doc.add_table(rows=6, cols=2)
    table.style = "Light Shading Accent 1"
    info = [
        ("问题", result.question),
        ("策略", result.strategy_used),
        ("LLM", result.llm_provider),
        ("来源", result.source_detail),
        ("Token消耗", f"输入 {result.tokens_in} / 输出 {result.tokens_out}"),
        ("耗时", f"{result.duration_ms} ms"),
    ]
    for i, (k, v) in enumerate(info):
        table.cell(i, 0).text = k
        table.cell(i, 1).text = str(v)
        table.cell(i, 0).paragraphs[0].runs[0].font.bold = True

    # AI 回答
    doc.add_heading("AI 回答", level=2)
    doc.add_paragraph(result.answer)

    # 原始数据
    if result.raw_data:
        doc.add_heading("原始数据", level=2)
        headers = list(result.raw_data[0].keys())
        t = doc.add_table(rows=1 + len(result.raw_data), cols=len(headers))
        t.style = "Light List Accent 1"
        for j, h in enumerate(headers):
            cell = t.cell(0, j)
            cell.text = h
            cell.paragraphs[0].runs[0].font.bold = True
        for i, row in enumerate(result.raw_data, 1):
            for j, h in enumerate(headers):
                t.cell(i, j).text = str(row.get(h, ""))

    doc.add_paragraph(f"\n导出时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    path = _tmp_path("docx")
    doc.save(path)
    return path


# ── Markdown ──────────────────────────────────────────────────────

def _to_markdown(result: QueryResult) -> str:
    lines = [
        f"# PharmaBrain 查询报告",
        f"",
        f"**问题**：{result.question}  ",
        f"**策略**：{result.strategy_used} | **LLM**：{result.llm_provider}  ",
        f"**来源**：{result.source_detail}  ",
        f"**Token**：输入 {result.tokens_in} / 输出 {result.tokens_out} | **耗时**：{result.duration_ms} ms",
        f"",
        f"## AI 回答",
        f"",
        result.answer,
        f"",
    ]

    if result.raw_data:
        lines.append("## 原始数据")
        lines.append("")
        headers = list(result.raw_data[0].keys())
        lines.append("| " + " | ".join(headers) + " |")
        lines.append("| " + " | ".join(["---"] * len(headers)) + " |")
        for row in result.raw_data[:50]:
            vals = [str(row.get(h, "")).replace("|", "\\|") for h in headers]
            lines.append("| " + " | ".join(vals) + " |")
        if len(result.raw_data) > 50:
            lines.append(f"\n*（共 {len(result.raw_data)} 条，仅显示前 50 条）*")
        lines.append("")

    lines.append(f"---\n*导出时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*")

    path = _tmp_path("md")
    Path(path).write_text("\n".join(lines), encoding="utf-8")
    return path


# ── 实体档案报告（Word）─────────────────────────────────────────

def export_report(report_result) -> str:
    """
    将 ReportResult 导出为结构化 Word 文档，返回文件路径。

    Word 结构：
      封面（查询信息 + 实体概览）
      [每个实体独立一页]
        H1  实体名（类型）
        H2  知识图谱关联信息
          H3  关系名称（如 ADC→靶点+适应症）
              数据表格
        H2  银层详细数据
          H3  GROUP 名称（如 适应症列表）
              数据表格
    """
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    doc = Document()
    doc.core_properties.author = "PharmaBrain KnowledgeOS"

    # ── 封面 ────────────────────────────────────────────────────────
    h = doc.add_heading("PharmaBrain 实体档案报告", level=0)
    h.alignment = WD_ALIGN_PARAGRAPH.CENTER

    meta = doc.add_paragraph()
    meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = meta.add_run(f"查询：{report_result.question}\n")
    run.bold = True
    meta.add_run(
        f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        f"  |  耗时：{report_result.duration_ms} ms"
        f"  |  识别实体数：{len(report_result.entities)}"
    )

    if not report_result.entities:
        doc.add_paragraph(report_result.error or "未找到相关实体")
        path = _tmp_path("docx")
        doc.save(path)
        return path

    # ── 实体概览 ─────────────────────────────────────────────────────
    doc.add_heading("实体概览", level=2)
    for er in report_result.entities:
        p = doc.add_paragraph(style="List Bullet")
        p.add_run(er.name).bold = True
        p.add_run(
            f"  [{er.entity_type}]  ID: {er.entity_id}"
            f"  相似度: {er.score:.3f}"
        )

    # ── 每个实体详情页 ───────────────────────────────────────────────
    for er in report_result.entities:
        doc.add_page_break()
        doc.add_heading(f"{er.name}（{er.entity_type}）", level=1)

        p = doc.add_paragraph()
        p.add_run("KG ID：").bold = True
        p.add_run(er.entity_id + "    ")
        p.add_run("向量相似度：").bold = True
        p.add_run(f"{er.score:.3f}")

        # KG 邻居（按关系名称分节）
        doc.add_heading("知识图谱关联信息", level=2)
        if er.kg_neighbors:
            for path_name, rows in er.kg_neighbors.items():
                doc.add_heading(path_name, level=3)
                _add_table(doc, rows)
        else:
            doc.add_paragraph("（暂无关联数据）")

        # 银层数据（按 GROUP 名称分节）
        if er.silver_data:
            doc.add_heading("银层详细数据", level=2)
            for group_name, rows in er.silver_data.items():
                doc.add_heading(group_name, level=3)
                _add_table(doc, rows)

    doc.add_paragraph(
        "\n本报告由 PharmaBrain KnowledgeOS 自动生成，"
        "数据来源于知识图谱（Neo4j）及银层数据库（SQLite）。"
    )

    path = _downloads_path("docx")
    doc.save(path)
    return path


def _add_table(doc, rows: list[dict], max_rows: int = 500) -> None:
    """在文档中插入数据表格，自动过滤内部字段（以 _ 开头）。"""
    if not rows:
        doc.add_paragraph("（无数据）")
        return
    rows = rows[:max_rows]
    headers = [k for k in rows[0].keys() if not k.startswith("_")]
    if not headers:
        doc.add_paragraph("（无有效字段）")
        return

    t = doc.add_table(rows=1 + len(rows), cols=len(headers))
    t.style = "Light List Accent 1"

    for j, h in enumerate(headers):
        cell = t.cell(0, j)
        cell.text = h
        cell.paragraphs[0].runs[0].bold = True

    for i, row in enumerate(rows, 1):
        for j, h in enumerate(headers):
            val = row.get(h, "")
            t.cell(i, j).text = "" if val is None else str(val)

    doc.add_paragraph("")  # 表后空行


# ── 工具 ──────────────────────────────────────────────────────────

def _tmp_path(ext: str) -> str:
    ts = _timestamp()
    tmp = tempfile.mktemp(prefix=f"pharma_{ts}_", suffix=f".{ext}")
    return tmp


def _downloads_path(ext: str) -> str:
    """保存到项目 downloads 目录（Gradio 可访问），并清理 24 小时前的旧文件。"""
    from datetime import timedelta
    downloads_dir = (Path(__file__).parent.parent.parent / "data" / "downloads").resolve()
    downloads_dir.mkdir(parents=True, exist_ok=True)
    cutoff = datetime.now() - timedelta(hours=24)
    for old in downloads_dir.glob(f"*.{ext}"):
        try:
            if datetime.fromtimestamp(old.stat().st_mtime) < cutoff:
                old.unlink()
        except Exception:
            pass
    ts = _timestamp()
    return str(downloads_dir / f"pharma_report_{ts}.{ext}")
