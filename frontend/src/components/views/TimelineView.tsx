import { useMemo } from "react";
import type { Task } from "../../api/types";

const DAY = 86400000;

function parse(d: string | null): number | null {
  if (!d) return null;
  const t = Date.parse(d);
  return isNaN(t) ? null : t;
}

/** Простой Gantt: бар от created_at до due_date; без срока — вынесены отдельно. */
export default function TimelineView({ tasks, onOpen }: { tasks: Task[]; onOpen: (ref: string) => void }) {
  const dated = tasks.filter((t) => t.due_date);
  const undated = tasks.filter((t) => !t.due_date);

  const startOf = (t: Task) => parse(t.start_date) ?? parse(t.created_at);

  const { start, days } = useMemo(() => {
    const times: number[] = [];
    for (const t of dated) {
      const c = startOf(t);
      const d = parse(t.due_date);
      if (c) times.push(c);
      if (d) times.push(d);
    }
    if (times.length === 0) return { start: Date.now(), days: 30 };
    const min = Math.min(...times);
    const max = Math.max(...times);
    const startDay = Math.floor(min / DAY) * DAY - 2 * DAY;
    const span = Math.ceil((max - startDay) / DAY) + 3;
    return { start: startDay, days: Math.max(span, 14) };
  }, [dated]);

  const colW = 26; // px на день
  const totalW = days * colW;

  // недельные метки
  const ticks: { left: number; label: string }[] = [];
  for (let i = 0; i < days; i++) {
    const d = new Date(start + i * DAY);
    if (d.getDay() === 1) {
      ticks.push({ left: i * colW, label: `${d.getDate()}.${d.getMonth() + 1}` });
    }
  }

  return (
    <div className="timeline">
      <div className="tl-scroll">
        <div className="tl-inner" style={{ width: totalW + 220 }}>
          <div className="tl-head" style={{ marginLeft: 220 }}>
            {ticks.map((tk, i) => (
              <div key={i} className="tl-tick" style={{ left: tk.left }}>
                {tk.label}
              </div>
            ))}
          </div>
          {dated.map((t) => {
            const c = startOf(t) ?? parse(t.due_date)!;
            const d = parse(t.due_date)!;
            const from = Math.max(0, Math.floor((c - start) / DAY));
            const to = Math.floor((d - start) / DAY);
            const left = from * colW;
            const width = Math.max(colW, (to - from + 1) * colW);
            return (
              <div key={t.ref} className="tl-row" onClick={() => onOpen(t.ref)}>
                <div className="tl-label">
                  <span className="ref">{t.ref}</span> {t.title}
                </div>
                <div className="tl-track" style={{ width: totalW }}>
                  <div
                    className={`tl-bar ${t.status.is_done ? "done" : ""} p-${t.priority}`}
                    style={{ left, width }}
                    title={`${t.title} → ${t.due_date}`}
                  >
                    {t.assignee?.name ?? ""}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </div>
      {dated.length === 0 && <div className="muted">Нет задач со сроком.</div>}
      {undated.length > 0 && (
        <div className="tl-undated">
          <div className="muted small">Без срока:</div>
          {undated.map((t) => (
            <span key={t.ref} className="chip" onClick={() => onOpen(t.ref)}>
              <span className="ref">{t.ref}</span> {t.title}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
