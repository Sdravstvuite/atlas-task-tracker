import { useMemo, useState } from "react";
import type { Task } from "../../api/types";

type GroupBy = "status" | "assignee" | "priority" | "project" | "milestone" | "none";

export default function ListView({ tasks, onOpen }: { tasks: Task[]; onOpen: (ref: string) => void }) {
  const [groupBy, setGroupBy] = useState<GroupBy>("status");

  const groups = useMemo(() => {
    const g: Record<string, Task[]> = {};
    const keyOf = (t: Task) => {
      switch (groupBy) {
        case "status":
          return t.status.name;
        case "assignee":
          return t.assignee?.name ?? "Без исполнителя";
        case "priority":
          return t.priority;
        case "project":
          return t.project_key;
        case "milestone":
          return t.milestone?.name ?? "Без вехи";
        default:
          return "Все задачи";
      }
    };
    for (const t of tasks) (g[keyOf(t)] ??= []).push(t);
    return g;
  }, [tasks, groupBy]);

  return (
    <div>
      <div className="row gap" style={{ marginBottom: 10 }}>
        <span className="muted small">группировать:</span>
        <select value={groupBy} onChange={(e) => setGroupBy(e.target.value as GroupBy)}>
          <option value="status">по статусу</option>
          <option value="assignee">по исполнителю</option>
          <option value="priority">по приоритету</option>
          <option value="project">по проекту</option>
          <option value="milestone">по вехе</option>
          <option value="none">без группировки</option>
        </select>
      </div>

      {Object.entries(groups).map(([key, list]) => (
        <div key={key} className="list-group">
          <div className="list-group-head">
            {key} <span className="muted">{list.length}</span>
          </div>
          {list.map((t) => (
            <div key={t.ref} className="list-row" onClick={() => onOpen(t.ref)}>
              {t.type !== "task" && <span className={`type-badge ${t.type}`}>{t.type}</span>}
              <span className="ref">{t.ref}</span>
              <span className="list-title">{t.title}</span>
              <span className="chip tiny">{t.status.name}</span>
              {t.labels.map((l) => (
                <span key={l.id} className="chip tiny" style={{ borderColor: l.color, color: l.color }}>
                  {l.name}
                </span>
              ))}
              <span className="spacer" />
              {t.estimate != null && <span className="chip tiny">{t.estimate} SP</span>}
              <span className="muted small">{t.assignee?.name ?? "—"}</span>
              {t.due_date && <span className="muted small">{t.due_date}</span>}
            </div>
          ))}
        </div>
      ))}
      {tasks.length === 0 && <div className="muted">Нет задач.</div>}
    </div>
  );
}
