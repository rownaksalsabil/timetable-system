import { useEffect, useMemo, useState } from "react";
import { api, deleteWithConfirm } from "../api";
import { DAY_SHORT, hhmm, schoolHours } from "../lib";
import { Card, Button, Field, TextInput, Select, Table, Banner, Checkbox, Pill } from "./ui";

const baseForm = {
  name: "", designation: "", employment_type: "Full-Time", is_active: true,
  max_classes_per_day: "", max_classes_per_week: "",
};

/** One row per school day: { on, start, end } */
function fullWeek(schoolDays, hours) {
  return Object.fromEntries(schoolDays.map((d) => [d.day_id, { on: true, start: hours.start, end: hours.end }]));
}

export default function Teachers() {
  const [teachers, setTeachers] = useState([]);
  const [days, setDays] = useState([]);
  const [periods, setPeriods] = useState([]);
  const [form, setForm] = useState(baseForm);
  const [week, setWeek] = useState({});
  const [editingId, setEditingId] = useState(null);
  const [error, setError] = useState("");
  const [filter, setFilter] = useState("");

  const schoolDays = useMemo(() => days.filter((d) => d.is_school_day), [days]);
  const hours = useMemo(() => schoolHours(periods), [periods]);

  const load = () => api.listTeachers().then(setTeachers).catch((e) => setError(e.message));
  useEffect(() => {
    load();
    api.days().then(setDays).catch((e) => setError(e.message));
    api.periods().then(setPeriods).catch((e) => setError(e.message));
  }, []);

  // fresh form gets a full week once settings have loaded
  useEffect(() => {
    if (!editingId) setWeek(fullWeek(schoolDays, hours));
  }, [schoolDays, hours, editingId]);

  const reset = () => { setEditingId(null); setForm(baseForm); setWeek(fullWeek(schoolDays, hours)); };

  const setDay = (dayId, patch) => setWeek((w) => ({ ...w, [dayId]: { ...w[dayId], ...patch } }));

  const setEmployment = (type) => {
    setForm((f) => ({ ...f, employment_type: type }));
    // a new part-timer starts with no days ticked; a new full-timer with all
    if (!editingId) {
      setWeek(type === "Part-Time"
        ? Object.fromEntries(schoolDays.map((d) => [d.day_id, { on: false, start: hours.start, end: hours.end }]))
        : fullWeek(schoolDays, hours));
    }
  };

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    const onDays = schoolDays.filter((d) => week[d.day_id]?.on);
    if (!onDays.length) { setError("Tick at least one day this teacher comes in."); return; }
    for (const d of onDays) {
      const w = week[d.day_id];
      if (!w.start || !w.end || w.end <= w.start) { setError(`${d.day_name}: 'until' must be after 'from'.`); return; }
    }
    const everyDayFull = onDays.length === schoolDays.length &&
      onDays.every((d) => week[d.day_id].start <= hours.start && week[d.day_id].end >= hours.end);
    const payload = {
      name: form.name,
      designation: form.designation || null,
      employment_type: form.employment_type,
      is_active: form.is_active,
      max_classes_per_day: form.max_classes_per_day === "" ? null : Number(form.max_classes_per_day),
      max_classes_per_week: form.max_classes_per_week === "" ? null : Number(form.max_classes_per_week),
      // empty list = available all day every school day (keeps working if school days change)
      availability: everyDayFull ? [] : onDays.map((d) => ({
        day_id: d.day_id, start_time: week[d.day_id].start, end_time: week[d.day_id].end,
      })),
    };
    try {
      if (editingId) await api.updateTeacher(editingId, payload);
      else await api.createTeacher(payload);
      reset();
      load();
    } catch (err) {
      setError(err.message);
    }
  };

  const editRow = (row) => {
    setEditingId(row.teacher_id);
    setForm({
      name: row.name, designation: row.designation || "", employment_type: row.employment_type,
      is_active: row.is_active,
      max_classes_per_day: row.max_classes_per_day ?? "", max_classes_per_week: row.max_classes_per_week ?? "",
    });
    if (!row.availability.length) {
      setWeek(fullWeek(schoolDays, hours));
    } else {
      const byDay = Object.fromEntries(row.availability.map((a) => [a.day_id, a]));
      setWeek(Object.fromEntries(schoolDays.map((d) => {
        const a = byDay[d.day_id];
        return [d.day_id, a
          ? { on: true, start: hhmm(a.start_time), end: hhmm(a.end_time) }
          : { on: false, start: hours.start, end: hours.end }];
      })));
    }
  };

  const deleteRow = async (row) => {
    try {
      if (await deleteWithConfirm(api.deleteTeacher, row.teacher_id, row.name)) {
        if (editingId === row.teacher_id) reset();
        load();
      }
    } catch (e) { setError(e.message); }
  };

  const hoursText = (t) => {
    if (!t.availability.length) return "All day, every day";
    const byDay = Object.fromEntries(t.availability.map((a) => [a.day_id, a]));
    const parts = schoolDays.map((d) => {
      const a = byDay[d.day_id];
      if (!a) return `${DAY_SHORT[d.day_id]} off`;
      const s = hhmm(a.start_time), e = hhmm(a.end_time);
      if (s <= hours.start && e >= hours.end) return null;
      if (s <= hours.start) return `${DAY_SHORT[d.day_id]} until ${e}`;
      if (e >= hours.end) return `${DAY_SHORT[d.day_id]} from ${s}`;
      return `${DAY_SHORT[d.day_id]} ${s}–${e}`;
    }).filter(Boolean);
    return parts.length ? parts.join(", ") : "All day, every day";
  };

  const shown = teachers.filter((t) => t.name.toLowerCase().includes(filter.toLowerCase()));

  return (
    <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
      <div className="lg:col-span-2">
        <Card eyebrow={editingId ? "Editing" : "New entry"} title="Teacher">
          {error && <Banner kind="warn">{error}</Banner>}
          <form onSubmit={submit}>
            <Field label="Name">
              <TextInput required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            </Field>
            <Field label="Designation">
              <TextInput value={form.designation} onChange={(e) => setForm({ ...form, designation: e.target.value })} />
            </Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Employment type">
                <Select value={form.employment_type} onChange={(e) => setEmployment(e.target.value)}>
                  <option>Full-Time</option>
                  <option>Part-Time</option>
                </Select>
              </Field>
              <div className="pt-6">
                <Checkbox label="Active this term" checked={form.is_active}
                  onChange={(v) => setForm({ ...form, is_active: v })} />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Max classes / day">
                <TextInput type="number" min="0" value={form.max_classes_per_day}
                  onChange={(e) => setForm({ ...form, max_classes_per_day: e.target.value })} />
              </Field>
              <Field label="Max classes / week">
                <TextInput type="number" min="0" value={form.max_classes_per_week}
                  onChange={(e) => setForm({ ...form, max_classes_per_week: e.target.value })} />
              </Field>
            </div>

            <div className="mb-3">
              <span className="block text-xs uppercase tracking-wide text-[var(--color-ink-soft)] font-mono mb-1">
                When they're in school (school day {hours.start}–{hours.end})
              </span>
              <div className="border border-[var(--color-rule)] divide-y divide-[var(--color-paper-line)]">
                {schoolDays.map((d) => {
                  const w = week[d.day_id] || { on: false, start: hours.start, end: hours.end };
                  return (
                    <div key={d.day_id} className="flex items-center gap-2 px-2 py-1.5">
                      <div className="w-20"><Checkbox label={DAY_SHORT[d.day_id]} checked={w.on} onChange={(on) => setDay(d.day_id, { on })} /></div>
                      <input type="time" value={w.start} disabled={!w.on} onChange={(e) => setDay(d.day_id, { start: e.target.value })}
                        className="border border-[var(--color-rule)] px-1.5 py-0.5 text-sm disabled:opacity-40" />
                      <span className="text-xs text-[var(--color-ink-soft)]">to</span>
                      <input type="time" value={w.end} disabled={!w.on} onChange={(e) => setDay(d.day_id, { end: e.target.value })}
                        className="border border-[var(--color-rule)] px-1.5 py-0.5 text-sm disabled:opacity-40" />
                      {w.on && (w.start > hours.start || w.end < hours.end) && <Pill kind="warn">partial</Pill>}
                    </div>
                  );
                })}
                {!schoolDays.length && <div className="p-2 text-xs italic">No school days set. See Settings.</div>}
              </div>
              <div className="text-[11px] text-[var(--color-ink-soft)] mt-1">
                Untick days they don't come; change times for days they arrive late or leave early.
              </div>
            </div>

            <div className="flex gap-2 mt-2">
              <Button type="submit">{editingId ? "Save changes" : "Add teacher"}</Button>
              {editingId && <Button type="button" variant="ghost" onClick={reset}>Cancel</Button>}
            </div>
          </form>
        </Card>
      </div>

      <div className="lg:col-span-3">
        <Card eyebrow={`${teachers.length} on record`} title="Teachers"
          actions={<TextInput placeholder="Search name…" value={filter} onChange={(e) => setFilter(e.target.value)} className="!w-44" />}>
          <Table
            keyField="teacher_id"
            rows={shown}
            onEdit={editRow}
            onDelete={deleteRow}
            columns={[
              { key: "name", label: "Name", render: (r) => (
                <span className={r.is_active ? "" : "line-through text-[var(--color-ink-soft)]"}>{r.name}</span>) },
              { key: "employment_type", label: "Type", render: (r) => r.employment_type.replace("-Time", "") },
              { key: "max", label: "Max/wk", render: (r) => r.max_classes_per_week ?? "—" },
              { key: "availability", label: "In school", render: hoursText },
            ]}
          />
        </Card>
      </div>
    </div>
  );
}
