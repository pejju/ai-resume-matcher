import axios from "axios";

const TOKEN_KEY = "resume_matcher_token";

export const getToken = () => {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
};

export const setToken = (token) => {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* storage unavailable: token just won't persist */
  }
};

const api = axios.create({ baseURL: "/api" });

// Attach the JWT to every request.
api.interceptors.request.use((cfg) => {
  const token = getToken();
  if (token) cfg.headers.Authorization = `Bearer ${token}`;
  return cfg;
});

// If the token is rejected (expired/invalid), clear it and tell the app.
let onUnauthorized = () => {};
export const setUnauthorizedHandler = (fn) => (onUnauthorized = fn);
api.interceptors.response.use(
  (res) => res,
  (err) => {
    const url = err?.config?.url || "";
    if (err?.response?.status === 401 && !url.startsWith("/auth/login")) {
      setToken(null);
      onUnauthorized();
    }
    return Promise.reject(err);
  }
);

export const getHealth = () => api.get("/health").then((r) => r.data);

export const register = (email, password) => api.post("/auth/register", { email, password }).then((r) => r.data);

// OAuth2 password flow expects form fields, with the email sent as `username`.
export const login = (email, password) =>
  api
    .post("/auth/login", new URLSearchParams({ username: email, password }))
    .then((r) => r.data.access_token);

export const getMe = () => api.get("/auth/me").then((r) => r.data);

export const uploadResume = (file) => {
  const form = new FormData();
  form.append("file", file);
  return api.post("/resumes", form).then((r) => r.data);
};

export const createJob = (title, description) =>
  api.post("/jobs", { title, description }).then((r) => r.data);

export const runMatch = (resumeId, jobId) =>
  api.post("/match", { resume_id: resumeId, job_id: jobId }).then((r) => r.data);

// Turn an axios error into a readable message (FastAPI puts it in `detail`).
export const errorMessage = (err) => {
  const detail = err?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((d) => d.msg).join("; ");
  return err?.message || "Something went wrong";
};
