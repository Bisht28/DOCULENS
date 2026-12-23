import axios from "axios";

export const API_URL = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";

const http = axios.create({ baseURL: API_URL });

/** Turn any failed request into a message a person can read. */
export function errorMessage(error) {
  if (error?.response) {
    const detail = error.response.data?.detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) return detail.map((d) => d.msg).join("; ");
    return `Request failed (${error.response.status})`;
  }
  if (error?.request) {
    return `Cannot reach the API at ${API_URL}. Is the backend running?`;
  }
  return error?.message || "Something went wrong";
}

export const api = {
  listDocuments: () => http.get("/documents/").then((r) => r.data),
  getDocument: (id) => http.get(`/documents/${id}`).then((r) => r.data),
  deleteDocument: (id) => http.delete(`/documents/${id}`),
  downloadUrl: (id) => `${API_URL}/documents/${id}/download`,
  uploadDocument: (file) => {
    const form = new FormData();
    form.append("file", file);
    return http.post("/documents/upload", form).then((r) => r.data);
  },
  ask: (body) => http.post("/query/ask", body).then((r) => r.data),
  summary: () => http.get("/analytics/summary").then((r) => r.data),
};
