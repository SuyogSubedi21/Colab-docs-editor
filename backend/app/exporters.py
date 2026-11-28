import base64
import html
import io
from typing import Any, Dict, List, Set, Tuple

from docx import Document as DocxDocument
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches
from PIL import Image as PILImage
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Image as RLImage
from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer


def _extract_plain_text(node: Dict[str, Any]) -> str:
    node_type = node.get("type")
    if node_type == "text":
        return node.get("text", "")
    if node_type == "hardBreak":
        return "\n"
    if node_type == "image":
        return ""
    parts = [_extract_plain_text(child) for child in node.get("content", [])]
    return "".join(parts)


def _iter_inline_runs(nodes: List[Dict[str, Any]]) -> List[Tuple[str, Set[str], str | None]]:
    runs: List[Tuple[str, Set[str], str | None]] = []
    for node in nodes:
        node_type = node.get("type")
        if node_type == "text":
            marks: Set[str] = set()
            font_family: str | None = None
            for m in node.get("marks", []):
                m_type = m.get("type")
                if m_type == "textStyle":
                    font_family = m.get("attrs", {}).get("fontFamily")
                elif m_type:
                    marks.add(m_type)
            runs.append((node.get("text", ""), marks, font_family))
        elif node_type == "hardBreak":
            runs.append(("\n", set(), None))
        elif "content" in node:
            runs.extend(_iter_inline_runs(node.get("content", [])))
    return runs


def _decode_data_url_image(src: str) -> bytes | None:
    if not src or not src.startswith("data:image/") or ";base64," not in src:
        return None
    try:
        _, b64_data = src.split(";base64,", 1)
        return base64.b64decode(b64_data)
    except Exception:
        return None


def _map_docx_font(font_family: str | None) -> str | None:
    if not font_family:
        return None
    lower = font_family.lower()
    if "arial" in lower or "sans" in lower:
        return "Arial"
    if "georgia" in lower or "serif" in lower:
        return "Georgia"
    if "courier" in lower or "mono" in lower:
        return "Courier New"
    return None


def _map_pdf_font(font_family: str | None, bold: bool, italic: bool) -> str | None:
    if not font_family:
        return None
    lower = font_family.lower()
    if "arial" in lower or "sans" in lower:
        if bold and italic:
            return "Helvetica-BoldOblique"
        if bold:
            return "Helvetica-Bold"
        if italic:
            return "Helvetica-Oblique"
        return "Helvetica"
    if "georgia" in lower or "serif" in lower:
        if bold and italic:
            return "Times-BoldItalic"
        if bold:
            return "Times-Bold"
        if italic:
            return "Times-Italic"
        return "Times-Roman"
    if "courier" in lower or "mono" in lower:
        if bold and italic:
            return "Courier-BoldOblique"
        if bold:
            return "Courier-Bold"
        if italic:
            return "Courier-Oblique"
        return "Courier"
    return None


def export_txt(content: Dict[str, Any]) -> bytes:
    lines: List[str] = []

    for node in content.get("content", []):
        node_type = node.get("type")
        if node_type == "image":
            continue
        if node_type in ("heading", "paragraph"):
            text = _extract_plain_text(node).strip()
            if text:
                lines.append(text)
                lines.append("")
        elif node_type == "bulletList":
            for item in node.get("content", []):
                item_text = _extract_plain_text(item).strip()
                if item_text:
                    lines.append(f"- {item_text}")
            lines.append("")
        elif node_type == "orderedList":
            idx = 1
            for item in node.get("content", []):
                item_text = _extract_plain_text(item).strip()
                if item_text:
                    lines.append(f"{idx}. {item_text}")
                    idx += 1
            lines.append("")
        else:
            fallback = _extract_plain_text(node).strip()
            if fallback:
                lines.append(fallback)
                lines.append("")

    output = "\n".join(lines).strip()
    return (output + "\n" if output else "").encode("utf-8")


def _add_docx_runs(paragraph: Any, content_nodes: List[Dict[str, Any]]) -> None:
    for text, marks, font_family in _iter_inline_runs(content_nodes):
        run = paragraph.add_run(text)
        if "bold" in marks:
            run.bold = True
        if "italic" in marks:
            run.italic = True
        if "underline" in marks:
            run.underline = True
        docx_font = _map_docx_font(font_family)
        if docx_font:
            run.font.name = docx_font


def _apply_docx_paragraph_attrs(paragraph: Any, attrs: Dict[str, Any]) -> None:
    align_map = {
        "left": WD_ALIGN_PARAGRAPH.LEFT,
        "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right": WD_ALIGN_PARAGRAPH.RIGHT,
        "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
    }
    text_align = attrs.get("textAlign")
    if text_align in align_map:
        paragraph.alignment = align_map[text_align]

    line_height = attrs.get("lineHeight")
    if line_height:
        try:
            paragraph.paragraph_format.line_spacing = float(line_height)
        except (TypeError, ValueError):
            pass


def export_docx(content: Dict[str, Any]) -> bytes:
    doc = DocxDocument()

    for node in content.get("content", []):
        node_type = node.get("type")
        attrs = node.get("attrs", {})
        children = node.get("content", [])

        if node_type == "image":
            img_bytes = _decode_data_url_image(attrs.get("src", ""))
            if img_bytes:
                try:
                    with PILImage.open(io.BytesIO(img_bytes)) as pil_img:
                        px_w, _ = pil_img.size
                    width_in = min(6.0, px_w / 96.0) if px_w > 0 else 6.0
                    doc.add_picture(io.BytesIO(img_bytes), width=Inches(width_in))
                except Exception:
                    pass
        elif node_type == "heading":
            level = attrs.get("level", 1)
            level = max(1, min(3, int(level)))
            p = doc.add_heading(level=level)
            _apply_docx_paragraph_attrs(p, attrs)
            _add_docx_runs(p, children)
        elif node_type == "paragraph":
            p = doc.add_paragraph()
            _apply_docx_paragraph_attrs(p, attrs)
            _add_docx_runs(p, children)
        elif node_type in ("bulletList", "orderedList"):
            style = "List Bullet" if node_type == "bulletList" else "List Number"
            for item in children:
                item_blocks = item.get("content", [])
                if not item_blocks:
                    continue
                first_block = item_blocks[0]
                p = doc.add_paragraph(style=style)
                _apply_docx_paragraph_attrs(p, first_block.get("attrs", {}))
                _add_docx_runs(p, first_block.get("content", []))
                for extra_block in item_blocks[1:]:
                    extra_text = _extract_plain_text(extra_block).strip()
                    if extra_text:
                        doc.add_paragraph(extra_text)
        else:
            fallback = _extract_plain_text(node).strip()
            if fallback:
                doc.add_paragraph(fallback)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _to_reportlab_markup(content_nodes: List[Dict[str, Any]]) -> str:
    parts: List[str] = []
    for text, marks, font_family in _iter_inline_runs(content_nodes):
        if text == "\n":
            parts.append("<br/>")
            continue
        escaped = html.escape(text)
        is_bold = "bold" in marks
        is_italic = "italic" in marks
        pdf_font = _map_pdf_font(font_family, is_bold, is_italic)

        if "underline" in marks:
            escaped = f"<u>{escaped}</u>"

        if pdf_font:
            escaped = f'<font name="{pdf_font}">{escaped}</font>'
        else:
            if is_italic:
                escaped = f"<i>{escaped}</i>"
            if is_bold:
                escaped = f"<b>{escaped}</b>"

        parts.append(escaped)
    return "".join(parts)


def _get_pdf_style(base_style: ParagraphStyle, attrs: Dict[str, Any], idx: int) -> ParagraphStyle:
    align_map = {
        "left": TA_LEFT,
        "center": TA_CENTER,
        "right": TA_RIGHT,
        "justify": TA_JUSTIFY,
    }
    text_align = attrs.get("textAlign")
    line_height = attrs.get("lineHeight")

    if not text_align and not line_height:
        return base_style

    kwargs: Dict[str, Any] = {}
    if text_align in align_map:
        kwargs["alignment"] = align_map[text_align]
    if line_height:
        try:
            kwargs["leading"] = base_style.fontSize * float(line_height)
        except (TypeError, ValueError):
            pass

    if not kwargs:
        return base_style

    return ParagraphStyle(name=f"{base_style.name}_{idx}", parent=base_style, **kwargs)


def export_pdf(content: Dict[str, Any]) -> bytes:
    styles = getSampleStyleSheet()
    heading_styles = {
        1: styles["Heading1"],
        2: styles["Heading2"],
        3: styles["Heading3"],
    }
    normal_style = styles["Normal"]
    story: List[Any] = []
    max_pdf_width = 450.0  # ~6.25 inches on US Letter

    for idx, node in enumerate(content.get("content", [])):
        node_type = node.get("type")
        attrs = node.get("attrs", {})
        children = node.get("content", [])

        if node_type == "image":
            img_bytes = _decode_data_url_image(attrs.get("src", ""))
            if img_bytes:
                try:
                    with PILImage.open(io.BytesIO(img_bytes)) as pil_img:
                        px_w, px_h = pil_img.size
                    if px_w > 0 and px_h > 0:
                        draw_w = min(max_pdf_width, float(px_w) * 0.75)
                        draw_h = draw_w * (float(px_h) / float(px_w))
                        story.append(RLImage(io.BytesIO(img_bytes), width=draw_w, height=draw_h))
                        story.append(Spacer(1, 8))
                except Exception:
                    pass
        elif node_type == "heading":
            level = attrs.get("level", 1)
            level = max(1, min(3, int(level)))
            markup = _to_reportlab_markup(children)
            if markup.strip():
                style = _get_pdf_style(heading_styles[level], attrs, idx)
                story.append(Paragraph(markup, style))
                story.append(Spacer(1, 6))
        elif node_type == "paragraph":
            markup = _to_reportlab_markup(children)
            if markup.strip():
                style = _get_pdf_style(normal_style, attrs, idx)
                story.append(Paragraph(markup, style))
                story.append(Spacer(1, 6))
        elif node_type in ("bulletList", "orderedList"):
            if node_type == "bulletList":
                bullet_type = "bullet"
                start_val = None
            else:
                list_style = attrs.get("listStyle", "decimal")
                bullet_type = {
                    "decimal": "1",
                    "lowerRoman": "i",
                    "upperRoman": "I",
                    "lowerLetter": "a",
                    "upperLetter": "A",
                }.get(list_style, "1")
                start_val = attrs.get("start")

            items: List[ListItem] = []
            for item_idx, item in enumerate(children):
                item_blocks = item.get("content", [])
                if not item_blocks:
                    continue
                first_block = item_blocks[0]
                markup = _to_reportlab_markup(first_block.get("content", []))
                if markup.strip():
                    style = _get_pdf_style(normal_style, first_block.get("attrs", {}), idx * 100 + item_idx)
                    items.append(ListItem(Paragraph(markup, style)))
            if items:
                list_kwargs: Dict[str, Any] = {"bulletType": bullet_type, "leftIndent": 18}
                if start_val and isinstance(start_val, int) and start_val > 1:
                    list_kwargs["start"] = start_val
                story.append(ListFlowable(items, **list_kwargs))
                story.append(Spacer(1, 6))
        else:
            fallback = _extract_plain_text(node).strip()
            if fallback:
                story.append(Paragraph(html.escape(fallback), normal_style))
                story.append(Spacer(1, 6))

    if not story:
        story.append(Spacer(1, 1))

    buf = io.BytesIO()
    pdf = SimpleDocTemplate(buf, pagesize=letter)
    pdf.build(story)
    return buf.getvalue()
