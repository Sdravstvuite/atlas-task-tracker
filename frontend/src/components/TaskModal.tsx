import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { api, getToken } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import type { Activity, Attachment, Comment, Label, Milestone, Project, Task, TaskType, User } from "../api/types";

const TYPES: TaskType[] = ["epic", "task", "subtask"];

const API_BASE = (import.meta.env.VITE_API_BASE as string) || "http://localhost:8000/api";

async function downloadAttachment(id: number, filename: string) {
  const res = await fetch(`${API_BASE}/attachments/${id}`, {
    headers: { Authorization: `Bearer ${getToken()}` },
  });
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export default function TaskModal({
  taskRef,
  users,
  onClose,
  onOpenRef,
}: {
  taskRef: string;
  users: User[];
  onClose: () => void;
  onOpenRef?: (ref: string) => void;
}) {
  const qc = useQueryClient();
  const { user: me } = useAuth();
  const isAdmin = me?.role === "admin";
  const { data: task } = useQuery({
    queryKey: ["task", taskRef],
    queryFn: () => api<Task>(`/tasks/${taskRef}`),
  });
  const { data: labels } = useQuery({
    queryKey: ["labels", task?.project_id],
    queryFn: () => api<Label[]>(`/projects/${task!.project_id}/labels`),
    enabled: !!task,
  });
  const { data: projects } = useQuery({ queryKey: ["projects"], queryFn: () => api<Project[]>("/projects") });
  const pro = (projects ?? []).find((p) => p.id === task?.project_id)?.mode === "pro";
  const { data: milestones } = useQuery({
    queryKey: ["milestones", task?.project_id],
    queryFn: () => api<Milestone[]>(`/projects/${task!.project_id}/milestones`),
    enabled: !!task && pro,
  });
  const [depRef, setDepRef] = useState("");
  const [subtitle, setSubtitle] = useState("");
  const [newLabel, setNewLabel] = useState("");
  const [editingDesc, setEditingDesc] = useState(false);
  const [relRef, setRelRef] = useState("");
  const [relType, setRelType] = useState<"relates" | "duplicates">("relates");

  const { data: activity } = useQuery({
    queryKey: ["activity", taskRef],
    queryFn: () => api<Activity[]>(`/tasks/${taskRef}/activity`),
  });
  const { data: attachments } = useQuery({
    queryKey: ["attachments", taskRef],
    queryFn: () => api<Attachment[]>(`/tasks/${taskRef}/attachments`),
  });
  const { data: comments } = useQuery({
    queryKey: ["comments", taskRef],
    queryFn: () => api<Comment[]>(`/tasks/${taskRef}/comments`),
  });
  const [commentText, setCommentText] = useState("");

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ["task", taskRef] });
    qc.invalidateQueries({ queryKey: ["tasks"] });
  };

  const update = useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      api<Task>(`/tasks/${taskRef}`, { method: "PATCH", body }),
    onSuccess: invalidate,
  });

  const addSubtask = useMutation({
    mutationFn: () =>
      api<Task>("/tasks", {
        method: "POST",
        body: { project_id: task!.project_id, title: subtitle, type: "subtask", parent: taskRef },
      }),
    onSuccess: () => {
      setSubtitle("");
      invalidate();
    },
  });

  const addDep = useMutation({
    mutationFn: (blocked: string) =>
      api(`/tasks/dependencies`, { method: "POST", body: { blocker: taskRef, blocked } }),
    onSuccess: () => {
      setDepRef("");
      qc.invalidateQueries({ queryKey: ["task", taskRef] });
    },
  });
  const removeDep = useMutation({
    mutationFn: (blocked: string) =>
      api(`/tasks/dependencies`, { method: "DELETE", body: { blocker: taskRef, blocked } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["task", taskRef] }),
  });

  const createLabel = useMutation({
    mutationFn: () => api<Label>(`/projects/${task!.project_id}/labels`, { method: "POST", body: { name: newLabel } }),
    onSuccess: (label) => {
      setNewLabel("");
      qc.invalidateQueries({ queryKey: ["labels", task!.project_id] });
      toggleLabel(label.id, true);
    },
  });

  function toggleLabel(id: number, on: boolean) {
    if (!task) return;
    const cur = task.labels.map((l) => l.id);
    const next = on ? [...new Set([...cur, id])] : cur.filter((x) => x !== id);
    update.mutate({ label_ids: next });
  }

  const addRelation = useMutation({
    mutationFn: () =>
      api(`/tasks/relations`, { method: "POST", body: { from_ref: taskRef, to_ref: relRef, type: relType } }),
    onSuccess: () => {
      setRelRef("");
      qc.invalidateQueries({ queryKey: ["task", taskRef] });
      qc.invalidateQueries({ queryKey: ["activity", taskRef] });
    },
  });
  const removeRelation = useMutation({
    mutationFn: (r: { ref: string; type: string }) =>
      api(`/tasks/relations`, { method: "DELETE", body: { from_ref: taskRef, to_ref: r.ref, type: r.type } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["task", taskRef] }),
  });
  const uploadFile = useMutation({
    mutationFn: async (file: File) => {
      const fd = new FormData();
      fd.append("file", file);
      const res = await fetch(`${API_BASE}/tasks/${taskRef}/attachments`, {
        method: "POST",
        headers: { Authorization: `Bearer ${getToken()}` },
        body: fd,
      });
      if (!res.ok) throw new Error("Ошибка загрузки");
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["attachments", taskRef] });
      qc.invalidateQueries({ queryKey: ["activity", taskRef] });
    },
  });
  const deleteFile = useMutation({
    mutationFn: (id: number) => api(`/attachments/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["attachments", taskRef] }),
  });
  const addComment = useMutation({
    mutationFn: () => api<Comment>(`/tasks/${taskRef}/comments`, { method: "POST", body: { body: commentText } }),
    onSuccess: () => {
      setCommentText("");
      qc.invalidateQueries({ queryKey: ["comments", taskRef] });
    },
  });
  const delComment = useMutation({
    mutationFn: (id: number) => api(`/comments/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["comments", taskRef] }),
  });
  const deleteTask = useMutation({
    mutationFn: () => api(`/tasks/${taskRef}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["tasks"] });
      onClose();
    },
  });

  if (!task) return null;
  const hasLabel = (id: number) => task.labels.some((l) => l.id === id);

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="row between">
          <h2>
            {pro && <span className={`type-badge ${task.type}`}>{task.type}</span>}{" "}
            <span className="ref">{task.ref}</span> {task.title}
          </h2>
          <div className="row gap">
            {isAdmin && (
              <button
                className="btn ghost"
                title="Удалить задачу (только админ)"
                onClick={() => {
                  if (window.confirm(`Удалить задачу ${task.ref}? Подзадачи останутся, но отвяжутся.`))
                    deleteTask.mutate();
                }}
              >
                🗑
              </button>
            )}
            <button className="btn ghost" onClick={onClose}>
              ✕
            </button>
          </div>
        </div>

        {pro && task.progress !== null && (
          <div className="progress">
            <div className="progress-bar" style={{ width: `${task.progress}%` }} />
            <span className="progress-text">{task.progress}% готово</span>
          </div>
        )}

        {pro && task.parent && (
          <div className="muted small">
            Родитель:{" "}
            <span className="ref link" onClick={() => onOpenRef?.(task.parent!)}>
              {task.parent}
            </span>{" "}
            <button className="btn ghost xs" onClick={() => update.mutate({ parent: "-" })}>
              снять
            </button>
          </div>
        )}

        <div className="grid2">
          <div>
            <div className="row between">
              <label>Описание</label>
              <button className="btn ghost xs" onClick={() => setEditingDesc((v) => !v)}>
                {editingDesc ? "просмотр" : "изменить"}
              </button>
            </div>
            {editingDesc ? (
              <textarea
                defaultValue={task.description}
                rows={8}
                placeholder="Markdown поддерживается"
                onBlur={(e) => {
                  if (e.target.value !== task.description) update.mutate({ description: e.target.value });
                  setEditingDesc(false);
                }}
              />
            ) : (
              <div className="markdown" onDoubleClick={() => setEditingDesc(true)}>
                {task.description ? (
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{task.description}</ReactMarkdown>
                ) : (
                  <span className="muted small">Нет описания (двойной клик — редактировать)</span>
                )}
              </div>
            )}
          </div>
          <div className="meta">
            {pro && (
              <>
                <label>Тип</label>
                <select value={task.type} onChange={(e) => update.mutate({ type: e.target.value })}>
                  {TYPES.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </>
            )}

            <label>Исполнитель</label>
            <select
              value={task.assignee?.id ?? ""}
              onChange={(e) =>
                update.mutate({ assignee_id: e.target.value ? Number(e.target.value) : null })
              }
            >
              <option value="">—</option>
              {users.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.name}
                </option>
              ))}
            </select>

            <label>Приоритет</label>
            <select value={task.priority} onChange={(e) => update.mutate({ priority: e.target.value })}>
              {["low", "medium", "high", "urgent"].map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>

            {pro && (
              <>
                <label>Начало</label>
                <input
                  type="date"
                  defaultValue={task.start_date ?? ""}
                  onBlur={(e) => update.mutate({ start_date: e.target.value || null })}
                />
              </>
            )}

            <label>Срок</label>
            <input
              type="date"
              defaultValue={task.due_date ?? ""}
              onBlur={(e) => update.mutate({ due_date: e.target.value || null })}
            />

            {pro && (
              <>
                <label>Веха</label>
                <select
                  value={task.milestone?.id ?? ""}
                  onChange={(e) =>
                    update.mutate({ milestone_id: e.target.value ? Number(e.target.value) : null })
                  }
                >
                  <option value="">—</option>
                  {(milestones ?? []).map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name}
                    </option>
                  ))}
                </select>

                <label>Оценка (points)</label>
                <input
                  type="number"
                  min={0}
                  step={1}
                  defaultValue={task.estimate ?? ""}
                  onBlur={(e) =>
                    update.mutate({ estimate: e.target.value === "" ? null : Number(e.target.value) })
                  }
                />
              </>
            )}
          </div>
        </div>

        <label>Метки</label>
        <div className="row wrap gap">
          {(labels ?? []).map((l) => (
            <span
              key={l.id}
              className={`chip label-chip ${hasLabel(l.id) ? "on" : ""}`}
              style={hasLabel(l.id) ? { borderColor: l.color, color: l.color } : undefined}
              onClick={() => toggleLabel(l.id, !hasLabel(l.id))}
            >
              {l.name}
            </span>
          ))}
          <input
            className="mini"
            placeholder="+ новая метка"
            value={newLabel}
            onChange={(e) => setNewLabel(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && newLabel && createLabel.mutate()}
          />
        </div>

        {pro && (
          <>
            <label>Подзадачи</label>
            {task.children.length === 0 && <span className="muted small">Нет подзадач</span>}
            {task.children.map((r) => (
              <div key={r} className="child-row">
                <span className="ref link" onClick={() => onOpenRef?.(r)}>
                  {r}
                </span>
              </div>
            ))}
            <div className="row gap">
              <input
                placeholder="Заголовок подзадачи"
                value={subtitle}
                onChange={(e) => setSubtitle(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && subtitle && addSubtask.mutate()}
              />
              <button className="btn" disabled={!subtitle} onClick={() => addSubtask.mutate()}>
                + подзадача
              </button>
            </div>
          </>
        )}

        {pro && <div className="deps">
          <div className="dep-col">
            <label>Блокирует</label>
            {task.blocks.length === 0 && <span className="muted">—</span>}
            {task.blocks.map((r) => (
              <span key={r} className="chip">
                <span className="link" onClick={() => onOpenRef?.(r)}>{r}</span>
                <button onClick={() => removeDep.mutate(r)}>✕</button>
              </span>
            ))}
            <div className="row">
              <input placeholder="ATL-42" value={depRef} onChange={(e) => setDepRef(e.target.value)} />
              <button className="btn" disabled={!depRef} onClick={() => addDep.mutate(depRef)}>
                + блокирует
              </button>
            </div>
          </div>
          <div className="dep-col">
            <label>Заблокирована</label>
            {task.blocked_by.length === 0 && <span className="muted">—</span>}
            {task.blocked_by.map((r) => (
              <span key={r} className="chip warn">
                <span className="link" onClick={() => onOpenRef?.(r)}>{r}</span>
              </span>
            ))}
          </div>
        </div>}

        {pro && (
          <>
            <label>Связи</label>
            <div className="row wrap gap">
              {task.relations.length === 0 && <span className="muted small">—</span>}
              {task.relations.map((r) => (
                <span key={`${r.type}-${r.ref}`} className="chip">
                  <span className="muted small">{r.label}</span>{" "}
                  <span className="link" onClick={() => onOpenRef?.(r.ref)}>{r.ref}</span>
                  <button onClick={() => removeRelation.mutate({ ref: r.ref, type: r.type })}>✕</button>
                </span>
              ))}
            </div>
            <div className="row gap">
              <select value={relType} onChange={(e) => setRelType(e.target.value as "relates" | "duplicates")}>
                <option value="relates">связана с</option>
                <option value="duplicates">дублирует</option>
              </select>
              <input placeholder="ATL-42" value={relRef} onChange={(e) => setRelRef(e.target.value)} />
              <button className="btn" disabled={!relRef} onClick={() => addRelation.mutate()}>
                + связь
              </button>
            </div>
          </>
        )}

        {(task.mentioned_in_docs?.length ?? 0) > 0 && (
          <>
            <label>Упомянута в документах</label>
            <div className="row wrap gap">
              {task.mentioned_in_docs!.map((t, i) => (
                <span key={i} className="chip">
                  📄 {t}
                </span>
              ))}
            </div>
          </>
        )}

        <label>Вложения</label>
        {(attachments ?? []).map((a) => (
          <div key={a.id} className="row between attach-row">
            <span className="link" onClick={() => downloadAttachment(a.id, a.filename)}>
              📎 {a.filename} <span className="muted small">({Math.round(a.size / 1024) || 1} КБ)</span>
            </span>
            <button className="btn ghost xs" onClick={() => deleteFile.mutate(a.id)}>
              удалить
            </button>
          </div>
        ))}
        {attachments?.length === 0 && <span className="muted small">Нет файлов</span>}
        <div className="row gap" style={{ marginTop: 6 }}>
          <input
            type="file"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) uploadFile.mutate(f);
              e.target.value = "";
            }}
          />
        </div>

        <label>Комментарии</label>
        <div className="comments">
          {(comments ?? []).length === 0 && <span className="muted small">Пока нет комментариев</span>}
          {(comments ?? []).map((c) => (
            <div key={c.id} className="comment">
              <div className="row between">
                <b>{c.author?.name ?? "—"}</b>
                <span className="row gap">
                  <span className="muted small">{new Date(c.created_at).toLocaleString()}</span>
                  <button className="cmt-del" title="удалить" onClick={() => delComment.mutate(c.id)}>
                    ✕
                  </button>
                </span>
              </div>
              <div className="markdown comment-body">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>{c.body}</ReactMarkdown>
              </div>
            </div>
          ))}
        </div>
        <div className="comment-add">
          <textarea
            rows={2}
            placeholder="Написать комментарий… (@имя чтобы упомянуть, markdown)"
            value={commentText}
            onChange={(e) => setCommentText(e.target.value)}
          />
          <button className="btn primary" disabled={!commentText.trim()} onClick={() => addComment.mutate()}>
            Отправить
          </button>
        </div>

        <label>Активность</label>
        <div className="activity">
          {(activity ?? []).length === 0 && <span className="muted small">Пока пусто</span>}
          {(activity ?? []).map((a) => (
            <div key={a.id} className="activity-row">
              <span className="muted small">{new Date(a.created_at).toLocaleString()}</span>{" "}
              <b>{a.actor?.name ?? "—"}</b> <span className="act-kind">{a.kind}</span>{" "}
              {a.detail && <span className="muted">{a.detail}</span>}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
