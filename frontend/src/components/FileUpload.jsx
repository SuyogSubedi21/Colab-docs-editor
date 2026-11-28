import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";

export default function FileUpload({ disabled = false, onError }) {
  const navigate = useNavigate();
  const inputRef = useRef(null);
  const [uploading, setUploading] = useState(false);

  const handleFileChange = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;

    if (onError) onError(null);
    setUploading(true);

    try {
      const formData = new FormData();
      formData.append("file", file);
      const doc = await api.post("/api/documents/import", formData);
      navigate(`/document/${doc.id}`);
    } catch (err) {
      if (onError) {
        onError(err.message || "Failed to import file.");
      }
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="file-upload-group">
      <input
        ref={inputRef}
        type="file"
        accept=".txt,.md,.docx"
        onChange={handleFileChange}
        style={{ display: "none" }}
      />
      <button
        type="button"
        className="btn-secondary"
        onClick={() => inputRef.current?.click()}
        disabled={disabled || uploading}
      >
        {uploading ? "Importing..." : "Import file"}
      </button>
      <span className="file-upload-hint">.txt, .md or .docx, max 1 MB</span>
    </div>
  );
}
