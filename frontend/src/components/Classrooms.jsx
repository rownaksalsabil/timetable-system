import { useEffect, useState } from "react";
import { api, deleteWithConfirm } from "../api";
import { Card, Button, Field, TextInput, Table, Banner } from "./ui";

const empty = { room_name: "", room_type: "", capacity: "" };

export default function Classrooms() {
  const [rows, setRows] = useState([]);
  const [form, setForm] = useState(empty);
  const [editingId, setEditingId] = useState(null);
  const [error, setError] = useState("");

  const load = () => api.listClassrooms().then(setRows).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    const payload = { ...form, capacity: form.capacity ? Number(form.capacity) : null };
    try {
      if (editingId) await api.updateClassroom(editingId, payload);
      else await api.createClassroom(payload);
      setForm(empty); setEditingId(null); load();
    } catch (err) { setError(err.message); }
  };

  const deleteRow = async (row) => {
    try {
      if (await deleteWithConfirm(api.deleteClassroom, row.room_id, row.room_name)) load();
    } catch (e) { setError(e.message); }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
      <div className="lg:col-span-2">
        <Card eyebrow={editingId ? "Editing" : "New entry"} title="Classroom / Lab">
          {error && <Banner kind="warn">{error}</Banner>}
          <form onSubmit={submit}>
            <Field label="Room name">
              <TextInput required value={form.room_name} onChange={(e) => setForm({ ...form, room_name: e.target.value })} />
            </Field>
            <Field label="Type (e.g. Lab, Classroom)">
              <TextInput value={form.room_type} onChange={(e) => setForm({ ...form, room_type: e.target.value })} />
            </Field>
            <Field label="Capacity (optional)">
              <TextInput type="number" min="0" value={form.capacity} onChange={(e) => setForm({ ...form, capacity: e.target.value })} />
            </Field>
            <div className="flex gap-2 mt-2">
              <Button type="submit">{editingId ? "Save changes" : "Add room"}</Button>
              {editingId && <Button type="button" variant="ghost" onClick={() => { setEditingId(null); setForm(empty); }}>Cancel</Button>}
            </div>
          </form>
        </Card>
      </div>
      <div className="lg:col-span-3">
        <Card eyebrow={`${rows.length} on record`} title="Rooms">
          <p className="text-xs text-[var(--color-ink-soft)] mb-3">Only add rooms that can't be double-booked (labs, the hall). Ordinary classrooms don't need to be here.</p>
          <Table
            keyField="room_id"
            rows={rows}
            onEdit={(r) => { setEditingId(r.room_id); setForm({ room_name: r.room_name, room_type: r.room_type || "", capacity: r.capacity ?? "" }); }}
            onDelete={deleteRow}
            columns={[
              { key: "room_name", label: "Name" },
              { key: "room_type", label: "Type", render: (r) => r.room_type || "—" },
              { key: "capacity", label: "Capacity", render: (r) => r.capacity ?? "—" },
            ]}
          />
        </Card>
      </div>
    </div>
  );
}
