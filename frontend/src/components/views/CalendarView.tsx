import { useMemo, useState } from "react";
import type { Task } from "../../api/types";

const WD = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];

export default function CalendarView({ tasks, onOpen }: { tasks: Task[]; onOpen: (ref: string) => void }) {
  const [month, setMonth] = useState(() => {
    const d = new Date();
    return new Date(d.getFullYear(), d.getMonth(), 1);
  });

  const byDay = useMemo(() => {
    const m: Record<string, Task[]> = {};
    for (const t of tasks) if (t.due_date) (m[t.due_date] ??= []).push(t);
    return m;
  }, [tasks]);

  const cells = useMemo(() => {
    const year = month.getFullYear();
    const mon = month.getMonth();
    const first = new Date(year, mon, 1);
    const startOffset = (first.getDay() + 6) % 7; // Пн=0
    const daysInMonth = new Date(year, mon + 1, 0).getDate();
    const list: (Date | null)[] = [];
    for (let i = 0; i < startOffset; i++) list.push(null);
    for (let d = 1; d <= daysInMonth; d++) list.push(new Date(year, mon, d));
    while (list.length % 7 !== 0) list.push(null);
    return list;
  }, [month]);

  const fmt = (d: Date) =>
    `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const todayStr = fmt(new Date());

  return (
    <div className="calendar">
      <div className="row gap between" style={{ marginBottom: 10 }}>
        <div className="row gap">
          <button className="btn ghost" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1))}>
            ‹
          </button>
          <b>
            {month.toLocaleString("ru", { month: "long", year: "numeric" })}
          </b>
          <button className="btn ghost" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1))}>
            ›
          </button>
        </div>
      </div>
      <div className="cal-grid">
        {WD.map((w) => (
          <div key={w} className="cal-wd">
            {w}
          </div>
        ))}
        {cells.map((d, i) => (
          <div key={i} className={`cal-cell ${d && fmt(d) === todayStr ? "today" : ""} ${!d ? "empty" : ""}`}>
            {d && <div className="cal-day">{d.getDate()}</div>}
            {d &&
              (byDay[fmt(d)] ?? []).map((t) => (
                <div
                  key={t.ref}
                  className={`cal-task p-${t.priority} ${t.status.is_done ? "done" : ""}`}
                  onClick={() => onOpen(t.ref)}
                  title={t.title}
                >
                  {t.ref} {t.title}
                </div>
              ))}
          </div>
        ))}
      </div>
    </div>
  );
}
