import base64
import io
import zipfile
from PIL import Image as PILImage
from app.models import DocumentShare, User


def _get_user_id(db_session, email: str) -> int:
    user = db_session.query(User).filter(User.email == email).first()
    assert user is not None
    return user.id


def test_non_shared_user_gets_403_on_get(client, db_session):
    alice_id = _get_user_id(db_session, "alice@example.com")
    bob_id = _get_user_id(db_session, "bob@example.com")

    create_resp = client.post(
        "/api/documents",
        json={"title": "Alice Secret", "content": {"type": "doc", "content": []}},
        headers={"X-User-Id": str(alice_id)},
    )
    assert create_resp.status_code == 201
    doc_id = create_resp.json()["id"]

    # Bob has no share record
    get_resp = client.get(
        f"/api/documents/{doc_id}",
        headers={"X-User-Id": str(bob_id)},
    )
    assert get_resp.status_code == 403


def test_viewer_gets_403_on_put_and_editor_can_put(client, db_session):
    alice_id = _get_user_id(db_session, "alice@example.com")
    bob_id = _get_user_id(db_session, "bob@example.com")
    charlie_id = _get_user_id(db_session, "charlie@example.com")

    create_resp = client.post(
        "/api/documents",
        json={"title": "Shared Doc", "content": {"type": "doc", "content": []}},
        headers={"X-User-Id": str(alice_id)},
    )
    assert create_resp.status_code == 201
    doc_id = create_resp.json()["id"]

    # Share with Bob as viewer and Charlie as editor
    db_session.add(DocumentShare(document_id=doc_id, user_id=bob_id, role="viewer"))
    db_session.add(DocumentShare(document_id=doc_id, user_id=charlie_id, role="editor"))
    db_session.commit()

    # Bob (viewer) can GET and receives role="viewer"
    bob_get = client.get(
        f"/api/documents/{doc_id}",
        headers={"X-User-Id": str(bob_id)},
    )
    assert bob_get.status_code == 200
    assert bob_get.json()["role"] == "viewer"

    # Bob (viewer) gets 403 on PUT
    bob_put = client.put(
        f"/api/documents/{doc_id}",
        json={"title": "Bob Hijack"},
        headers={"X-User-Id": str(bob_id)},
    )
    assert bob_put.status_code == 403

    # Charlie (editor) can PUT successfully
    new_content = {
        "type": "doc",
        "content": [
            {"type": "paragraph", "content": [{"type": "text", "text": "Edited by Charlie"}]}
        ],
    }
    charlie_put = client.put(
        f"/api/documents/{doc_id}",
        json={"title": "Updated by Charlie", "content": new_content},
        headers={"X-User-Id": str(charlie_id)},
    )
    assert charlie_put.status_code == 200
    data = charlie_put.json()
    assert data["title"] == "Updated by Charlie"
    assert data["content"] == new_content
    assert data["role"] == "editor"


def test_list_owned_vs_shared_and_viewer_sees_shared_doc(client, db_session):
    alice_id = _get_user_id(db_session, "alice@example.com")
    bob_id = _get_user_id(db_session, "bob@example.com")

    # Alice creates two docs, Bob creates one doc
    doc1 = client.post(
        "/api/documents",
        json={"title": "Alice Doc 1"},
        headers={"X-User-Id": str(alice_id)},
    ).json()
    doc2 = client.post(
        "/api/documents",
        json={"title": "Alice Doc 2"},
        headers={"X-User-Id": str(alice_id)},
    ).json()
    bob_doc = client.post(
        "/api/documents",
        json={"title": "Bob Doc"},
        headers={"X-User-Id": str(bob_id)},
    ).json()

    # Before sharing, Bob only sees Bob Doc in owned, nothing in shared
    bob_list = client.get("/api/documents", headers={"X-User-Id": str(bob_id)})
    assert bob_list.status_code == 200
    assert [d["id"] for d in bob_list.json()["owned"]] == [bob_doc["id"]]
    assert bob_list.json()["shared"] == []

    # Alice shares doc1 with Bob as viewer
    share_resp = client.post(
        f"/api/documents/{doc1['id']}/share",
        json={"email": "bob@example.com", "role": "viewer"},
        headers={"X-User-Id": str(alice_id)},
    )
    assert share_resp.status_code == 200
    assert share_resp.json()["role"] == "viewer"

    # Bob now sees doc1 in shared with owner_name="Alice" and role="viewer"
    bob_list_after = client.get("/api/documents", headers={"X-User-Id": str(bob_id)})
    assert bob_list_after.status_code == 200
    shared = bob_list_after.json()["shared"]
    assert len(shared) == 1
    assert shared[0]["id"] == doc1["id"]
    assert shared[0]["owner_name"] == "Alice"
    assert shared[0]["role"] == "viewer"

    # Bob can open doc1 via GET
    bob_get = client.get(f"/api/documents/{doc1['id']}", headers={"X-User-Id": str(bob_id)})
    assert bob_get.status_code == 200
    assert bob_get.json()["role"] == "viewer"

    # Alice sees both her docs in owned
    alice_list = client.get("/api/documents", headers={"X-User-Id": str(alice_id)})
    assert len(alice_list.json()["owned"]) == 2
    assert {d["id"] for d in alice_list.json()["owned"]} == {doc1["id"], doc2["id"]}


def test_share_endpoint_rules_and_role_update(client, db_session):
    alice_id = _get_user_id(db_session, "alice@example.com")
    bob_id = _get_user_id(db_session, "bob@example.com")

    doc_id = client.post(
        "/api/documents",
        json={"title": "Share Rules Doc"},
        headers={"X-User-Id": str(alice_id)},
    ).json()["id"]

    # Unknown email -> 404
    unknown_resp = client.post(
        f"/api/documents/{doc_id}/share",
        json={"email": "nobody@example.com", "role": "viewer"},
        headers={"X-User-Id": str(alice_id)},
    )
    assert unknown_resp.status_code == 404

    # Owner self-share -> 400
    self_resp = client.post(
        f"/api/documents/{doc_id}/share",
        json={"email": "alice@example.com", "role": "editor"},
        headers={"X-User-Id": str(alice_id)},
    )
    assert self_resp.status_code == 400

    # Non-owner attempting to share -> 403
    non_owner_resp = client.post(
        f"/api/documents/{doc_id}/share",
        json={"email": "charlie@example.com", "role": "viewer"},
        headers={"X-User-Id": str(bob_id)},
    )
    assert non_owner_resp.status_code == 403

    # Owner shares with Bob as viewer
    share_viewer = client.post(
        f"/api/documents/{doc_id}/share",
        json={"email": "bob@example.com", "role": "viewer"},
        headers={"X-User-Id": str(alice_id)},
    )
    assert share_viewer.status_code == 200
    assert share_viewer.json()["role"] == "viewer"

    # Owner updates Bob to editor by calling share again
    share_editor = client.post(
        f"/api/documents/{doc_id}/share",
        json={"email": "bob@example.com", "role": "editor"},
        headers={"X-User-Id": str(alice_id)},
    )
    assert share_editor.status_code == 200
    assert share_editor.json()["role"] == "editor"

    # Access list shows owner + Bob as editor
    access_resp = client.get(
        f"/api/documents/{doc_id}/access",
        headers={"X-User-Id": str(alice_id)},
    )
    assert access_resp.status_code == 200
    entries = access_resp.json()
    assert len(entries) == 2
    assert entries[0]["role"] == "owner"
    assert entries[1]["email"] == "bob@example.com"
    assert entries[1]["role"] == "editor"


def test_delete_document_owner_only(client, db_session):
    alice_id = _get_user_id(db_session, "alice@example.com")
    bob_id = _get_user_id(db_session, "bob@example.com")

    doc_id = client.post(
        "/api/documents",
        json={"title": "To Delete"},
        headers={"X-User-Id": str(alice_id)},
    ).json()["id"]

    # Non-owner gets 403
    bob_del = client.delete(f"/api/documents/{doc_id}", headers={"X-User-Id": str(bob_id)})
    assert bob_del.status_code == 403

    # Owner deletes -> 204
    alice_del = client.delete(f"/api/documents/{doc_id}", headers={"X-User-Id": str(alice_id)})
    assert alice_del.status_code == 204

    # Subsequent GET -> 404
    get_after = client.get(f"/api/documents/{doc_id}", headers={"X-User-Id": str(alice_id)})
    assert get_after.status_code == 404


def test_import_txt_success(client, db_session):
    alice_id = _get_user_id(db_session, "alice@example.com")

    resp = client.post(
        "/api/documents/import",
        files={"file": ("meeting-notes.txt", b"First line\n\nSecond line", "text/plain")},
        headers={"X-User-Id": str(alice_id)},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["title"] == "meeting-notes"
    assert data["role"] == "owner"
    assert data["content"] == {
        "type": "doc",
        "content": [
            {"type": "paragraph", "content": [{"type": "text", "text": "First line"}]},
            {"type": "paragraph", "content": [{"type": "text", "text": "Second line"}]},
        ],
    }


def test_import_md_heading_and_list(client, db_session):
    alice_id = _get_user_id(db_session, "alice@example.com")
    md_bytes = b"# Project Plan\n\n- Item one\n- Item two\n\nSummary paragraph."

    resp = client.post(
        "/api/documents/import",
        files={"file": ("plan.md", md_bytes, "text/markdown")},
        headers={"X-User-Id": str(alice_id)},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["title"] == "plan"
    nodes = data["content"]["content"]
    assert nodes[0] == {
        "type": "heading",
        "attrs": {"level": 1},
        "content": [{"type": "text", "text": "Project Plan"}],
    }
    assert nodes[1]["type"] == "bulletList"
    assert len(nodes[1]["content"]) == 2
    assert nodes[2] == {
        "type": "paragraph",
        "content": [{"type": "text", "text": "Summary paragraph."}],
    }


def test_import_rejects_invalid_extension_empty_and_oversized(client, db_session):
    alice_id = _get_user_id(db_session, "alice@example.com")

    # Unsupported extension -> 400
    bad_ext = client.post(
        "/api/documents/import",
        files={"file": ("resume.pdf", b"%PDF-1.4", "application/pdf")},
        headers={"X-User-Id": str(alice_id)},
    )
    assert bad_ext.status_code == 400

    # Empty file -> 400
    empty_resp = client.post(
        "/api/documents/import",
        files={"file": ("empty.txt", b"", "text/plain")},
        headers={"X-User-Id": str(alice_id)},
    )
    assert empty_resp.status_code == 400

    # Oversized (> 1 MB) -> 413
    oversized_bytes = b"a" * (1024 * 1024 + 1)
    big_resp = client.post(
        "/api/documents/import",
        files={"file": ("huge.txt", oversized_bytes, "text/plain")},
        headers={"X-User-Id": str(alice_id)},
    )
    assert big_resp.status_code == 413


def _make_docx_bytes() -> bytes:
    content_types = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/>
</Types>"""

    rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""

    doc_rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering" Target="numbering.xml"/>
</Relationships>"""

    numbering_xml = """<?xml version="1.0" encoding="UTF-8"?>
<w:numbering xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:abstractNum w:abstractNumId="0">
    <w:lvl w:ilvl="0">
      <w:numFmt w:val="bullet"/>
      <w:lvlText w:val="•"/>
    </w:lvl>
  </w:abstractNum>
  <w:num w:numId="1">
    <w:abstractNumId w:val="0"/>
  </w:num>
</w:numbering>"""

    document_xml = """<?xml version="1.0" encoding="UTF-8"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p>
      <w:pPr><w:pStyle w:val="Heading1"/></w:pPr>
      <w:r><w:t>Quarterly Report</w:t></w:r>
    </w:p>
    <w:p>
      <w:r><w:t xml:space="preserve">Status: </w:t></w:r>
      <w:r><w:rPr><w:b/></w:rPr><w:t>On Track</w:t></w:r>
    </w:p>
    <w:p>
      <w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>
      <w:r><w:t>First bullet</w:t></w:r>
    </w:p>
    <w:p>
      <w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>
      <w:r><w:t>Second bullet</w:t></w:r>
    </w:p>
  </w:body>
</w:document>"""

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/_rels/document.xml.rels", doc_rels)
        zf.writestr("word/numbering.xml", numbering_xml)
        zf.writestr("word/document.xml", document_xml)
    return buf.getvalue()


def test_import_docx_success(client, db_session):
    alice_id = _get_user_id(db_session, "alice@example.com")
    docx_bytes = _make_docx_bytes()

    resp = client.post(
        "/api/documents/import",
        files={
            "file": (
                "report.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        headers={"X-User-Id": str(alice_id)},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["title"] == "report"
    assert data["role"] == "owner"

    nodes = data["content"]["content"]
    assert nodes[0] == {
        "type": "heading",
        "attrs": {"level": 1},
        "content": [{"type": "text", "text": "Quarterly Report"}],
    }
    assert nodes[1]["type"] == "paragraph"
    assert nodes[1]["content"][1] == {
        "type": "text",
        "text": "On Track",
        "marks": [{"type": "bold"}],
    }
    assert nodes[2]["type"] == "bulletList"
    assert len(nodes[2]["content"]) == 2


def test_import_corrupt_docx_returns_400(client, db_session):
    alice_id = _get_user_id(db_session, "alice@example.com")

    resp = client.post(
        "/api/documents/import",
        files={
            "file": (
                "broken.docx",
                b"not-a-valid-zip-or-docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        headers={"X-User-Id": str(alice_id)},
    )
    assert resp.status_code == 400
    assert "corrupted" in resp.json()["detail"].lower() or "invalid" in resp.json()["detail"].lower()


def test_export_all_formats_and_permissions(client, db_session):
    alice_id = _get_user_id(db_session, "alice@example.com")
    bob_id = _get_user_id(db_session, "bob@example.com")

    content = {
        "type": "doc",
        "content": [
            {
                "type": "heading",
                "attrs": {"level": 1},
                "content": [{"type": "text", "text": "Export Heading"}],
            },
            {
                "type": "paragraph",
                "content": [
                    {"type": "text", "text": "Normal and "},
                    {"type": "text", "text": "bold", "marks": [{"type": "bold"}]},
                ],
            },
            {
                "type": "bulletList",
                "content": [
                    {
                        "type": "listItem",
                        "content": [
                            {"type": "paragraph", "content": [{"type": "text", "text": "Bullet 1"}]}
                        ],
                    }
                ],
            },
        ],
    }

    doc_id = client.post(
        "/api/documents",
        json={"title": "My/Unsafe:Title?", "content": content},
        headers={"X-User-Id": str(alice_id)},
    ).json()["id"]

    # Non-shared user gets 403
    bob_resp = client.get(
        f"/api/documents/{doc_id}/export?format=pdf",
        headers={"X-User-Id": str(bob_id)},
    )
    assert bob_resp.status_code == 403

    # Invalid format gets 400
    bad_fmt = client.get(
        f"/api/documents/{doc_id}/export?format=html",
        headers={"X-User-Id": str(alice_id)},
    )
    assert bad_fmt.status_code == 400

    # All 3 formats succeed with right content-type and non-empty body
    expected = {
        "txt": "text/plain",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "pdf": "application/pdf",
    }
    for fmt, ctype in expected.items():
        resp = client.get(
            f"/api/documents/{doc_id}/export?format={fmt}",
            headers={"X-User-Id": str(alice_id)},
        )
        assert resp.status_code == 200
        assert ctype in resp.headers["content-type"]
        assert "attachment;" in resp.headers["content-disposition"]
        assert f".{fmt}" in resp.headers["content-disposition"]
        assert len(resp.content) > 0


def test_export_with_fonts_and_unknown_font_fallback(client, db_session):
    alice_id = _get_user_id(db_session, "alice@example.com")

    content = {
        "type": "doc",
        "content": [
            {
                "type": "paragraph",
                "content": [
                    {
                        "type": "text",
                        "text": "Sans text ",
                        "marks": [
                            {"type": "textStyle", "attrs": {"fontFamily": "Arial, Helvetica, sans-serif"}}
                        ],
                    },
                    {
                        "type": "text",
                        "text": "Serif bold ",
                        "marks": [
                            {"type": "bold"},
                            {"type": "textStyle", "attrs": {"fontFamily": "Georgia, Times New Roman, serif"}},
                        ],
                    },
                    {
                        "type": "text",
                        "text": "Mono italic ",
                        "marks": [
                            {"type": "italic"},
                            {"type": "textStyle", "attrs": {"fontFamily": "Courier New, monospace"}},
                        ],
                    },
                    {
                        "type": "text",
                        "text": "Unknown font",
                        "marks": [
                            {"type": "textStyle", "attrs": {"fontFamily": "Papyrus, fantasy"}}
                        ],
                    },
                ],
            }
        ],
    }

    doc_id = client.post(
        "/api/documents",
        json={"title": "Fonts Doc", "content": content},
        headers={"X-User-Id": str(alice_id)},
    ).json()["id"]

    for fmt in ("docx", "pdf"):
        resp = client.get(
            f"/api/documents/{doc_id}/export?format={fmt}",
            headers={"X-User-Id": str(alice_id)},
        )
        assert resp.status_code == 200
        assert len(resp.content) > 0


def _make_tiny_png_bytes() -> bytes:
    buf = io.BytesIO()
    PILImage.new("RGB", (20, 20), color=(37, 99, 235)).save(buf, format="PNG")
    return buf.getvalue()


def test_export_with_image_alignment_and_line_spacing(client, db_session):
    alice_id = _get_user_id(db_session, "alice@example.com")
    b64_png = base64.b64encode(_make_tiny_png_bytes()).decode("ascii")
    data_url = f"data:image/png;base64,{b64_png}"

    content = {
        "type": "doc",
        "content": [
            {
                "type": "paragraph",
                "attrs": {"textAlign": "center", "lineHeight": "1.5"},
                "content": [{"type": "text", "text": "Centered 1.5x spaced paragraph"}],
            },
            {
                "type": "image",
                "attrs": {"src": data_url},
            },
        ],
    }

    doc_id = client.post(
        "/api/documents",
        json={"title": "Rich Media Doc", "content": content},
        headers={"X-User-Id": str(alice_id)},
    ).json()["id"]

    for fmt in ("pdf", "docx"):
        resp = client.get(
            f"/api/documents/{doc_id}/export?format={fmt}",
            headers={"X-User-Id": str(alice_id)},
        )
        assert resp.status_code == 200
        assert len(resp.content) > 0


def _make_docx_with_numbered_list_and_image() -> bytes:
    png_bytes = _make_tiny_png_bytes()

    content_types = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Default Extension="png" ContentType="image/png"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/>
</Types>"""

    rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""

    doc_rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering" Target="numbering.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/image1.png"/>
</Relationships>"""

    numbering_xml = """<?xml version="1.0" encoding="UTF-8"?>
<w:numbering xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:abstractNum w:abstractNumId="0">
    <w:lvl w:ilvl="0">
      <w:numFmt w:val="decimal"/>
      <w:lvlText w:val="%1."/>
    </w:lvl>
  </w:abstractNum>
  <w:num w:numId="1">
    <w:abstractNumId w:val="0"/>
  </w:num>
</w:numbering>"""

    document_xml = """<?xml version="1.0" encoding="UTF-8"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
            xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
            xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
            xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
            xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">
  <w:body>
    <w:p>
      <w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>
      <w:r><w:t>Step one</w:t></w:r>
    </w:p>
    <w:p>
      <w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>
      <w:r><w:t>Step two</w:t></w:r>
    </w:p>
    <w:p>
      <w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr>
      <w:r><w:t>Step three</w:t></w:r>
    </w:p>
    <w:p>
      <w:r>
        <w:drawing>
          <wp:inline>
            <wp:extent cx="952500" cy="952500"/>
            <wp:docPr id="1" name="Picture 1"/>
            <a:graphic>
              <a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">
                <pic:pic>
                  <pic:nvPicPr><pic:cNvPr id="0" name="image1.png"/><pic:cNvPicPr/></pic:nvPicPr>
                  <pic:blipFill><a:blip r:embed="rId2"/></pic:blipFill>
                  <pic:spPr/>
                </pic:pic>
              </a:graphicData>
            </a:graphic>
          </wp:inline>
        </w:drawing>
      </w:r>
    </w:p>
  </w:body>
</w:document>"""

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/_rels/document.xml.rels", doc_rels)
        zf.writestr("word/numbering.xml", numbering_xml)
        zf.writestr("word/document.xml", document_xml)
        zf.writestr("word/media/image1.png", png_bytes)
    return buf.getvalue()


def test_import_docx_numbered_list_and_image(client, db_session):
    alice_id = _get_user_id(db_session, "alice@example.com")
    docx_bytes = _make_docx_with_numbered_list_and_image()

    resp = client.post(
        "/api/documents/import",
        files={
            "file": (
                "steps-and-image.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        headers={"X-User-Id": str(alice_id)},
    )
    assert resp.status_code == 201
    nodes = resp.json()["content"]["content"]

    ordered_lists = [n for n in nodes if n["type"] == "orderedList"]
    assert len(ordered_lists) == 1
    assert len(ordered_lists[0]["content"]) == 3

    images = [n for n in nodes if n["type"] == "image"]
    assert len(images) == 1
    assert images[0]["attrs"]["src"].startswith("data:image/png;base64,")


def _make_docx_mixed_and_continued_lists() -> bytes:
    content_types = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/>
</Types>"""

    rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""

    doc_rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering" Target="numbering.xml"/>
</Relationships>"""

    numbering_xml = """<?xml version="1.0" encoding="UTF-8"?>
<w:numbering xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:abstractNum w:abstractNumId="0">
    <w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:lvlText w:val="%1."/></w:lvl>
  </w:abstractNum>
  <w:abstractNum w:abstractNumId="1">
    <w:lvl w:ilvl="0"><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/></w:lvl>
    <w:lvl w:ilvl="1"><w:numFmt w:val="bullet"/><w:lvlText w:val="o"/></w:lvl>
  </w:abstractNum>
  <w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>
  <w:num w:numId="2"><w:abstractNumId w:val="1"/></w:num>
</w:numbering>"""

    document_xml = """<?xml version="1.0" encoding="UTF-8"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr><w:r><w:t>First</w:t></w:r></w:p>
    <w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr><w:r><w:t>Second</w:t></w:r></w:p>
    <w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr><w:r><w:t>Third</w:t></w:r></w:p>
    <w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="2"/></w:numPr></w:pPr><w:r><w:t>Bullet A</w:t></w:r></w:p>
    <w:p><w:pPr><w:numPr><w:ilvl w:val="1"/><w:numId w:val="2"/></w:numPr></w:pPr><w:r><w:t>Bullet A1</w:t></w:r></w:p>
    <w:p><w:r><w:t>Interlude paragraph</w:t></w:r></w:p>
    <w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr><w:r><w:t>Fourth</w:t></w:r></w:p>
    <w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr><w:r><w:t>Fifth</w:t></w:r></w:p>
  </w:body>
</w:document>"""

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/_rels/document.xml.rels", doc_rels)
        zf.writestr("word/numbering.xml", numbering_xml)
        zf.writestr("word/document.xml", document_xml)
    return buf.getvalue()


def test_import_docx_preserves_bullets_order_and_continued_start(client, db_session):
    alice_id = _get_user_id(db_session, "alice@example.com")
    docx_bytes = _make_docx_mixed_and_continued_lists()

    resp = client.post(
        "/api/documents/import",
        files={
            "file": (
                "mixed-lists.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        headers={"X-User-Id": str(alice_id)},
    )
    assert resp.status_code == 201
    nodes = resp.json()["content"]["content"]

    assert nodes[0]["type"] == "orderedList"
    assert len(nodes[0]["content"]) == 3
    assert nodes[0]["content"][0]["content"][0]["content"][0]["text"] == "First"
    assert nodes[0]["content"][2]["content"][0]["content"][0]["text"] == "Third"

    assert nodes[1]["type"] == "bulletList"
    assert len(nodes[1]["content"]) == 1
    assert nodes[1]["content"][0]["content"][0]["content"][0]["text"] == "Bullet A"
    assert nodes[1]["content"][0]["content"][1]["type"] == "bulletList"

    assert nodes[2]["type"] == "paragraph"
    assert nodes[2]["content"][0]["text"] == "Interlude paragraph"

    assert nodes[3]["type"] == "orderedList"
    assert nodes[3]["attrs"]["start"] == 4
    assert nodes[3]["attrs"]["listStyle"] == "decimal"
    assert len(nodes[3]["content"]) == 2
    assert nodes[3]["content"][0]["content"][0]["content"][0]["text"] == "Fourth"


def _make_docx_roman_and_letter_lists() -> bytes:
    content_types = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/>
</Types>"""

    rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""

    doc_rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/numbering" Target="numbering.xml"/>
</Relationships>"""

    numbering_xml = """<?xml version="1.0" encoding="UTF-8"?>
<w:numbering xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:abstractNum w:abstractNumId="0">
    <w:lvl w:ilvl="0"><w:start w:val="3"/><w:numFmt w:val="lowerRoman"/><w:lvlText w:val="%1."/></w:lvl>
  </w:abstractNum>
  <w:abstractNum w:abstractNumId="1">
    <w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="lowerLetter"/><w:lvlText w:val="%1."/></w:lvl>
  </w:abstractNum>
  <w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>
  <w:num w:numId="2"><w:abstractNumId w:val="1"/></w:num>
</w:numbering>"""

    document_xml = """<?xml version="1.0" encoding="UTF-8"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr><w:r><w:t>Roman three</w:t></w:r></w:p>
    <w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr></w:pPr><w:r><w:t>Roman four</w:t></w:r></w:p>
    <w:p><w:r><w:t>Break</w:t></w:r></w:p>
    <w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="2"/></w:numPr></w:pPr><w:r><w:t>Letter a</w:t></w:r></w:p>
    <w:p><w:pPr><w:numPr><w:ilvl w:val="0"/><w:numId w:val="2"/></w:numPr></w:pPr><w:r><w:t>Letter b</w:t></w:r></w:p>
  </w:body>
</w:document>"""

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/_rels/document.xml.rels", doc_rels)
        zf.writestr("word/numbering.xml", numbering_xml)
        zf.writestr("word/document.xml", document_xml)
    return buf.getvalue()


def test_import_docx_roman_and_letter_list_styles(client, db_session):
    alice_id = _get_user_id(db_session, "alice@example.com")
    docx_bytes = _make_docx_roman_and_letter_lists()

    resp = client.post(
        "/api/documents/import",
        files={
            "file": (
                "roman-letter.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        headers={"X-User-Id": str(alice_id)},
    )
    assert resp.status_code == 201
    nodes = resp.json()["content"]["content"]

    assert nodes[0]["type"] == "orderedList"
    assert nodes[0]["attrs"] == {"start": 3, "listStyle": "lowerRoman"}

    assert nodes[2]["type"] == "orderedList"
    assert nodes[2]["attrs"] == {"listStyle": "lowerLetter"}
