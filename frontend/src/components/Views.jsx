import { useEffect, useMemo, useState } from "react";
import { api, downloadBlob } from "../api";
import { sortClasses, compareClassNames, hhmm } from "../lib";
import { Card, Select, Button, Banner } from "./ui";

const SCOPES = [
  { key: "class", label: "Student / Class view" },
  { key: "teacher", label: "Teacher view" },
  { key: "room", label: "Room view" },
  { key: "all", label: "Full school (admin)" },
];

function cellText(entry, scope) {
  if (scope === "teacher") return `${entry.class_name}\n${entry.subject_name}`;
  if (scope === "room") return `${entry.class_name} · ${entry.subject_name}\n${entry.teacher_name}`;
  return `${entry.subject_name}\n${entry.teacher_name}`;
}

function Grid({ entries, days, periods, scope }) {
  const grid = useMemo(() => {
    const g = {};
    for (const e of entries) {
      g[e.day_name] ||= {};
      g[e.day_name][e.period_id] = e;
    }
    return g;
  }, [entries]);

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-xs border-collapse font-mono">
        <thead>
          <tr>
            <th className="text-left p-2 border border-[var(--color-rule)] bg-[var(--color-ink)] text-white">Day</th>
            {periods.map((p) => (
              <th key={p.period_id} className="p-2 border border-[var(--color-rule)] bg-[var(--color-ink)] text-white whitespace-nowrap">
                {p.period_label}<br />{hhmm(p.start_time)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {days.map((d) => (
            <tr key={d.day_id}>
              <td className="p-2 border border-[var(--color-rule)] font-semibold bg-white">{d.day_name}</td>
              {periods.map((p) => {
                const e = grid[d.day_name]?.[p.period_id];
                return (
                  <td key={p.period_id} className="p-2 border border-[var(--color-rule)] bg-white whitespace-pre-line text-center">
                    {e ? cellText(e, scope) : "—"}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function Views() {
  const [scope, setScope] = useState("class");
  const [classes, setClasses] = useState([]);
  const [teachers, setTeachers] = useState([]);
  const [rooms, setRooms] = useState([]);
  const [selectedId, setSelectedId] = useState("");
  const [days, setDays] = useState([]);
  const [periods, setPeriods] = useState([]);
  const [entries, setEntries] = useState([]);
  const [assignments, setAssignments] = useState([]);
  const [status, setStatus] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const fail = (e) => setError(e.message);
    api.days().then((ds) => setDays(ds.filter((d) => d.is_school_day))).catch(fail);
    api.periods().then((ps) => setPeriods(ps.filter((p) => !p.is_break))).catch(fail);
    api.listClasses().then((cs) => setClasses(sortClasses(cs))).catch(fail);
    api.listTeachers().then(setTeachers).catch(fail);
    api.listClassrooms().then(setRooms).catch(fail);
    api.overview().then((o) => setAssignments(o.assignments)).catch(fail);
    api.status().then(setStatus).catch(() => {});
  }, []);

  useEffect(() => { setSelectedId(""); setEntries([]); }, [scope]);

  useEffect(() => {
    const fail = (e) => setError(e.message);
    if (scope === "all") { api.allRoutine().then((r) => setEntries(r.entries)).catch(fail); return; }
    if (!selectedId) { setEntries([]); return; }
    const fn = { class: api.classRoutine, teacher: api.teacherRoutine, room: api.roomRoutine }[scope];
    fn(selectedId).then((r) => setEntries(r.entries)).catch(fail);
  }, [scope, selectedId]);

  const optionsFor = { class: classes, teacher: teachers, room: rooms }[scope] || [];
  const optionLabel = (o) =>
    scope === "class" ? `${o.standard}-${o.section}` : scope === "teacher" ? o.name : o.room_name;
  const optionValue = (o) =>
    scope === "class" ? o.class_id : scope === "teacher" ? o.teacher_id : o.room_id;

  const exportFile = async (fmt) => {
    setError("");
    try {
      const res = await fetch(api.exportUrl(scope, fmt, scope === "all" ? null : selectedId));
      if (!res.ok) throw new Error(`Export failed (${res.status})`);
      downloadBlob(await res.blob(), `${scope}_routine.${fmt}`);
    } catch (e) { setError(e.message); }
  };

  // "Teacher C teaches …" / "VI-A is taught by …" above the grid
  const taught = assignments.filter((a) =>
    (scope === "teacher" && a.teacher_id === Number(selectedId)) ||
    (scope === "class" && a.class_id === Number(selectedId)));
  const placed = (a) => entries.filter((e) =>
    e.class_id === a.class_id && e.subject_id === a.subject_id && e.teacher_id === a.teacher_id).length;

  return (
    <Card eyebrow="Published timetable" title="Views"
      actions={
        <div className="flex gap-2">
          <Button variant="ghost" onClick={() => exportFile("pdf")} disabled={scope !== "all" && !selectedId}>Export PDF</Button>
          <Button variant="ghost" onClick={() => exportFile("xlsx")} disabled={scope !== "all" && !selectedId}>Export Excel</Button>
        </div>
      }>
      {error && <Banner kind="warn">{error}</Banner>}
      {status?.has_routine && status.stale && (
        <Banner kind="warn">Teachers, classes or assignments changed after this routine was made. Generate again to update it.</Banner>
      )}
      <div className="flex flex-wrap gap-3 mb-4">
        <Select value={scope} onChange={(e) => setScope(e.target.value)} className="max-w-xs">
          {SCOPES.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
        </Select>
        {scope !== "all" && (
          <Select value={selectedId} onChange={(e) => setSelectedId(e.target.value)} className="max-w-xs">
            <option value="">Select…</option>
            {optionsFor.map((o) => (
              <option key={optionValue(o)} value={optionValue(o)}>{optionLabel(o)}</option>
            ))}
          </Select>
        )}
      </div>

      {scope === "all" && days.length > 0 && periods.length > 0 && (
        <div className="space-y-8">
          {Object.entries(
            entries.reduce((acc, e) => {
              (acc[e.class_name] ||= []).push(e);
              return acc;
            }, {})
          )
            .sort(([a], [b]) => compareClassNames(a, b))
            .map(([className, classEntries]) => (
              <div key={className}>
                <div className="font-display text-lg mb-2">{className}</div>
                <Grid entries={classEntries} days={days} periods={periods} scope="class" />
              </div>
            ))}
          {entries.length === 0 && <p className="text-sm italic text-[var(--color-ink-soft)]">No routine generated yet.</p>}
        </div>
      )}
      {scope !== "all" && selectedId && taught.length > 0 && (
        <div className="mb-4 text-sm">
          <div className="text-xs uppercase tracking-wide font-mono text-[var(--color-ink-soft)] mb-1">
            {scope === "teacher" ? `Teaches ${taught.reduce((n, a) => n + a.periods_per_week, 0)} periods/week` : "Subjects and teachers"}
          </div>
          <div className="flex flex-wrap gap-x-5 gap-y-1">
            {[...taught].sort((a, b) => compareClassNames(a.class_name, b.class_name)).map((a) => (
              <span key={a.requirement_id}>
                {scope === "teacher" ? <b>{a.class_name}</b> : <b>{a.subject_name}</b>}{" "}
                {scope === "teacher" ? a.subject_name : a.teacher_name}{" "}
                <span className={`font-mono text-xs ${placed(a) < a.periods_per_week ? "text-[var(--color-accent)]" : "text-[var(--color-ink-soft)]"}`}>
                  {placed(a)}/{a.periods_per_week}
                </span>
              </span>
            ))}
          </div>
        </div>
      )}
      {scope !== "all" && selectedId && days.length > 0 && periods.length > 0 && (
        <Grid entries={entries} days={days} periods={periods} scope={scope} />
      )}
      {scope !== "all" && !selectedId && (
        <p className="text-sm text-[var(--color-ink-soft)] italic">Choose one from the dropdown to see its schedule.</p>
      )}
    </Card>
  );
}
