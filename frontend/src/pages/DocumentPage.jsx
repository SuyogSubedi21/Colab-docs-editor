import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api/client";
import { useUser } from "../context/UserContext";
import Editor from "../components/Editor";
import ShareModal from "../components/ShareModal";

export default function DocumentPage() {
  const { id } = useParams();
  const { currentUser } = useUser();

  const [doc, setDoc] = useState(null);
  const [title, setTitle] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [saveStatus, setSaveStatus] = useState("idle"); // "idle" | "saving" | "saved" | "error"
  const [shareOpen, setShareOpen] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState(null);

  const latestRef = useRef({ title: "", content: null });
  const isSavingRef = useRef(false);
  const pendingSaveRef = useRef(false);
  const dirtyRef = useRef(false);
  const debounceTimerRef = useRef(null);
  const isViewerRef = useRef(false);

  const isViewer = doc?.role === "viewer";
  isViewerRef.current = isViewer;

  const performSave = useCallback(async () => {
    if (isViewerRef.current || !latestRef.current.content) return;
    if (isSavingRef.current) {
      pendingSaveRef.current = true;
      return;
    }

    isSavingRef.current = true;
    pendingSaveRef.current = false;
    dirtyRef.current = false;
    setSaveStatus("saving");

    try {
      await api.put(`/api/documents/${id}`, {
        title: latestRef.current.title || "Untitled Document",
        content: latestRef.current.content,
      });
      setSaveStatus("saved");
    } catch {
      dirtyRef.current = true;
      setSaveStatus("error");
    } finally {
      isSavingRef.current = false;
      if (pendingSaveRef.current) {
        performSave();
      }
    }
  }, [id]);

  const performSaveRef = useRef(performSave);
  performSaveRef.current = performSave;

  useEffect(() => {
    if (!currentUser) return;

    let cancelled = false;
    setLoading(true);
    setError(null);
    setSaveStatus("idle");
    dirtyRef.current = false;

    if (debounceTimerRef.current) {
      clearTimeout(debounceTimerRef.current);
      debounceTimerRef.current = null;
    }

    async function fetchDocument() {
      try {
        const data = await api.get(`/api/documents/${id}`);
        if (cancelled) return;
        setDoc(data);
        setTitle(data.title);
        latestRef.current = { title: data.title, content: data.content };
      } catch (err) {
        if (cancelled) return;
        if (err.status === 403) {
          setError("You do not have access to this document (403 Forbidden).");
        } else if (err.status === 404) {
          setError("Document not found (404).");
        } else {
          setError(err.message || "Failed to load document.");
        }
        setDoc(null);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    fetchDocument();
    return () => {
      cancelled = true;
      if (debounceTimerRef.current) {
        clearTimeout(debounceTimerRef.current);
        debounceTimerRef.current = null;
      }
      if (dirtyRef.current && !isViewerRef.current) {
        performSaveRef.current();
      }
    };
  }, [id, currentUser?.id]);

  const scheduleSave = useCallback(() => {
    if (isViewerRef.current) return;
    dirtyRef.current = true;
    if (debounceTimerRef.current) {
      clearTimeout(debounceTimerRef.current);
    }
    debounceTimerRef.current = setTimeout(() => {
      debounceTimerRef.current = null;
      performSave();
    }, 1000);
  }, [performSave]);

  const handleTitleChange = (e) => {
    const nextTitle = e.target.value;
    setTitle(nextTitle);
    latestRef.current.title = nextTitle;
    scheduleSave();
  };

  const handleContentChange = (nextContent) => {
    latestRef.current.content = nextContent;
    scheduleSave();
  };

  const handleExport = async (format) => {
    if (!format) return;
    setExporting(true);
    setExportError(null);
    try {
      const { blob, filename } = await api.download(
        `/api/documents/${id}/export?format=${format}`
      );
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      setExportError(err.message || "Failed to export document.");
    } finally {
      setExporting(false);
    }
  };

  if (loading) {
    return (
      <main className="page-container page-container-doc">
        <div className="doc-topbar">
          <Link to="/" className="back-link">
            Back to documents
          </Link>
          <div className="doc-title-row">
            <div className="doc-title-group">
              <div className="doc-title-placeholder" aria-hidden="true" />
            </div>
          </div>
        </div>
        <div className="loading-state loading-state-doc" aria-busy="true">
          <p className="loading-text">Loading document...</p>
        </div>
      </main>
    );
  }

  if (error) {
    return (
      <main className="page-container page-container-doc">
        <div className="doc-topbar">
          <Link to="/" className="back-link">
            Back to documents
          </Link>
        </div>
        <div className="alert-error">
          <p>{error}</p>
        </div>
      </main>
    );
  }

  return (
    <main className="page-container page-container-doc">
      <div className="doc-topbar">
        <Link to="/" className="back-link">
          Back to documents
        </Link>

        <div className="doc-title-row">
          <div className="doc-title-group">
            <input
              type="text"
              className="doc-title-input"
              value={title}
              onChange={handleTitleChange}
              readOnly={isViewer}
              placeholder="Untitled Document"
              aria-label="Document title"
            />
            {isViewer ? (
              <span className="role-badge role-viewer">Read-only</span>
            ) : (
              <span className={`save-status save-status-${saveStatus}`}>
                {saveStatus === "saving" && "Saving..."}
                {saveStatus === "saved" && "Saved"}
                {saveStatus === "error" && "Error saving"}
              </span>
            )}
          </div>

          <div className="doc-actions">
            {doc.role === "owner" && (
              <button
                type="button"
                className="btn-secondary"
                onClick={() => setShareOpen(true)}
              >
                Share
              </button>
            )}
            <div className="export-group">
              <span className="export-label">{exporting ? "Exporting..." : "Export:"}</span>
              <button
                type="button"
                className="btn-secondary"
                onClick={() => handleExport("pdf")}
                disabled={exporting}
              >
                PDF
              </button>
              <button
                type="button"
                className="btn-secondary"
                onClick={() => handleExport("docx")}
                disabled={exporting}
              >
                Word
              </button>
              <button
                type="button"
                className="btn-secondary"
                onClick={() => handleExport("txt")}
                disabled={exporting}
              >
                Text
              </button>
            </div>
          </div>
        </div>
      </div>

      {exportError && <div className="alert-error">{exportError}</div>}

      <Editor
        key={`${doc.id}-${currentUser?.id}-${doc.role}`}
        content={doc.content}
        onChange={handleContentChange}
        readOnly={isViewer}
      />

      {shareOpen && (
        <ShareModal docId={doc.id} onClose={() => setShareOpen(false)} />
      )}
    </main>
  );
}
