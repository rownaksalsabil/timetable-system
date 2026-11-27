import { useEffect, useState } from "react";
import { api } from "./api";
import Teachers from "./components/Teachers";
import Subjects from "./components/Subjects";
import Classrooms from "./components/Classrooms";
import Classes from "./components/Classes";
import Requirements from "./components/Requirements";
import ImportExcel from "./components/ImportExcel";
import Generate from "./components/Generate";
import Views from "./components/Views";
import Settings from "./components/Settings";

const TABS = [
  { key: "assignments", label: "Who teaches what", Component: Requirements },
  { key: "teachers", label: "Teachers", Component: Teachers },
  { key: "classes", label: "Classes", Component: Classes },
  { key: "subjects", label: "Subjects", Component: Subjects },
  { key: "rooms", label: "Rooms", Component: Classrooms },
  { key: "import", label: "Import Excel", Component: ImportExcel },
  { key: "generate", label: "Generate", Component: Generate },
  { key: "views", label: "Views", Component: Views },
  { key: "settings", label: "Settings", Component: Settings },
];

export default function App() {
  const [active, setActive] = useState("assignments");
  const [status, setStatus] = useState(null);
  const [offline, setOffline] = useState(false);
  const Active = TABS.find((t) => t.key === active)?.Component;

  // Keep the "routine is out of date" banner current while the admin edits.
  useEffect(() => {
    const check = () => api.status().then((s) => { setStatus(s); setOffline(false); }).catch(() => setOffline(true));
    check();
    const id = setInterval(check, 4000);
    return () => clearInterval(id);
  }, [active]);

  return (
    <div className="min-h-screen">
      <header className="border-b-2 border-[var(--color-ink)] bg-white">
        <div className="max-w-6xl mx-auto px-6 py-4 flex items-baseline justify-between">
          <div>
            <div className="text-[11px] tracking-[0.2em] uppercase font-mono text-[var(--color-ink-soft)]">
              School Timetable Management System
            </div>
            <h1 className="font-display text-2xl">The Routine Register</h1>
          </div>
          <div className="text-xs font-mono text-[var(--color-ink-soft)]">Academic year admin</div>
        </div>
        <nav className="max-w-6xl mx-auto px-6 flex flex-wrap gap-1 pb-2">
          {TABS.map((t) => (
            <button
              key={t.key}
              onClick={() => setActive(t.key)}
              className={`px-3 py-1.5 text-sm font-medium border-b-2 -mb-px transition-colors ${
                active === t.key
                  ? "border-[var(--color-accent)] text-[var(--color-accent)]"
                  : "border-transparent text-[var(--color-ink-soft)] hover:text-[var(--color-ink)]"
              }`}
            >
              {t.label}
            </button>
          ))}
        </nav>
      </header>

      {offline && (
        <div className="bg-[var(--color-accent)] text-white text-sm">
          <div className="max-w-6xl mx-auto px-6 py-2">
            Can't reach the backend. Start it with <code>uvicorn app.main:app --reload --port 8000</code> in the backend folder.
          </div>
        </div>
      )}
      {!offline && status?.has_routine && status.stale && active !== "generate" && (
        <div className="bg-[#fbeee8] border-b border-[var(--color-accent)] text-sm">
          <div className="max-w-6xl mx-auto px-6 py-2 flex items-center justify-between gap-3">
            <span>Data has changed since the routine was generated, so the published routine is out of date.</span>
            <button className="underline font-medium text-[var(--color-accent)]" onClick={() => setActive("generate")}>
              Regenerate →
            </button>
          </div>
        </div>
      )}

      <main className="max-w-6xl mx-auto px-6 py-8">
        {Active && <Active />}
      </main>
    </div>
  );
}
