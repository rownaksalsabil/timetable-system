import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import { sortClasses, classLabel } from "../lib";
import { Card, Button, Field, Select, Table, TextInput, Banner, Pill } from "./ui";

const empty = { class_id: "", subject_id: "", teacher_id: "", periods_per_week: 1, max_per_day: "", preferred_room_id: "" };

const VIEWS = [
  { key: "assignments", label: "Assignments" },
  { key: "teachers", label: "Teacher loads" },
  { key: "classes", label: "Class loads" },
];

export default function Requirements() {
  const [overview, setOverview] = useState({ assignments: [], teachers: [], classes: [], school_days: 0 });
  const [classes, setClasses] = useState([]);
  const [subjects, setSubjects] = useState([]);
  const [teachers, setTeachers] = useState([]);
  const [rooms, setRooms] = useState([]);
  const [form, setForm] = useState(empty);
  const [editingId, setEditingId] = useState(null);
  const [error, setError] = useState("");
  const [view, setView] = useState("assignments");
  const [f, setF] = useState({ class_id: "", teacher_id: "", subject_id: "", text: "" });

  const loadAll = () => {
    setError("");
    api.overview().then(setOverview).catch((e) => setError(e.message));
    api.listClasses().then((c) => setClasses(sortClasses(c))).catch((e) => setError(e.message));
    api.listSubjects().then(setSubjects).catch((e) => setError(e.message));
    api.listTeachers().then(setTeachers).catch((e) => setError(e.message));
    api.listClassrooms().then(setRooms).catch((e) => setError(e.message));
  };
  useEffect(() => { loadAll(); }, []);

  const rows = useMemo(() => {
    const text = f.text.trim().toLowerCase();
    return overview.assignments.filter((r) =>
      (!f.class_id || r.class_id === Number(f.class_id)) &&
      (!f.teacher_id || r.teacher_id === Number(f.teacher_id)) &&
      (!f.subject_id || r.subject_id === Number(f.subject_id)) &&
      (!text || `${r.class_name} ${r.subject_name} ${r.teacher_name}`.toLowerCase().includes(text)));
  }, [overview, f]);

  const teacherSummary = f.teacher_id && overview.teachers.find((t) => t.teacher_id === Number(f.teacher_id));
  const classSummary = f.class_id && overview.classes.find((c) => c.class_id === Number(f.class_id));

  const startNew = () => {
    setEditingId(null);
    setForm({ ...empty, class_id: f.class_id, teacher_id: f.teacher_id, subject_id: f.subject_id });
  };

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    const payload = {
      class_id: Number(form.class_id),
      subject_id: Number(form.subject_id),
      teacher_id: Number(form.teacher_id),
      periods_per_week: Number(form.periods_per_week),
      max_per_day: form.max_per_day === "" ? null : Number(form.max_per_day),
      preferred_room_id: form.preferred_room_id ? Number(form.preferred_room_id) : null,
    };
    try {
      if (editingId) await api.updateRequirement(editingId, payload);
      else await api.createRequirement(payload);
      setEditingId(null);
      setForm({ ...empty, class_id: f.class_id, teacher_id: f.teacher_id, subject_id: f.subject_id });
      loadAll();
    } catch (err) { setError(err.message); }
  };

  const editRow = (r) => {
    setEditingId(r.requirement_id);
    setForm({
      class_id: r.class_id, subject_id: r.subject_id, teacher_id: r.teacher_id,
      periods_per_week: r.periods_per_week, max_per_day: r.max_per_day ?? "",
      preferred_room_id: r.preferred_room_id || "",
    });
  };

  const deleteRow = async (r) => {
    if (!confirm(`Remove ${r.class_name} ${r.subject_name} (${r.teacher_name})?`)) return;
    try {
      await api.deleteRequirement(r.requirement_id);
      if (editingId === r.requirement_id) { setEditingId(null); setForm(empty); }
      loadAll();
    } catch (e) { setError(e.message); }
  };

  const showTeacher = (id) => { setF({ class_id: "", subject_id: "", text: "", teacher_id: String(id) }); setView("assignments"); };
  const showClass = (id) => { setF({ teacher_id: "", subject_id: "", text: "", class_id: String(id) }); setView("assignments"); };

  const total = rows.reduce((n, r) => n + r.periods_per_week, 0);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
      <div className="lg:col-span-2">
        <Card eyebrow={editingId ? "Editing" : "New entry"} title="Assignment">
          {error && <Banner kind="warn">{error}</Banner>}
          <p className="text-xs text-[var(--color-ink-soft)] mb-3">
            One teacher teaching one subject to one class. To change a class's teacher for a new term,
            edit the row and pick the new teacher, then regenerate.
          </p>
          <form onSubmit={submit}>
            <Field label="Class">
              <Select required value={form.class_id} onChange={(e) => setForm({ ...form, class_id: e.target.value })}>
                <option value="">Select class…</option>
                {classes.map((c) => <option key={c.class_id} value={c.class_id}>{classLabel(c)}</option>)}
              </Select>
            </Field>
            <Field label="Subject">
              <Select required value={form.subject_id} onChange={(e) => setForm({ ...form, subject_id: e.target.value })}>
                <option value="">Select subject…</option>
                {subjects.map((s) => <option key={s.subject_id} value={s.subject_id}>{s.subject_name}</option>)}
              </Select>
            </Field>
            <Field label="Teacher">
              <Select required value={form.teacher_id} onChange={(e) => setForm({ ...form, teacher_id: e.target.value })}>
                <option value="">Select teacher…</option>
                {teachers.map((t) => (
                  <option key={t.teacher_id} value={t.teacher_id}>{t.name}{t.is_active ? "" : " (inactive)"}</option>
                ))}
              </Select>
            </Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Periods per week">
                <TextInput type="number" min="1" required value={form.periods_per_week}
                  onChange={(e) => setForm({ ...form, periods_per_week: e.target.value })} />
              </Field>
              <Field label="Max per day (blank = spread)">
                <TextInput type="number" min="1" value={form.max_per_day}
                  onChange={(e) => setForm({ ...form, max_per_day: e.target.value })} />
              </Field>
            </div>
            <Field label="Room (only labs etc.)">
              <Select value={form.preferred_room_id} onChange={(e) => setForm({ ...form, preferred_room_id: e.target.value })}>
                <option value="">No specific room</option>
                {rooms.map((r) => <option key={r.room_id} value={r.room_id}>{r.room_name}</option>)}
              </Select>
            </Field>
            <div className="flex gap-2 mt-2">
              <Button type="submit">{editingId ? "Save changes" : "Add assignment"}</Button>
              {editingId && <Button type="button" variant="ghost" onClick={startNew}>Cancel</Button>}
            </div>
          </form>
        </Card>
      </div>

      <div className="lg:col-span-3 space-y-4">
        <Card eyebrow={`${overview.assignments.length} assignments · ${overview.teachers.length} teachers · ${overview.classes.length} classes`}
          title="Who teaches what"
          actions={
            <div className="flex gap-1">
              {VIEWS.map((v) => (
                <Button key={v.key} variant={view === v.key ? "primary" : "ghost"} onClick={() => setView(v.key)}>{v.label}</Button>
              ))}
            </div>
          }>

          {view === "assignments" && (
            <>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-2 mb-3">
                <Select value={f.class_id} onChange={(e) => setF({ ...f, class_id: e.target.value })}>
                  <option value="">All classes</option>
                  {classes.map((c) => <option key={c.class_id} value={c.class_id}>{classLabel(c)}</option>)}
                </Select>
                <Select value={f.teacher_id} onChange={(e) => setF({ ...f, teacher_id: e.target.value })}>
                  <option value="">All teachers</option>
                  {teachers.map((t) => <option key={t.teacher_id} value={t.teacher_id}>{t.name}</option>)}
                </Select>
                <Select value={f.subject_id} onChange={(e) => setF({ ...f, subject_id: e.target.value })}>
                  <option value="">All subjects</option>
                  {subjects.map((s) => <option key={s.subject_id} value={s.subject_id}>{s.subject_name}</option>)}
                </Select>
                <TextInput placeholder="Search…" value={f.text} onChange={(e) => setF({ ...f, text: e.target.value })} />
              </div>

              {teacherSummary && (
                <Banner kind={teacherSummary.overloaded ? "warn" : "info"}>
                  <b>{teacherSummary.name}</b> ({teacherSummary.employment_type}{teacherSummary.is_active ? "" : ", inactive"}):
                  {" "}{teacherSummary.assigned} periods/week
                  {teacherSummary.max_classes_per_week ? ` of max ${teacherSummary.max_classes_per_week}` : ""}
                  {" · "}free for {teacherSummary.available_slots} · {teacherSummary.hours}
                  {teacherSummary.overloaded && " · OVERLOADED"}
                </Banner>
              )}
              {classSummary && (
                <Banner kind={classSummary.overloaded ? "warn" : "info"}>
                  <b>{classSummary.class_name}</b>: {classSummary.assigned} of {classSummary.capacity} periods/week filled
                  {" "}({overview.school_days} days × {classSummary.periods_per_day})
                  {classSummary.overloaded && " · MORE THAN FITS"}
                </Banner>
              )}

              <Table
                keyField="requirement_id"
                rows={rows}
                onEdit={editRow}
                onDelete={deleteRow}
                columns={[
                  { key: "class_name", label: "Class", render: (r) => (
                    <button className="underline decoration-dotted" onClick={() => showClass(r.class_id)}>{r.class_name}</button>) },
                  { key: "subject_name", label: "Subject" },
                  { key: "teacher_name", label: "Teacher", render: (r) => (
                    <button className={`underline decoration-dotted ${r.teacher_active ? "" : "line-through text-[var(--color-accent)]"}`}
                      onClick={() => showTeacher(r.teacher_id)}>{r.teacher_name}</button>) },
                  { key: "periods_per_week", label: "/wk" },
                  { key: "max_per_day", label: "Max/day", render: (r) => r.max_per_day ?? "auto" },
                  { key: "room_name", label: "Room", render: (r) => r.room_name || "—" },
                ]}
              />
              <div className="text-xs font-mono text-[var(--color-ink-soft)] mt-2">
                {rows.length} row(s) · {total} periods/week
              </div>
            </>
          )}

          {view === "teachers" && (
            <Table
              keyField="teacher_id"
              rows={overview.teachers}
              columns={[
                { key: "name", label: "Teacher", render: (t) => (
                  <button className="underline decoration-dotted text-left" onClick={() => showTeacher(t.teacher_id)}>{t.name}</button>) },
                { key: "employment_type", label: "Type", render: (t) => t.employment_type.replace("-Time", "") },
                { key: "assigned", label: "Periods/wk", render: (t) => `${t.assigned}${t.max_classes_per_week ? ` / ${t.max_classes_per_week}` : ""}` },
                { key: "available_slots", label: "Free for" },
                { key: "hours", label: "In school", render: (t) => <span className="text-xs">{t.hours}</span> },
                { key: "state", label: "", render: (t) =>
                  !t.is_active ? <Pill>inactive</Pill> : t.overloaded ? <Pill kind="warn">overloaded</Pill>
                    : t.assigned === 0 ? <Pill>no classes</Pill> : <Pill kind="ok">ok</Pill> },
              ]}
            />
          )}

          {view === "classes" && (
            <Table
              keyField="class_id"
              rows={overview.classes}
              columns={[
                { key: "class_name", label: "Class", render: (c) => (
                  <button className="underline decoration-dotted" onClick={() => showClass(c.class_id)}>{c.class_name}</button>) },
                { key: "periods_per_day", label: "Periods/day" },
                { key: "assigned", label: "Filled", render: (c) => `${c.assigned} / ${c.capacity}` },
                { key: "state", label: "", render: (c) =>
                  c.overloaded ? <Pill kind="warn">too many</Pill>
                    : c.assigned < c.capacity ? <Pill>{c.capacity - c.assigned} free</Pill> : <Pill kind="ok">full</Pill> },
              ]}
            />
          )}
        </Card>
      </div>
    </div>
  );
}
