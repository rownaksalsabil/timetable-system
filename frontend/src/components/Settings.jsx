import { useEffect, useState } from "react";
import { api } from "../api";
import { hhmm } from "../lib";
import { Card, Button, Field, TextInput, Table, Banner, Checkbox, Pill } from "./ui";

const emptyPeriod = { period_id: "", period_label: "", start_time: "", end_time: "", is_break: false };

export default function Settings() {
  const [days, setDays] = useState([]);
  const [periods, setPeriods] = useState([]);
  const [form, setForm] = useState(emptyPeriod);
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState("");

  const load = () => {
    api.days().then(setDays).catch((e) => setError(e.message));
    api.periods().then(setPeriods).catch((e) => setError(e.message));
  };
  useEffect(() => { load(); }, []);

  const toggleDay = async (day, on) => {
    setError("");
    try {
      await api.updateDay(day.day_id, on);
      load();
    } catch (e) { setError(e.message); }
  };

  const nextId = () => Math.max(0, ...periods.map((p) => p.period_id)) + 1;

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    try {
      await api.savePeriod({
        period_id: Number(form.period_id || nextId()),
        period_label: form.period_label || null,
        start_time: form.start_time,
        end_time: form.end_time,
        is_break: form.is_break,
      });
      setForm(emptyPeriod); setEditing(false); load();
    } catch (err) { setError(err.message); }
  };

  const deletePeriod = async (p) => {
    if (!confirm(`Remove ${p.period_label || `period ${p.period_id}`}? The saved routine loses that period until you regenerate.`)) return;
    try { await api.deletePeriod(p.period_id); load(); } catch (e) { setError(e.message); }
  };

  const teaching = periods.filter((p) => !p.is_break);
  const schoolDays = days.filter((d) => d.is_school_day);

  return (
    <div className="space-y-6">
      {error && <Banner kind="warn">{error}</Banner>}
      <Card eyebrow="Calendar" title="School days">
        <p className="text-sm text-[var(--color-ink-soft)] mb-3">
          The routine is only built on the days ticked here. Part-time teachers' days never change this.
        </p>
        <div className="flex flex-wrap gap-5">
          {days.map((d) => (
            <Checkbox key={d.day_id} label={d.day_name} checked={d.is_school_day} onChange={(on) => toggleDay(d, on)} />
          ))}
        </div>
        <div className="text-xs font-mono text-[var(--color-ink-soft)] mt-3">
          {schoolDays.length} school day(s) × {teaching.length} teaching period(s) = {schoolDays.length * teaching.length} slots a week for a full-length class
        </div>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        <div className="lg:col-span-2">
          <Card eyebrow={editing ? "Editing" : "New entry"} title="Period">
            <form onSubmit={submit}>
              <Field label="Label (e.g. Period 1, Tiffin)">
                <TextInput value={form.period_label} onChange={(e) => setForm({ ...form, period_label: e.target.value })} />
              </Field>
              <div className="grid grid-cols-2 gap-3">
                <Field label="Starts">
                  <TextInput type="time" required value={form.start_time} onChange={(e) => setForm({ ...form, start_time: e.target.value })} />
                </Field>
                <Field label="Ends">
                  <TextInput type="time" required value={form.end_time} onChange={(e) => setForm({ ...form, end_time: e.target.value })} />
                </Field>
              </div>
              <div className="mb-3">
                <Checkbox label="This is a break (no teaching)" checked={form.is_break} onChange={(v) => setForm({ ...form, is_break: v })} />
              </div>
              <div className="flex gap-2 mt-2">
                <Button type="submit">{editing ? "Save changes" : "Add period"}</Button>
                {editing && <Button type="button" variant="ghost" onClick={() => { setEditing(false); setForm(emptyPeriod); }}>Cancel</Button>}
              </div>
            </form>
          </Card>
        </div>
        <div className="lg:col-span-3">
          <Card eyebrow="Daily bell schedule" title="Periods">
            <p className="text-xs text-[var(--color-ink-soft)] mb-3">
              Same bells every school day. A class with fewer periods per day (e.g. Play group with 4) uses the first ones.
            </p>
            <Table
              keyField="period_id"
              rows={periods}
              onEdit={(p) => {
                setEditing(true);
                setForm({ period_id: p.period_id, period_label: p.period_label || "", start_time: hhmm(p.start_time), end_time: hhmm(p.end_time), is_break: p.is_break });
              }}
              onDelete={deletePeriod}
              columns={[
                { key: "period_label", label: "Label", render: (p) => p.period_label || `#${p.period_id}` },
                { key: "time", label: "Time", render: (p) => `${hhmm(p.start_time)} – ${hhmm(p.end_time)}` },
                { key: "is_break", label: "Type", render: (p) => (p.is_break ? <Pill>break</Pill> : <Pill kind="ok">teaching</Pill>) },
              ]}
            />
          </Card>
        </div>
      </div>
    </div>
  );
}
