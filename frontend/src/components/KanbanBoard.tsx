import { useCallback, useEffect, useRef, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  draggable,
  dropTargetForElements,
  monitorForElements,
} from "@atlaskit/pragmatic-drag-and-drop/element/adapter";
import { combine } from "@atlaskit/pragmatic-drag-and-drop/combine";
import {
  attachClosestEdge,
  extractClosestEdge,
  type Edge,
} from "@atlaskit/pragmatic-drag-and-drop-hitbox/closest-edge";
import { api } from "../api/client";
import type { Project, StatusCol, Task } from "../api/types";

type Columns = Record<number, Task[]>;

function computePosition(arr: Task[], idx: number): number {
  const prev = arr[idx - 1]?.position;
  const next = arr[idx + 1]?.position;
  if (prev != null && next != null) return (prev + next) / 2;
  if (prev != null) return prev + 1;
  if (next != null) return next - 1;
  return 1;
}

function CardView({ task }: { task: Task }) {
  return (
    <div className={`taskcard p-${task.priority}`}>
      <div className="row between">
        <span className="row gap">
          {task.type !== "task" && <span className={`type-badge ${task.type}`}>{task.type}</span>}
          <span className="ref">{task.ref}</span>
        </span>
        {task.blocks.length > 0 && <span className="chip tiny">bl:{task.blocks.length}</span>}
      </div>
      <div className="title">{task.title}</div>
      {task.labels.length > 0 && (
        <div className="row wrap gap" style={{ marginTop: 4 }}>
          {task.labels.map((l) => (
            <span key={l.id} className="chip tiny" style={{ borderColor: l.color, color: l.color }}>
              {l.name}
            </span>
          ))}
        </div>
      )}
      {task.progress !== null && (
        <div className="progress mini">
          <div className="progress-bar" style={{ width: `${task.progress}%` }} />
        </div>
      )}
      <div className="row between muted small">
        <span>{task.assignee?.name ?? "—"}</span>
        {task.due_date && <span>{task.due_date}</span>}
      </div>
    </div>
  );
}

function Card({ task, statusId, onOpen }: { task: Task; statusId: number; onOpen: () => void }) {
  const ref = useRef<HTMLDivElement>(null);
  const [dragging, setDragging] = useState(false);
  const [edge, setEdge] = useState<Edge | null>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    return combine(
      draggable({
        element: el,
        getInitialData: () => ({ type: "card", ref: task.ref }),
        onDragStart: () => setDragging(true),
        onDrop: () => setDragging(false),
      }),
      dropTargetForElements({
        element: el,
        canDrop: ({ source }) => source.data.type === "card",
        getData: ({ input, element }) =>
          attachClosestEdge(
            { type: "card", ref: task.ref, statusId },
            { input, element, allowedEdges: ["top", "bottom"] }
          ),
        onDrag: ({ source, self }) =>
          setEdge(source.data.ref !== task.ref ? extractClosestEdge(self.data) : null),
        onDragLeave: () => setEdge(null),
        onDrop: () => setEdge(null),
      })
    );
  }, [task.ref, statusId]);

  return (
    <div
      ref={ref}
      className="card-slot"
      style={{ position: "relative", opacity: dragging ? 0.4 : 1 }}
      onClick={onOpen}
    >
      <CardView task={task} />
      {edge && <div className={`drop-indicator edge-${edge}`} />}
    </div>
  );
}

function Column({
  status,
  tasks,
  onOpen,
}: {
  status: StatusCol;
  tasks: Task[];
  onOpen: (ref: string) => void;
}) {
  const bodyRef = useRef<HTMLDivElement>(null);
  const [over, setOver] = useState(false);

  useEffect(() => {
    const el = bodyRef.current;
    if (!el) return;
    return dropTargetForElements({
      element: el,
      canDrop: ({ source }) => source.data.type === "card",
      getData: () => ({ type: "column", statusId: status.id }),
      onDragEnter: () => setOver(true),
      onDragLeave: () => setOver(false),
      onDrop: () => setOver(false),
    });
  }, [status.id]);

  return (
    <div className={`column ${over ? "over" : ""}`}>
      <div className="col-head">
        {status.name} <span className="muted">{tasks.length}</span>
      </div>
      <div ref={bodyRef} className="col-body">
        {tasks.map((t) => (
          <Card key={t.ref} task={t} statusId={status.id} onOpen={() => onOpen(t.ref)} />
        ))}
      </div>
    </div>
  );
}

/** Переиспользуемая kanban-доска (pragmatic-dnd) над задачами проекта. */
export default function KanbanBoard({
  project,
  tasks,
  onOpen,
}: {
  project: Project;
  tasks: Task[];
  onOpen: (ref: string) => void;
}) {
  const qc = useQueryClient();
  const [columns, setColumns] = useState<Columns>({});
  const columnsRef = useRef<Columns>({});
  const draggingRef = useRef(false);

  useEffect(() => {
    if (draggingRef.current) return;
    const map: Columns = {};
    for (const s of project.statuses) map[s.id] = [];
    for (const t of tasks) (map[t.status.id] ??= []).push(t);
    for (const k of Object.keys(map)) map[Number(k)].sort((a, b) => a.position - b.position);
    columnsRef.current = map;
    setColumns(map);
  }, [tasks, project]);

  const move = useMutation({
    mutationFn: ({ ref, status_id, position }: { ref: string; status_id: number; position: number }) =>
      api<Task>(`/tasks/${ref}/move`, { method: "POST", body: { status_id, position } }),
    onError: () => qc.invalidateQueries({ queryKey: ["tasks", project.id] }),
  });

  const applyDrop = useCallback(
    (sourceRef: string, toStatus: number, toIndex: number) => {
      const cols = columnsRef.current;
      let fromStatus: number | null = null;
      for (const [sid, list] of Object.entries(cols)) {
        if (list.some((t) => t.ref === sourceRef)) fromStatus = Number(sid);
      }
      if (fromStatus == null) return;
      const fromList = [...cols[fromStatus]];
      const srcIdx = fromList.findIndex((t) => t.ref === sourceRef);
      const [card] = fromList.splice(srcIdx, 1);
      let next: Columns;
      if (fromStatus === toStatus) {
        const insertIdx = toIndex > srcIdx ? toIndex - 1 : toIndex;
        fromList.splice(insertIdx, 0, card);
        next = { ...cols, [toStatus]: fromList };
      } else {
        const toList = [...cols[toStatus]];
        toList.splice(toIndex, 0, card);
        next = { ...cols, [fromStatus]: fromList, [toStatus]: toList };
      }
      columnsRef.current = next;
      setColumns(next);
      const finalList = next[toStatus];
      const idx = finalList.findIndex((t) => t.ref === sourceRef);
      move.mutate({ ref: sourceRef, status_id: toStatus, position: computePosition(finalList, idx) });
    },
    [move]
  );
  const applyDropRef = useRef(applyDrop);
  applyDropRef.current = applyDrop;

  useEffect(() => {
    return monitorForElements({
      canMonitor: ({ source }) => source.data.type === "card",
      onDragStart: () => {
        draggingRef.current = true;
      },
      onDrop: ({ source, location }) => {
        draggingRef.current = false;
        const targets = location.current.dropTargets;
        if (!targets.length) return;
        const sourceRef = String(source.data.ref);
        const td = targets[0].data as { type?: string; ref?: string; statusId?: number };
        const cols = columnsRef.current;
        let toStatus: number;
        let toIndex: number;
        if (td.type === "card") {
          toStatus = Number(td.statusId);
          const list = cols[toStatus] ?? [];
          const ti = list.findIndex((t) => t.ref === td.ref);
          const closest = extractClosestEdge(targets[0].data);
          toIndex = ti < 0 ? list.length : closest === "bottom" ? ti + 1 : ti;
        } else {
          toStatus = Number(td.statusId);
          toIndex = (cols[toStatus] ?? []).length;
        }
        applyDropRef.current(sourceRef, toStatus, toIndex);
      },
    });
  }, []);

  return (
    <div className="board">
      {project.statuses.map((s) => (
        <Column key={s.id} status={s} tasks={columns[s.id] ?? []} onOpen={onOpen} />
      ))}
    </div>
  );
}
