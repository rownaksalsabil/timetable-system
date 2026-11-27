import { useEffect, useState } from "react";
import { api, deleteWithConfirm } from "../api";
import { Card, Button, Field, TextInput, Table, Banner } from "./ui";

const empty = { subject_name: "", subject_code: "" };

export default function Subjects() {
  const [rows, setRows] = useState([]);
  const [form, setForm] = useState(empty);
  const [editingId, setEditingId] = useState(null);
  const [error, setError] = useState("");

  const load = () => api.listSubjects().then(setRows).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    try {
      if (editingId) await api.updateSubject(editingId, form);
      else await api.createSubject(form);
      setForm(empty); setEditingId(null); load();
    } catch (err) { setError(err.message); }
  };

  const deleteRow = async (row) => {
    try {
      if (await deleteWithConfirm(api.deleteSubject, row.subject_id, row.subject_name)) load();
    } catch (e) { setError(e.message); }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
      <div className="lg:col-span-2">
        <Card eyebrow={editingId ? "Editing" : "New entry"} title="Subject">
          {error && <Banner kind="warn">{error}</Banner>}
          <form onSubmit={submit}>
            <Field label="Subject name">
              <TextInput required value={form.subject_name} onChange={(e) => setForm({ ...form, subject_name: e.target.value })} />
            </Field>
            <Field label="Subject code (optional)">
              <TextInput value={form.subject_code} onChange={(e) => setForm({ ...form, subject_code: e.target.value })} />
            </Field>
            <div className="flex gap-2 mt-2">
              <Button type="submit">{editingId ? "Save changes" : "Add subject"}</Button>
              {editingId && <Button type="button" variant="ghost" onClick={() => { setEditingId(null); setForm(empty); }}>Cancel</Button>}
            </div>
          </form>
        </Card>
      </div>
      <div className="lg:col-span-3">
        <Card eyebrow={`${rows.length} on record`} title="Subjects">
          <Table
            keyField="subject_id"
            rows={rows}
            onEdit={(r) => { setEditingId(r.subject_id); setForm({ subject_name: r.subject_name, subject_code: r.subject_code || "" }); }}
            onDelete={deleteRow}
            columns={[
              { key: "subject_name", label: "Name" },
              { key: "subject_code", label: "Code", render: (r) => r.subject_code || "—" },
            ]}
          />
        </Card>
      </div>
    </div>
  );
}
