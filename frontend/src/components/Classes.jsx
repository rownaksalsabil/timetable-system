import { useEffect, useState } from "react";
import { api, deleteWithConfirm } from "../api";
import { sortClasses } from "../lib";
import { Card, Button, Field, TextInput, Table, Banner } from "./ui";

const empty = { standard: "", section: "", periods_per_day: 7 };

export default function Classes() {
  const [rows, setRows] = useState([]);
  const [form, setForm] = useState(empty);
  const [editingId, setEditingId] = useState(null);
  const [error, setError] = useState("");

  const load = () => api.listClasses().then((r) => setRows(sortClasses(r))).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    const payload = { ...form, periods_per_day: Number(form.periods_per_day) };
    try {
      if (editingId) await api.updateClass(editingId, payload);
      else await api.createClass(payload);
      setForm(empty); setEditingId(null); load();
    } catch (err) { setError(err.message); }
  };

  const deleteRow = async (row) => {
    try {
      if (await deleteWithConfirm(api.deleteClass, row.class_id, `${row.standard}-${row.section}`)) load();
    } catch (e) { setError(e.message); }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
      <div className="lg:col-span-2">
        <Card eyebrow={editingId ? "Editing" : "New entry"} title="Class">
          {error && <Banner kind="warn">{error}</Banner>}
          <form onSubmit={submit}>
            <Field label="Standard (Play, Nursery, KG, I … X)">
              <TextInput required value={form.standard} onChange={(e) => setForm({ ...form, standard: e.target.value })} />
            </Field>
            <Field label="Section (A if only one)">
              <TextInput required value={form.section} onChange={(e) => setForm({ ...form, section: e.target.value })} />
            </Field>
            <Field label="Teaching periods per day (uses the first N)">
              <TextInput type="number" min="1" value={form.periods_per_day} onChange={(e) => setForm({ ...form, periods_per_day: e.target.value })} />
            </Field>
            <div className="flex gap-2 mt-2">
              <Button type="submit">{editingId ? "Save changes" : "Add class"}</Button>
              {editingId && <Button type="button" variant="ghost" onClick={() => { setEditingId(null); setForm(empty); }}>Cancel</Button>}
            </div>
          </form>
        </Card>
      </div>
      <div className="lg:col-span-3">
        <Card eyebrow={`${rows.length} on record`} title="Classes">
          <Table
            keyField="class_id"
            rows={rows}
            onEdit={(r) => { setEditingId(r.class_id); setForm({ standard: r.standard, section: r.section, periods_per_day: r.periods_per_day }); }}
            onDelete={deleteRow}
            columns={[
              { key: "name", label: "Class", render: (r) => `${r.standard}-${r.section}` },
              { key: "periods_per_day", label: "Periods/day" },
            ]}
          />
        </Card>
      </div>
    </div>
  );
}
