import { useEffect, useState } from "react";
import { api } from "../api";
import { Card, Button, Banner } from "./ui";

export default function Generate() {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [issues, setIssues] = useState(null);
  const [showWarnings, setShowWarnings] = useState(false);
  const [status, setStatus] = useState(null);
  const [names, setNames] = useState({});
  const [error, setError] = useState("");

  const refresh = () => {
    api.checkData().then(setIssues).catch((e) => setError(e.message));
    api.status().then(setStatus).catch(() => {});
    api.overview()
      .then((o) => setNames(Object.fromEntries(o.assignments.map((a) => [a.requirement_id, `${a.class_name} · ${a.subject_name} · ${a.teacher_name}`]))))
      .catch(() => {});
  };
  useEffect(() => { refresh(); }, []);

  const run = async () => {
    setBusy(true);
    setResult(null);
    setError("");
    try {
      setResult(await api.generateRoutine());
    } catch (err) {
      setResult({ status: "ERROR", message: err.message, shortfalls: [], skipped: [] });
    } finally {
      setBusy(false);
      refresh();
    }
  };

  const errors = (issues || []).filter((i) => i.level === "error");
  const warnings = (issues || []).filter((i) => i.level === "warning");
  const kind = result?.status === "OK" ? "ok" : result ? "warn" : "info";

  return (
    <div className="space-y-6">
      <Card eyebrow="Solver" title="Generate routine"
        actions={status && (
          <span className={`text-xs font-mono ${status.stale && status.has_routine ? "text-[var(--color-accent)]" : "text-[var(--color-ink-soft)]"}`}>
            {!status.has_routine ? "No routine yet"
              : status.stale ? `Out of date (data changed since ${status.generated_at?.replace("T", " ") || "last run"})`
              : `Up to date · generated ${status.generated_at?.replace("T", " ")}`}
          </span>
        )}>
        {error && <Banner kind="warn">{error}</Banner>}
        <p className="text-sm text-[var(--color-ink-soft)] mb-4 max-w-2xl">
          Builds the whole week at once from every assignment, teacher's hours, workload limit, school day and
          period currently on record. Whenever teachers, classes or assignments change, press this again: the new
          routine replaces the old one. It usually takes a few seconds (up to a minute for a big school).
        </p>
        <Button variant="accent" onClick={run} disabled={busy}>
          {busy ? "Solving…" : "Generate routine"}
        </Button>

        {result && (
          <div className="mt-5">
            <Banner kind={kind}>{result.message}</Banner>
            {result.entries_created > 0 && (
              <div className="text-sm mb-3">{result.entries_created} class-periods scheduled. See them in Views.</div>
            )}
            {result.shortfalls?.length > 0 && (
              <>
                <div className="text-xs uppercase tracking-wide font-mono text-[var(--color-ink-soft)] mb-1">
                  Could not fully schedule
                </div>
                <ul className="text-sm list-disc pl-5 space-y-0.5 mb-3">
                  {result.shortfalls.map((s) => (
                    <li key={s.requirement_id}>{s.description}: <b>{s.scheduled} of {s.required}</b> periods placed</li>
                  ))}
                </ul>
              </>
            )}
            {result.skipped?.length > 0 && (
              <>
                <div className="text-xs uppercase tracking-wide font-mono text-[var(--color-ink-soft)] mb-1">Skipped</div>
                <ul className="text-sm list-disc pl-5 space-y-0.5">
                  {result.skipped.map((s) => (
                    <li key={s.requirement_id}>{names[s.requirement_id] || `Assignment #${s.requirement_id}`}: {s.reason}</li>
                  ))}
                </ul>
              </>
            )}
            {(result.shortfalls?.length > 0 || result.skipped?.length > 0) && (
              <p className="text-xs text-[var(--color-ink-soft)] mt-3">
                The problems listed below usually explain these. Fix the data, then generate again.
              </p>
            )}
          </div>
        )}
      </Card>

      <Card eyebrow="Before you generate" title="Data check"
        actions={<Button variant="ghost" onClick={refresh}>Re-check</Button>}>
        {issues === null && <p className="text-sm italic">Checking…</p>}
        {issues && errors.length === 0 && (
          <Banner kind="ok">No blocking problems found. Every assignment can fit on paper.</Banner>
        )}
        {errors.length > 0 && (
          <>
            <Banner kind="warn">
              {errors.length} problem(s) will stop some periods from being scheduled. You can still generate:
              everything else will be placed and these will be listed as short.
            </Banner>
            <ul className="text-sm list-disc pl-5 space-y-1 mb-4">
              {errors.map((i, n) => <li key={n}>{i.message}</li>)}
            </ul>
          </>
        )}
        {warnings.length > 0 && (
          <div>
            <button className="text-xs underline text-[var(--color-ink-soft)]" onClick={() => setShowWarnings(!showWarnings)}>
              {showWarnings ? "Hide" : "Show"} {warnings.length} note(s) (not blocking)
            </button>
            {showWarnings && (
              <ul className="text-xs list-disc pl-5 space-y-0.5 mt-2 text-[var(--color-ink-soft)]">
                {warnings.map((i, n) => <li key={n}>{i.message}</li>)}
              </ul>
            )}
          </div>
        )}
      </Card>
    </div>
  );
}
