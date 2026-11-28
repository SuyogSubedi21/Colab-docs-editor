import io
import json
import os
import re
import xml.etree.ElementTree as ET
import zipfile
from html.parser import HTMLParser
from typing import Any, Dict, List
from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
import mammoth
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.exporters import export_docx, export_pdf, export_txt
from app.models import Document, DocumentShare, User
from app.schemas import (
    DocumentCreate,
    DocumentListItem,
    DocumentListResponse,
    DocumentRead,
    DocumentUpdate,
)

MAX_IMPORT_BYTES = 1024 * 1024  # 1 MB
MAX_SAVE_BYTES = 15 * 1024 * 1024  # 15 MB
ALLOWED_EXTENSIONS = {".txt", ".md", ".docx"}

router = APIRouter(prefix="/api/documents", tags=["documents"])


def _get_document_and_role(doc_id: int, user: User, db: Session) -> tuple[Document, str]:
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    if doc.owner_id == user.id:
        return doc, "owner"

    share = (
        db.query(DocumentShare)
        .filter(DocumentShare.document_id == doc_id, DocumentShare.user_id == user.id)
        .first()
    )
    if share:
        return doc, share.role

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have permission to access this document.",
    )


def _to_document_read(doc: Document, role: str) -> DocumentRead:
    return DocumentRead(
        id=doc.id,
        title=doc.title,
        content=doc.content,
        owner_id=doc.owner_id,
        owner_email=doc.owner.email if doc.owner else None,
        role=role,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


def _text_to_tiptap(text: str, ext: str) -> Dict[str, Any]:
    lines = text.splitlines()
    nodes: List[Dict[str, Any]] = []

    if ext == ".txt":
        for line in lines:
            stripped = line.strip()
            if stripped:
                nodes.append(
                    {
                        "type": "paragraph",
                        "content": [{"type": "text", "text": line}],
                    }
                )
        return {"type": "doc", "content": nodes or [{"type": "paragraph"}]}

    # Simple .md conversion: headings (#, ##, ###), bullet lists (- / *), ordered lists (1. ), paragraphs
    current_list_type: str | None = None
    current_list_items: List[Dict[str, Any]] = []

    def flush_list() -> None:
        nonlocal current_list_type, current_list_items
        if current_list_type and current_list_items:
            nodes.append({"type": current_list_type, "content": current_list_items})
        current_list_type = None
        current_list_items = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            flush_list()
            continue

        heading_match = re.match(r"^(#{1,3})\s+(.*)$", stripped)
        if heading_match:
            flush_list()
            level = len(heading_match.group(1))
            heading_text = heading_match.group(2)
            nodes.append(
                {
                    "type": "heading",
                    "attrs": {"level": level},
                    "content": [{"type": "text", "text": heading_text}] if heading_text else [],
                }
            )
            continue

        bullet_match = re.match(r"^[-*]\s+(.*)$", stripped)
        if bullet_match:
            if current_list_type != "bulletList":
                flush_list()
                current_list_type = "bulletList"
            item_text = bullet_match.group(1)
            current_list_items.append(
                {
                    "type": "listItem",
                    "content": [
                        {
                            "type": "paragraph",
                            "content": [{"type": "text", "text": item_text}] if item_text else [],
                        }
                    ],
                }
            )
            continue

        ordered_match = re.match(r"^\d+\.\s+(.*)$", stripped)
        if ordered_match:
            if current_list_type != "orderedList":
                flush_list()
                current_list_type = "orderedList"
            item_text = ordered_match.group(1)
            current_list_items.append(
                {
                    "type": "listItem",
                    "content": [
                        {
                            "type": "paragraph",
                            "content": [{"type": "text", "text": item_text}] if item_text else [],
                        }
                    ],
                }
            )
            continue

        flush_list()
        nodes.append(
            {
                "type": "paragraph",
                "content": [{"type": "text", "text": line}],
            }
        )

    flush_list()
    return {"type": "doc", "content": nodes or [{"type": "paragraph"}]}


ORDERED_FORMATS = {
    "decimal": "decimal",
    "lowerRoman": "lowerRoman",
    "upperRoman": "upperRoman",
    "lowerLetter": "lowerLetter",
    "upperLetter": "upperLetter",
}


class _TipTapHTMLParser(HTMLParser):
    MARK_TAGS = {
        "strong": "bold",
        "b": "bold",
        "em": "italic",
        "i": "italic",
        "u": "underline",
    }
    HEADING_TAGS = {"h1": 1, "h2": 2, "h3": 3}

    def __init__(
        self,
        ordered_meta: List[Dict[str, Any]] | None = None,
        bullet_meta: List[Dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(convert_charrefs=True)
        self.nodes: List[Dict[str, Any]] = []
        self.mark_stack: List[str] = []
        self.list_stack: List[Dict[str, Any]] = []
        self.list_item_stack: List[Dict[str, Any]] = []
        self.current_block: Dict[str, Any] | None = None
        self.ordered_meta = list(ordered_meta or [])
        self.bullet_meta = list(bullet_meta or [])

    def _start_block(self, block_type: str, attrs: Dict[str, Any] | None = None) -> None:
        self._flush_block()
        block: Dict[str, Any] = {"type": block_type, "content": []}
        if attrs:
            block["attrs"] = attrs
        self.current_block = block

    def _flush_block(self) -> None:
        if self.current_block is None:
            return
        block = self.current_block
        self.current_block = None

        if not block["content"]:
            return

        if self.list_item_stack:
            self.list_item_stack[-1]["content"].append(block)
        else:
            self.nodes.append(block)

    def _append_list_to_nodes(self, finished_list: Dict[str, Any]) -> None:
        if not finished_list["content"]:
            return
        if self.list_item_stack:
            self.list_item_stack[-1]["content"].append(finished_list)
            return

        # Merge consecutive top-level lists of the same type when no new start/style is set
        if (
            self.nodes
            and self.nodes[-1].get("type") == finished_list["type"]
            and "attrs" not in finished_list
        ):
            self.nodes[-1]["content"].extend(finished_list["content"])
        else:
            self.nodes.append(finished_list)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        attr_dict = dict(attrs)
        if tag in self.MARK_TAGS:
            self.mark_stack.append(self.MARK_TAGS[tag])
        elif tag in self.HEADING_TAGS:
            self._start_block("heading", {"level": self.HEADING_TAGS[tag]})
        elif tag == "p":
            self._start_block("paragraph")
        elif tag == "img":
            src = attr_dict.get("src") or ""
            if src:
                self._flush_block()
                target = self.list_item_stack[-1]["content"] if self.list_item_stack else self.nodes
                target.append({"type": "image", "attrs": {"src": src}})
        elif tag in ("ul", "ol"):
            self._flush_block()
            list_type = "bulletList" if tag == "ul" else "orderedList"
            node: Dict[str, Any] = {"type": list_type, "content": []}
            if tag == "ol":
                list_attrs: Dict[str, Any] = {}
                if attr_dict.get("start"):
                    try:
                        start_num = int(attr_dict["start"])
                        if start_num > 1:
                            list_attrs["start"] = start_num
                    except ValueError:
                        pass
                if self.ordered_meta:
                    meta = self.ordered_meta.pop(0)
                    if meta.get("start", 1) > 1 and "start" not in list_attrs:
                        list_attrs["start"] = meta["start"]
                    list_attrs["listStyle"] = meta.get("listStyle", "decimal")
                else:
                    list_attrs["listStyle"] = "decimal"
                if list_attrs:
                    node["attrs"] = list_attrs
            else:
                depth = sum(1 for item in self.list_stack if item["type"] == "bulletList")
                default_bullet = ("disc", "circle", "square")[depth % 3]
                if self.bullet_meta:
                    meta = self.bullet_meta.pop(0)
                    bullet_style = meta.get("bulletStyle") or default_bullet
                else:
                    bullet_style = default_bullet
                node["attrs"] = {"bulletStyle": bullet_style}
            self.list_stack.append(node)
        elif tag == "li":
            self._flush_block()
            self.list_item_stack.append({"type": "listItem", "content": []})
            self._start_block("paragraph")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in self.MARK_TAGS:
            mark = self.MARK_TAGS[tag]
            if mark in self.mark_stack:
                idx = len(self.mark_stack) - 1 - self.mark_stack[::-1].index(mark)
                self.mark_stack.pop(idx)
        elif tag in self.HEADING_TAGS or tag == "p":
            self._flush_block()
        elif tag == "li":
            self._flush_block()
            if self.list_item_stack:
                finished_item = self.list_item_stack.pop()
                if finished_item["content"] and self.list_stack:
                    self.list_stack[-1]["content"].append(finished_item)
        elif tag in ("ul", "ol"):
            self._flush_block()
            if self.list_stack:
                finished_list = self.list_stack.pop()
                self._append_list_to_nodes(finished_list)

    def handle_data(self, data: str) -> None:
        if not data:
            return
        if self.current_block is None:
            if not data.strip():
                return
            self._start_block("paragraph")

        text_node: Dict[str, Any] = {"type": "text", "text": data}
        if self.mark_stack:
            unique_marks = list(dict.fromkeys(self.mark_stack))
            text_node["marks"] = [{"type": m} for m in unique_marks]
        self.current_block["content"].append(text_node)


def _map_bullet_style(lvl_text: str, ilvl: str) -> str:
    if lvl_text in ("o", "○", "◦"):
        return "circle"
    if lvl_text in ("▪", "■", "□"):
        return "square"
    try:
        return ("disc", "circle", "square")[int(ilvl) % 3]
    except ValueError:
        return "disc"


def _extract_docx_list_meta(raw_bytes: bytes) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Read word/numbering.xml and word/document.xml for ordered start/style and bullet style."""
    W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            if "word/document.xml" not in zf.namelist() or "word/numbering.xml" not in zf.namelist():
                return [], []
            numbering_root = ET.fromstring(zf.read("word/numbering.xml"))
            doc_root = ET.fromstring(zf.read("word/document.xml"))
    except Exception:
        return [], []

    abstract_levels: Dict[tuple[str, str], tuple[str, int, str]] = {}
    for abs_el in numbering_root.findall(f"{W}abstractNum"):
        abs_id = abs_el.get(f"{W}abstractNumId")
        if abs_id is None:
            continue
        for lvl_el in abs_el.findall(f"{W}lvl"):
            ilvl = lvl_el.get(f"{W}ilvl", "0")
            fmt_el = lvl_el.find(f"{W}numFmt")
            start_el = lvl_el.find(f"{W}start")
            lvl_text_el = lvl_el.find(f"{W}lvlText")
            num_fmt = fmt_el.get(f"{W}val", "decimal") if fmt_el is not None else "decimal"
            lvl_text = lvl_text_el.get(f"{W}val", "") if lvl_text_el is not None else ""
            try:
                start_val = int(start_el.get(f"{W}val", "1")) if start_el is not None else 1
            except ValueError:
                start_val = 1
            abstract_levels[(abs_id, ilvl)] = (num_fmt, start_val, lvl_text)

    num_to_abstract: Dict[str, str] = {}
    start_overrides: Dict[tuple[str, str], int] = {}
    for num_el in numbering_root.findall(f"{W}num"):
        num_id = num_el.get(f"{W}numId")
        abs_ref = num_el.find(f"{W}abstractNumId")
        if num_id is None or abs_ref is None:
            continue
        abs_id = abs_ref.get(f"{W}val")
        if abs_id is not None:
            num_to_abstract[num_id] = abs_id
        for ov_el in num_el.findall(f"{W}lvlOverride"):
            ilvl = ov_el.get(f"{W}ilvl", "0")
            start_ov = ov_el.find(f"{W}startOverride")
            if start_ov is not None:
                try:
                    start_overrides[(num_id, ilvl)] = int(start_ov.get(f"{W}val", "1"))
                except ValueError:
                    pass

    counters: Dict[tuple[str, str], int] = {}
    ordered_meta: List[Dict[str, Any]] = []
    bullet_meta: List[Dict[str, Any]] = []
    active_run: tuple[str, str, str] | None = None  # (kind, num_id, ilvl)

    body = doc_root.find(f"{W}body")
    if body is None:
        return [], []

    for p_el in body.findall(f"{W}p"):
        has_content = any((t.text or "").strip() for t in p_el.findall(f".//{W}t"))
        if not has_content:
            continue

        num_pr = p_el.find(f"{W}pPr/{W}numPr")
        if num_pr is None:
            active_run = None
            continue

        num_id_el = num_pr.find(f"{W}numId")
        ilvl_el = num_pr.find(f"{W}ilvl")
        num_id = num_id_el.get(f"{W}val") if num_id_el is not None else None
        ilvl = ilvl_el.get(f"{W}val", "0") if ilvl_el is not None else "0"

        if not num_id or num_id == "0":
            active_run = None
            continue

        abs_id = num_to_abstract.get(num_id)
        num_fmt, base_start, lvl_text = abstract_levels.get((abs_id or "", ilvl), ("decimal", 1, ""))
        start_val = start_overrides.get((num_id, ilvl), base_start)

        if num_fmt == "bullet":
            if active_run is None or active_run[0] != "bullet" or (active_run[1] != num_id) or int(ilvl) > int(active_run[2]):
                bullet_meta.append({"bulletStyle": _map_bullet_style(lvl_text, ilvl)})
            active_run = ("bullet", num_id, ilvl)
            continue

        list_style = ORDERED_FORMATS.get(num_fmt, "decimal")
        key = (num_id, ilvl)
        if key not in counters:
            counters[key] = start_val
        else:
            counters[key] += 1

        try:
            ilvl_int = int(ilvl)
            for k in list(counters.keys()):
                if k[0] == num_id and int(k[1]) > ilvl_int:
                    del counters[k]
        except ValueError:
            pass

        if active_run is None or active_run[0] != "ordered" or active_run[1] != num_id or int(ilvl) > int(active_run[2]):
            ordered_meta.append({"start": counters[key], "listStyle": list_style})
        active_run = ("ordered", num_id, ilvl)

    return ordered_meta, bullet_meta


def _html_to_tiptap(
    html: str,
    ordered_meta: List[Dict[str, Any]] | None = None,
    bullet_meta: List[Dict[str, Any]] | None = None,
) -> Dict[str, Any]:
    parser = _TipTapHTMLParser(ordered_meta=ordered_meta, bullet_meta=bullet_meta)
    parser.feed(html)
    parser.close()
    parser._flush_block()
    return {"type": "doc", "content": parser.nodes or [{"type": "paragraph"}]}


@router.get("", response_model=DocumentListResponse)
def list_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    owned_docs = (
        db.query(Document)
        .filter(Document.owner_id == current_user.id)
        .order_by(Document.updated_at.desc(), Document.id.desc())
        .all()
    )

    shared_rows = (
        db.query(Document, DocumentShare.role)
        .join(DocumentShare, DocumentShare.document_id == Document.id)
        .filter(DocumentShare.user_id == current_user.id)
        .order_by(Document.updated_at.desc(), Document.id.desc())
        .all()
    )

    owned = [
        DocumentListItem(
            id=doc.id,
            title=doc.title,
            updated_at=doc.updated_at,
            owner_name=current_user.name,
            owner_email=current_user.email,
            role="owner",
        )
        for doc in owned_docs
    ]

    shared = [
        DocumentListItem(
            id=doc.id,
            title=doc.title,
            updated_at=doc.updated_at,
            owner_name=doc.owner.name,
            owner_email=doc.owner.email,
            role=role,
        )
        for doc, role in shared_rows
    ]

    return DocumentListResponse(owned=owned, shared=shared)


@router.post("", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
def create_document(
    payload: DocumentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = Document(
        title=payload.title,
        content=payload.content,
        owner_id=current_user.id,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return _to_document_read(doc, "owner")


@router.post("/import", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
async def import_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    filename = os.path.basename(file.filename or "")
    stem, ext = os.path.splitext(filename)
    ext = ext.lower()

    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Only .txt, .md, and .docx files are allowed.",
        )

    raw_bytes = await file.read()
    if len(raw_bytes) > MAX_IMPORT_BYTES:
        raise HTTPException(
            status_code=413,
            detail="File is too large. Maximum allowed size is 1 MB.",
        )

    if len(raw_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    title = stem.strip() or "Untitled Document"

    if ext == ".docx":
        try:
            ordered_meta, bullet_meta = _extract_docx_list_meta(raw_bytes)
            result = mammoth.convert_to_html(
                io.BytesIO(raw_bytes),
                convert_image=mammoth.images.data_uri,
            )
            content = _html_to_tiptap(
                result.value,
                ordered_meta=ordered_meta,
                bullet_meta=bullet_meta,
            )
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Could not read .docx file. The file may be corrupted or invalid.",
            )
    else:
        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File must be valid UTF-8 text.",
            )

        if not text.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is empty.",
            )

        content = _text_to_tiptap(text, ext)

    doc = Document(
        title=title,
        content=content,
        owner_id=current_user.id,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return _to_document_read(doc, "owner")


@router.get("/{doc_id}", response_model=DocumentRead)
def get_document(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc, role = _get_document_and_role(doc_id, current_user, db)
    return _to_document_read(doc, role)


@router.get("/{doc_id}/export")
def export_document(
    doc_id: int,
    format: str = Query(..., description="Export format: pdf, docx, or txt"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    fmt = format.lower().strip()
    if fmt not in ("pdf", "docx", "txt"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported export format. Allowed formats: pdf, docx, txt.",
        )

    doc, _ = _get_document_and_role(doc_id, current_user, db)
    safe_title = re.sub(r'[^a-zA-Z0-9._ -]+', "", doc.title or "").strip() or "document"
    filename = f"{safe_title}.{fmt}"

    if fmt == "txt":
        data = export_txt(doc.content)
        media_type = "text/plain; charset=utf-8"
    elif fmt == "docx":
        data = export_docx(doc.content)
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    else:
        data = export_pdf(doc.content)
        media_type = "application/pdf"

    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.put("/{doc_id}", response_model=DocumentRead)
def update_document(
    doc_id: int,
    payload: DocumentUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc, role = _get_document_and_role(doc_id, current_user, db)
    if role not in ("owner", "editor"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You need editor or owner permissions to update this document.",
        )

    if payload.title is not None:
        doc.title = payload.title
    if payload.content is not None:
        encoded_size = len(json.dumps(payload.content).encode("utf-8"))
        if encoded_size > MAX_SAVE_BYTES:
            raise HTTPException(
                status_code=413,
                detail="Document content is too large to save (max 15 MB).",
            )
        doc.content = payload.content

    db.commit()
    db.refresh(doc)
    return _to_document_read(doc, role)


@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    if doc.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the document owner can delete this document.",
        )

    db.delete(doc)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
