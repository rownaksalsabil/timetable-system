export function Card({ title, eyebrow, children, actions }) {
  return (
    <div className="bg-white border border-[var(--color-rule)] shadow-[2px_2px_0_var(--color-rule)]">
      {(title || actions) && (
        <div className="flex items-center justify-between border-b border-[var(--color-rule)] px-5 py-3">
          <div>
            {eyebrow && (
              <div className="text-[11px] tracking-widest uppercase text-[var(--color-ink-soft)] font-mono mb-0.5">
                {eyebrow}
              </div>
            )}
            {title && <h2 className="font-display text-xl">{title}</h2>}
          </div>
          <div className="flex gap-2">{actions}</div>
        </div>
      )}
      <div className="p-5">{children}</div>
    </div>
  );
}

export function Button({ children, variant = "primary", ...props }) {
  const base = "px-3 py-1.5 text-sm font-medium border transition-colors disabled:opacity-40 disabled:cursor-not-allowed";
  const variants = {
    primary: "bg-[var(--color-ink)] text-white border-[var(--color-ink)] hover:bg-[var(--color-ink-soft)]",
    accent: "bg-[var(--color-accent)] text-white border-[var(--color-accent)] hover:opacity-90",
    ghost: "bg-white text-[var(--color-ink)] border-[var(--color-rule)] hover:border-[var(--color-ink)]",
    danger: "bg-white text-[var(--color-accent)] border-[var(--color-accent)] hover:bg-[var(--color-accent)] hover:text-white",
  };
  return (
    <button className={`${base} ${variants[variant]}`} {...props}>
      {children}
    </button>
  );
}

export function Field({ label, children }) {
  return (
    <label className="block mb-3">
      <span className="block text-xs uppercase tracking-wide text-[var(--color-ink-soft)] font-mono mb-1">
        {label}
      </span>
      {children}
    </label>
  );
}

const inputBase =
  "w-full border border-[var(--color-rule)] bg-white px-2.5 py-1.5 text-sm focus:outline-none focus:border-[var(--color-ink)] focus:ring-1 focus:ring-[var(--color-ink)]";

export function TextInput({ className = "", ...props }) {
  return <input className={`${inputBase} ${className}`} {...props} />;
}

export function Select({ children, className = "", ...props }) {
  return (
    <select className={`${inputBase} ${className}`} {...props}>
      {children}
    </select>
  );
}

export function Checkbox({ label, checked, onChange, disabled }) {
  return (
    <label className={`inline-flex items-center gap-2 text-sm ${disabled ? "opacity-50" : "cursor-pointer"}`}>
      <input type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)}
        className="accent-[var(--color-ink)] w-4 h-4" />
      {label}
    </label>
  );
}

export function Pill({ kind = "info", children }) {
  const colors = {
    info: "border-[var(--color-rule)] text-[var(--color-ink-soft)]",
    ok: "border-[var(--color-ok)] text-[var(--color-ok)]",
    warn: "border-[var(--color-accent)] text-[var(--color-accent)]",
  };
  return <span className={`inline-block border px-1.5 py-0.5 text-[11px] font-mono ${colors[kind]}`}>{children}</span>;
}

export function Table({ columns, rows, keyField, onEdit, onDelete }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm border-collapse">
        <thead>
          <tr className="border-b-2 border-[var(--color-ink)]">
            {columns.map((c) => (
              <th key={c.key} className="text-left py-2 pr-4 font-mono text-xs uppercase tracking-wide text-[var(--color-ink-soft)]">
                {c.label}
              </th>
            ))}
            {(onEdit || onDelete) && <th></th>}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 && (
            <tr>
              <td colSpan={columns.length + 1} className="py-6 text-center text-[var(--color-ink-soft)] italic">
                No records yet.
              </td>
            </tr>
          )}
          {rows.map((row) => (
            <tr key={row[keyField]} className="border-b border-[var(--color-paper-line)] hover:bg-[var(--color-paper)]">
              {columns.map((c) => (
                <td key={c.key} className="py-2 pr-4 align-top">
                  {c.render ? c.render(row) : row[c.key]}
                </td>
              ))}
              {(onEdit || onDelete) && (
                <td className="py-2 text-right whitespace-nowrap">
                  {onEdit && (
                    <button onClick={() => onEdit(row)} className="text-xs underline mr-3 hover:text-[var(--color-accent)]">
                      edit
                    </button>
                  )}
                  {onDelete && (
                    <button onClick={() => onDelete(row)} className="text-xs underline text-[var(--color-accent)]">
                      delete
                    </button>
                  )}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Banner({ kind = "info", children }) {
  const colors = {
    info: "border-[var(--color-ink)] text-[var(--color-ink)]",
    ok: "border-[var(--color-ok)] text-[var(--color-ok)]",
    warn: "border-[var(--color-accent)] text-[var(--color-accent)]",
  };
  return (
    <div className={`border-l-4 pl-3 py-2 mb-4 bg-white text-sm ${colors[kind]}`}>
      {children}
    </div>
  );
}
