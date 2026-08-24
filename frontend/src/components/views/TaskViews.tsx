import { useMemo, useState } from "react";
import type { Label, Project, Task } from "../../api/types";
import KanbanBoard from "../KanbanBoard";
import ListView from "./ListView";
import TableView from "./TableView";
import TimelineView from "./TimelineView";
import CalendarView from "./CalendarView";

type ViewKind = "board" | "list" | "table" | "timeline" | "calendar";

const PRIORITIES = ["low", "medium", "high", "urgent"];
const TYPES = ["epic", "task", "subtask"];

/** Переиспользуемый слой видов над набором задач (проект ИЛИ «моя работа»). */
export default function TaskViews({
  tasks,
  onOpen,
  project,
}: {
  tasks: Task[];
  onOpen: (ref: string) => void;
  project?: Project; // задан → доступен вид «Доска»
}) {
  const [view, setView] = useState<ViewKind>(project ? "board" : "list");
  const [text, setText] = useState("");
  const [assignee, setAssignee] = useState("");
  const [labelId, setLabelId] = useState("");
  const [priority, setPriority] = useState("");
  const [type, setType] = useState("");

  // опции фильтров выводим из самих задач (работает и кросс-проектно)
  const assignees = useMemo(() => {
    const m = new Map<number, string>();
    for (const t of tasks) if (t.assignee) m.set(t.assignee.id, t.assignee.name);
    return [...m.entries()];
  }, [tasks]);
  const labels = useMemo(() => {
    const m = new Map<number, Label>();
    for (const t of tasks) for (const l of t.labels) m.set(l.id, l);
    return [...m.values()];
  }, [tasks]);

  const filtered = useMemo(() => {
    const q = text.trim().toLowerCase();
    return tasks.filter((t) => {
      if (q && !(`${t.ref} ${t.title}`.toLowerCase().includes(q))) return false;
      if (assignee && String(t.assignee?.id ?? "") !== assignee) return false;
      if (labelId && !t.labels.some((l) => String(l.id) === labelId)) return false;
      if (priority && t.priority !== priority) return false;
      if (type && t.type !== type) return false;
      return true;
    });
  }, [tasks, text, assignee, labelId, priority, type]);

  const pro = project?.mode === "pro";
  const views: ViewKind[] = project
    ? pro
      ? ["board", "list", "table", "timeline", "calendar"]
      : ["board", "list", "calendar"]
    : ["list", "calendar"];
  const labelOf: Record<ViewKind, string> = {
    board: "Доска",
    list: "Список",
    table: "Таблица",
    timeline: "Timeline",
    calendar: "Календарь",
  };
  const activeView: ViewKind = views.includes(view) ? view : views[0];

  return (
    <div className="views">
      <div className="views-toolbar">
        <div className="view-switch">
          {views.map((v) => (
            <button key={v} className={`vbtn ${activeView === v ? "active" : ""}`} onClick={() => setView(v)}>
              {labelOf[v]}
            </button>
          ))}
        </div>
        <div className="filters">
          <input placeholder="поиск…" value={text} onChange={(e) => setText(e.target.value)} />
          <select value={assignee} onChange={(e) => setAssignee(e.target.value)}>
            <option value="">исполнитель</option>
            {assignees.map(([id, name]) => (
              <option key={id} value={id}>
                {name}
              </option>
            ))}
          </select>
          <select value={labelId} onChange={(e) => setLabelId(e.target.value)}>
            <option value="">метка</option>
            {labels.map((l) => (
              <option key={l.id} value={l.id}>
                {l.name}
              </option>
            ))}
          </select>
          <select value={priority} onChange={(e) => setPriority(e.target.value)}>
            <option value="">приоритет</option>
            {PRIORITIES.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
          {pro && (
            <select value={type} onChange={(e) => setType(e.target.value)}>
              <option value="">тип</option>
              {TYPES.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          )}
          <span className="muted small">{filtered.length} из {tasks.length}</span>
        </div>
      </div>

      <div className="view-body">
        {activeView === "board" && project && <KanbanBoard project={project} tasks={filtered} onOpen={onOpen} />}
        {activeView === "list" && <ListView tasks={filtered} onOpen={onOpen} />}
        {activeView === "table" && <TableView tasks={filtered} onOpen={onOpen} />}
        {activeView === "timeline" && <TimelineView tasks={filtered} onOpen={onOpen} />}
        {activeView === "calendar" && <CalendarView tasks={filtered} onOpen={onOpen} />}
      </div>
    </div>
  );
}
