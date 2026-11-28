import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import { useUser } from "../context/UserContext";
import FileUpload from "../components/FileUpload";

function formatDate(dateString) {
  if (!dateString) return "";
  return new Date(dateString).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

export default function Dashboard() {
  const navigate = useNavigate();
  const { currentUser } = useUser();

  const [owned, setOwned] = useState([]);
  const [shared, setShared] = useState([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState(null);

  const loadDocuments = async () => {
    if (!currentUser) return;
    setLoading(true);
    setError(null);
    try {
      const data = await api.get("/api/documents");
      setOwned(data.owned || []);
      setShared(data.shared || []);
    } catch (err) {
      setError(err.message || "Failed to load documents.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDocuments();
  }, [currentUser?.id]);

  const handleCreateDocument = async () => {
    setCreating(true);
    setError(null);
    try {
      const doc = await api.post("/api/documents", {
        title: "Untitled Document",
        content: { type: "doc", content: [{ type: "paragraph" }] },
      });
      navigate(`/document/${doc.id}`);
    } catch (err) {
      setError(err.message || "Failed to create document.");
    } finally {
      setCreating(false);
    }
  };

  const handleDelete = async (e, doc) => {
    e.stopPropagation();
    if (!window.confirm(`Delete "${doc.title}"? This cannot be undone.`)) {
      return;
    }

    setError(null);
    try {
      await api.delete(`/api/documents/${doc.id}`);
      setOwned((prev) => prev.filter((item) => item.id !== doc.id));
    } catch (err) {
      setError(err.message || "Failed to delete document.");
    }
  };

  return (
    <main className="page-container">
      <div className="dashboard-header">
        <div>
          <h1>Documents</h1>
          <p className="subtitle">
            {currentUser
              ? `Signed in as ${currentUser.name} (${currentUser.email})`
              : "Loading user..."}
          </p>
        </div>
        <div className="dashboard-actions">
          <FileUpload disabled={!currentUser} onError={setError} />
          <button
            type="button"
            className="btn-primary"
            onClick={handleCreateDocument}
            disabled={creating || !currentUser}
          >
            {creating ? "Creating..." : "New document"}
          </button>
        </div>
      </div>

      {error && <div className="alert-error">{error}</div>}

      {loading ? (
        <div className="loading-state" aria-busy="true">
          <p className="loading-text">Loading documents...</p>
        </div>
      ) : (
        <>
          <section className="doc-section">
            <div className="section-header">
              <h2>My documents</h2>
              <span className="section-count">{owned.length}</span>
            </div>
            {owned.length === 0 ? (
              <div className="empty-state">
                <p>No documents yet. Click New document or Import file above to get started.</p>
              </div>
            ) : (
              <div className="doc-cards">
                {owned.map((doc) => (
                  <div
                    key={doc.id}
                    className="doc-card-row"
                    onClick={() => navigate(`/document/${doc.id}`)}
                    role="button"
                    tabIndex={0}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") navigate(`/document/${doc.id}`);
                    }}
                  >
                    <div className="doc-card-main">
                      <span className="doc-card-title" title={doc.title}>
                        {doc.title}
                      </span>
                      <span className="doc-card-meta">
                        {doc.owner_name} · Updated {formatDate(doc.updated_at)}
                      </span>
                    </div>
                    <div className="doc-card-right">
                      <span className="role-badge role-owner">Owner</span>
                      <button
                        type="button"
                        className="btn-danger-outline"
                        onClick={(e) => handleDelete(e, doc)}
                      >
                        Delete
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="doc-section doc-section-divided">
            <div className="section-header">
              <h2>Shared with me</h2>
              <span className="section-count">{shared.length}</span>
            </div>
            {shared.length === 0 ? (
              <div className="empty-state">
                <p>
                  No documents have been shared with you yet. Documents shared with your email will
                  appear here.
                </p>
              </div>
            ) : (
              <div className="doc-cards">
                {shared.map((doc) => (
                  <div
                    key={doc.id}
                    className="doc-card-row"
                    onClick={() => navigate(`/document/${doc.id}`)}
                    role="button"
                    tabIndex={0}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") navigate(`/document/${doc.id}`);
                    }}
                  >
                    <div className="doc-card-main">
                      <span className="doc-card-title" title={doc.title}>
                        {doc.title}
                      </span>
                      <span className="doc-card-meta">
                        Owner: {doc.owner_name} · Updated {formatDate(doc.updated_at)}
                      </span>
                    </div>
                    <div className="doc-card-right">
                      <span className={`role-badge role-${doc.role}`}>
                        {doc.role === "editor" ? "Editor" : "Viewer"}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </>
      )}
    </main>
  );
}
