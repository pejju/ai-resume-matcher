import axios from "axios";

const api = axios.create({ baseURL: "/api" });

export const getHealth = () => api.get("/health").then((r) => r.data);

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
