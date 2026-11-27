const BASE = import.meta.env.VITE_API_BASE || "http://localhost:8000";

function readableDetail(detail, fallback) {
  if (!detail) return fallback;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    // FastAPI validation errors: [{loc: [...], msg: "..."}]
    return detail
      .map((d) => {
        const field = (d.loc || []).filter((x) => x !== "body").join(".");
        return field ? `${field}: ${d.msg}` : d.msg;
      })
      .join("; ");
  }
  if (detail.message) return detail.message;
  return JSON.stringify(detail);
}

async function request(path, options = {}) {
  let res;
  try {
    res = await fetch(`${BASE}${path}`, {
      headers: options.body instanceof FormData ? {} : { "Content-Type": "application/json" },
      ...options,
    });
  } catch {
    throw new Error(`Can't reach the server at ${BASE}. Is the backend running?`);
  }
  if (!res.ok) {
    let detail = null;
    try {
      detail = (await res.json()).detail;
    } catch {
      /* ignore parse errors */
    }
    const err = new Error(readableDetail(detail, res.statusText));
    err.status = res.status;
    err.detail = detail;
    throw err;
  }
  if (res.status === 204) return null;
  const contentType = res.headers.get("content-type") || "";
  if (contentType.includes("application/json")) return res.json();
  return res.blob();
}

const json = (method, body) => ({ method, body: JSON.stringify(body) });
const del = (path, force) => request(`${path}${force ? "?force=true" : ""}`, { method: "DELETE" });

export const api = {
  // settings
  days: () => request("/api/days"),
  updateDay: (id, isSchoolDay) => request(`/api/days/${id}`, json("PUT", { is_school_day: isSchoolDay })),
  periods: () => request("/api/periods"),
  savePeriod: (period) => request("/api/periods", json("POST", period)),
  deletePeriod: (id) => request(`/api/periods/${id}`, { method: "DELETE" }),
  status: () => request("/api/status"),

  // teachers
  listTeachers: () => request("/api/teachers/"),
  createTeacher: (t) => request("/api/teachers/", json("POST", t)),
  updateTeacher: (id, t) => request(`/api/teachers/${id}`, json("PUT", t)),
  deleteTeacher: (id, force) => del(`/api/teachers/${id}`, force),

  // subjects
  listSubjects: () => request("/api/subjects/"),
  createSubject: (s) => request("/api/subjects/", json("POST", s)),
  updateSubject: (id, s) => request(`/api/subjects/${id}`, json("PUT", s)),
  deleteSubject: (id, force) => del(`/api/subjects/${id}`, force),

  // classrooms
  listClassrooms: () => request("/api/classrooms/"),
  createClassroom: (r) => request("/api/classrooms/", json("POST", r)),
  updateClassroom: (id, r) => request(`/api/classrooms/${id}`, json("PUT", r)),
  deleteClassroom: (id, force) => del(`/api/classrooms/${id}`, force),

  // classes
  listClasses: () => request("/api/classes/"),
  createClass: (c) => request("/api/classes/", json("POST", c)),
  updateClass: (id, c) => request(`/api/classes/${id}`, json("PUT", c)),
  deleteClass: (id, force) => del(`/api/classes/${id}`, force),

  // requirements ("who teaches what")
  listRequirements: () => request("/api/requirements/"),
  createRequirement: (r) => request("/api/requirements/", json("POST", r)),
  updateRequirement: (id, r) => request(`/api/requirements/${id}`, json("PUT", r)),
  deleteRequirement: (id) => request(`/api/requirements/${id}`, { method: "DELETE" }),
  overview: () => request("/api/overview/"),

  // excel import / export
  downloadTemplate: (entity) => request(`/api/import/template/${entity}`),
  downloadCurrent: (entity) => request(`/api/import/export/${entity}`),
  importFile: (entity, file, { replace = false } = {}) => {
    const form = new FormData();
    form.append("file", file);
    return request(`/api/import/${entity}${replace ? "?replace=true" : ""}`, { method: "POST", body: form });
  },

  // generation
  checkData: () => request("/api/generate/check"),
  generateRoutine: () => request("/api/generate/", { method: "POST" }),

  // routine views
  teacherRoutine: (id) => request(`/api/routine/teacher/${id}`),
  classRoutine: (id) => request(`/api/routine/class/${id}`),
  roomRoutine: (id) => request(`/api/routine/room/${id}`),
  allRoutine: () => request("/api/routine/all"),

  exportUrl: (scope, fmt, id) =>
    `${BASE}/api/routine/export?scope=${scope}&fmt=${fmt}${id ? `&id=${id}` : ""}`,
};

/**
 * Delete something; if it's still in use, the server says how and we ask the
 * admin whether to delete the dependent assignments too.
 * Returns true if deleted.
 */
export async function deleteWithConfirm(deleteFn, id, label) {
  if (!confirm(`Remove ${label}?`)) return false;
  try {
    await deleteFn(id);
    return true;
  } catch (err) {
    if (err.status === 409 && err.detail?.needs_force) {
      if (!confirm(err.detail.message)) return false;
      await deleteFn(id, true);
      return true;
    }
    throw err;
  }
}

export function downloadBlob(blob, filename) {
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.URL.revokeObjectURL(url);
}
