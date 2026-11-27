import { useState } from "react";
import { api, downloadBlob } from "../api";
import { Card, Button, Banner, Checkbox } from "./ui";

const ENTITIES = [
  { key: "subjects", label: "Subjects", hint: "subject_name, subject_code" },
  { key: "classes", label: "Classes", hint: "standard, section, periods_per_day" },
  {
    key: "teachers", label: "Teachers",
    hint: "name, designation, employment_type, max_classes_per_day, max_classes_per_week, active, then sunday_start / sunday_end … saturday_end. Full-Time: blank day = all day; fill only late-arrival / early-leave days, 'off' for days they don't come. Part-Time: fill every day they work.",
  },
  {
    key: "requirements", label: "Who teaches what",
    hint: "standard, section (A / A,B / all), subject_name, teacher_name, periods_per_week, max_per_day, room_name. Import subjects, classes and teachers first.",
    canReplace: true,
  },
];

function ImportRow({ entity, label, hint, canReplace }) {
  const [file, setFile] = useState(null);
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [replace, setReplace] = useState(false);
  const [error, setError] = useState("");

  const download = async (kind) => {
    setError("");
    try {
      const blob = kind === "template" ? await api.downloadTemplate(entity) : await api.downloadCurrent(entity);
      downloadBlob(blob, `${entity}_${kind}.xlsx`);
    } catch (e) { setError(e.message); }
  };

  const doImport = async () => {
    if (!file) return;
    if (replace && !confirm("Replace ALL current assignments with this file? (Nothing changes if the file has any errors.)")) return;
    setBusy(true);
    setResult(null);
    try {
      setResult(await api.importFile(entity, file, { replace }));
    } catch (err) {
      setResult({ created: 0, updated: 0, errors: [err.message], warnings: [] });
    } finally {
      setBusy(false);
    }
  };

  const summary = result && (result.rolled_back
    ? "Nothing was changed."
    : `${result.created} added, ${result.updated} updated${result.errors.length ? `, ${result.errors.length} row(s) skipped` : "."}`);

  return (
    <div className="border-b border-[var(--color-paper-line)] py-4 last:border-b-0">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="max-w-xl">
          <div className="font-display text-lg">{label}</div>
          <div className="text-xs text-[var(--color-ink-soft)] font-mono">{hint}</div>
        </div>
        <div className="flex flex-col items-end gap-2">
          <div className="flex gap-2">
            <Button variant="ghost" onClick={() => download("template")}>Blank template</Button>
            <Button variant="ghost" onClick={() => download("current")}>Current data</Button>
          </div>
          <div className="flex items-center gap-2">
            <input type="file" accept=".xlsx,.csv" onChange={(e) => setFile(e.target.files[0])} className="text-xs" />
            <Button onClick={doImport} disabled={!file || busy}>{busy ? "Importing…" : "Import"}</Button>
          </div>
          {canReplace && (
            <Checkbox label="Replace all (new term: file becomes the full list)" checked={replace} onChange={setReplace} />
          )}
        </div>
      </div>
      {error && <div className="mt-2"><Banner kind="warn">{error}</Banner></div>}
      {result && (
        <div className="mt-3">
          <Banner kind={result.errors.length ? "warn" : "ok"}>{summary}</Banner>
          {result.errors.length > 0 && (
            <ul className="text-xs font-mono text-[var(--color-accent)] list-disc pl-5 space-y-0.5 mb-2">
              {result.errors.map((e, i) => <li key={i}>{e}</li>)}
            </ul>
          )}
          {result.warnings?.length > 0 && (
            <ul className="text-xs font-mono text-[var(--color-ink-soft)] list-disc pl-5 space-y-0.5">
              {result.warnings.map((e, i) => <li key={i}>{e}</li>)}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

export default function ImportExcel() {
  return (
    <Card eyebrow="Bulk data entry" title="Import from Excel"
      actions={<span className="text-xs text-[var(--color-ink-soft)]">Order: Subjects → Classes → Teachers → Who teaches what</span>}>
      <p className="text-sm text-[var(--color-ink-soft)] mb-2 max-w-3xl">
        Re-importing is safe: rows matching an existing name update it instead of making a duplicate, and a bad row
        is skipped without losing the rest. For a new term, click <b>Current data</b>, edit the file, and import it back.
        Each template has an <i>Example</i> and a <i>How to fill</i> sheet.
      </p>
      {ENTITIES.map((e) => <ImportRow key={e.key} entity={e.key} label={e.label} hint={e.hint} canReplace={e.canReplace} />)}
    </Card>
  );
}
