import { useMemo, useState } from "react";
import type { Task } from "../../api/types";

type SortKey = "ref" | "title" | "status" | "assignee" | "priority" | "due" | "estimate";

const PRIO_ORDER: Record<string, number> = { low: 0, medium: 1, high: 2, urgent: 3 };

export default function TableView({ tasks, onOpen }: { tasks: Task[]; onOpen: (ref: string) => void }) {
  const [sort, setSort] = useState<SortKey>("ref");
  const [dir, setDir] = useState<1 | -1>(1);

  const rows = useMemo(() => {
    const val = (t: Task): string | number => {
      switch (sort) {
        case "title":
          return t.title.toLowerCase();
        case "status":
          return t.status.name;
        case "assignee":
          return t.assignee?.name ?? "";
        case "priority":
          return PRIO_ORDER[t.priority] ?? 0;
        case "due":
          return t.due_date ?? "9999-99-99";
        case "estimate":
          return t.estimate ?? -1;
        default:
          return t.project_key + String(t.number).padStart(6, "0");
      }
    };
    return [...tasks].sort((a, b) => {
      const va = val(a);
      const vb = val(b);
      return (va < vb ? -1 : va > vb ? 1 : 0) * dir;
    });
  }, [tasks, sort, dir]);

  const th = (key: SortKey, label: string) => (
    <th
      className="sortable"
      onClick={() => (sort === key ? setDir((d) => (d === 1 ? -1 : 1)) : (setSort(key), setDir(1)))}
    >
      {label} {sort === key ? (dir === 1 ? "▲" : "▼") : ""}
    </th>
  );

  return (
    <div className="table-wrap">
      <table className="table dense">
        <thead>
          <tr>
            {th("ref", "Ключ")}
            {th("title", "Задача")}
            <th>Тип</th>
            {th("status", "Статус")}
            {th("assignee", "Исполнитель")}
            {th("priority", "Приоритет")}
            {th("due", "Срок")}
            {th("estimate", "SP")}
            <th>Веха</th>
            <th>Метки</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((t) => (
            <tr key={t.ref} className="clickable" onClick={() => onOpen(t.ref)}>
              <td className="ref">{t.ref}</td>
              <td>{t.title}</td>
              <td>{t.type}</td>
              <td>
                <span className="chip tiny">{t.status.name}</span>
              </td>
              <td>{t.assignee?.name ?? "—"}</td>
              <td>{t.priority}</td>
              <td className="muted">{t.due_date ?? "—"}</td>
              <td>{t.estimate ?? "—"}</td>
              <td className="muted">{t.milestone?.name ?? "—"}</td>
              <td>
                {t.labels.map((l) => (
                  <span key={l.id} className="chip tiny" style={{ borderColor: l.color, color: l.color }}>
                    {l.name}
                  </span>
                ))}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {tasks.length === 0 && <div className="muted">Нет задач.</div>}
    </div>
  );
}
