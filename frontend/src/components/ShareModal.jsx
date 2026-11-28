import { useEffect, useState } from "react";
import { api } from "../api/client";

export default function ShareModal({ docId, onClose }) {
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("viewer");
  const [accessList, setAccessList] = useState([]);
  const [loadingAccess, setLoadingAccess] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(null);

  const loadAccess = async () => {
    setLoadingAccess(true);
    setError(null);
    try {
      const data = await api.get(`/api/documents/${docId}/access`);
      setAccessList(data);
    } catch (err) {
      setError(err.message || "Failed to load access list.");
    } finally {
      setLoadingAccess(false);
    }
  };

  useEffect(() => {
    loadAccess();
  }, [docId]);

  const handleShare = async (e) => {
    e.preventDefault();
    if (!email.trim()) return;

    setSubmitting(true);
    setError(null);
    setSuccess(null);

    try {
      const result = await api.post(`/api/documents/${docId}/share`, {
        email: email.trim(),
        role,
      });
      setSuccess(`Updated access for ${result.user_email} (${result.role}).`);
      setEmail("");
      await loadAccess();
    } catch (err) {
      setError(err.message || "Failed to share document.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h2>Share Document</h2>
          <button type="button" className="btn-close" onClick={onClose} aria-label="Close">
            ×
          </button>
        </div>

        <form onSubmit={handleShare} className="share-form">
          <input
            type="email"
            className="share-input"
            placeholder="User email (e.g. bob@example.com)"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
          <select
            className="share-select"
            value={role}
            onChange={(e) => setRole(e.target.value)}
            aria-label="Share role"
          >
            <option value="viewer">Viewer</option>
            <option value="editor">Editor</option>
          </select>
          <button type="submit" className="btn-primary" disabled={submitting}>
            {submitting ? "Sharing..." : "Share"}
          </button>
        </form>

        {error && <div className="alert-error">{error}</div>}
        {success && <div className="alert-success">{success}</div>}

        <div className="access-section">
          <h3>People with access</h3>
          {loadingAccess ? (
            <div className="access-list access-list-loading" aria-busy="true">
              <p className="loading-text">Loading access list...</p>
            </div>
          ) : (
            <ul className="access-list">
              {accessList.map((entry) => (
                <li key={entry.user_id} className="access-item">
                  <div>
                    <div className="access-name">{entry.name}</div>
                    <div className="access-email">{entry.email}</div>
                  </div>
                  <span className={`role-badge role-${entry.role}`}>
                    {entry.role.charAt(0).toUpperCase() + entry.role.slice(1)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
