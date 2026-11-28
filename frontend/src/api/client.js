const API_BASE = (import.meta.env.VITE_API_URL?.trim() || "https://colab-docs-editor.onrender.com").replace(/\/+$/, "");

export function getStoredUserId() {
  return localStorage.getItem("activeUserId") || "1";
}

async function request(path, options = {}) {
  const headers = {
    ...(options.headers || {}),
  };

  if (!(options.body instanceof FormData) && options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  const userId = getStoredUserId();
  if (userId) {
    headers["X-User-Id"] = String(userId);
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    let message = response.statusText || "Request failed";
    try {
      const data = await response.json();
      if (data?.detail) {
        message = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      }
    } catch {
      // ignore non-JSON error body
    }
    const err = new Error(message);
    err.status = response.status;
    throw err;
  }

  if (response.status === 204) {
    return null;
  }

  return response.json();
}

export const api = {
  get: (path) => request(path, { method: "GET" }),
  post: (path, body) =>
    request(path, {
      method: "POST",
      body: body instanceof FormData ? body : JSON.stringify(body),
    }),
  put: (path, body) =>
    request(path, {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  delete: (path) => request(path, { method: "DELETE" }),
  download: async (path) => {
    const headers = {};
    const userId = getStoredUserId();
    if (userId) {
      headers["X-User-Id"] = String(userId);
    }

    const response = await fetch(`${API_BASE}${path}`, {
      method: "GET",
      headers,
    });

    if (!response.ok) {
      let message = response.statusText || "Export failed";
      try {
        const data = await response.json();
        if (data?.detail) {
          message = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
        }
      } catch {
        // ignore non-JSON error body
      }
      const err = new Error(message);
      err.status = response.status;
      throw err;
    }

    const disposition = response.headers.get("Content-Disposition") || "";
    const match = disposition.match(/filename="([^"]+)"/);
    const filename = match ? match[1] : "document";
    const blob = await response.blob();
    return { blob, filename };
  },
};
