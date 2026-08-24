import { useEffect, useState } from "react";
import { useOutletContext, useSearchParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../../api/client";
import type { Project, Task, User } from "../../api/types";
import TaskViews from "../../components/views/TaskViews";
import TaskModal from "../../components/TaskModal";
import { Loading } from "../../components/QueryState";

export default function BoardTab() {
  const project = useOutletContext<Project>();
  const [openRef, setOpenRef] = useState<string | null>(null);
  const [searchParams, setSearchParams] = useSearchParams();

  // диплинк из «Входящих»: /projects/KEY?task=KEY-42 открывает карточку
  useEffect(() => {
    const t = searchParams.get("task");
    if (t) {
      setOpenRef(t);
      searchParams.delete("task");
      setSearchParams(searchParams, { replace: true });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const { data: tasks, isLoading } = useQuery({
    queryKey: ["tasks", project.id],
    queryFn: () => api<Task[]>(`/tasks?project_id=${project.id}&limit=500`),
  });
  const { data: members } = useQuery({
    queryKey: ["members", project.id],
    queryFn: () => api<User[]>(`/projects/${project.id}/members`),
  });

  if (isLoading) return <Loading />;

  return (
    <div>
      <div className="row end" style={{ marginBottom: 10 }}>
        <NewTaskButton project={project} users={members ?? []} />
      </div>
      <TaskViews project={project} tasks={tasks ?? []} onOpen={setOpenRef} />
      {openRef && (
        <TaskModal
          taskRef={openRef}
          users={members ?? []}
          onClose={() => setOpenRef(null)}
          onOpenRef={setOpenRef}
        />
      )}
    </div>
  );
}

function NewTaskButton({ project, users }: { project: Project; users: User[] }) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [assignee, setAssignee] = useState("");

  const create = useMutation({
    mutationFn: () =>
      api<Task>("/tasks", {
        method: "POST",
        body: { project_id: project.id, title, assignee_id: assignee ? Number(assignee) : null },
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["tasks", project.id] });
      setOpen(false);
      setTitle("");
    },
  });

  if (!open) return <button className="btn primary" onClick={() => setOpen(true)}>+ Задача</button>;

  return (
    <div className="modal-backdrop" onClick={() => setOpen(false)}>
      <div className="modal small" onClick={(e) => e.stopPropagation()}>
        <h3>Новая задача — {project.key}</h3>
        <label>Заголовок</label>
        <input value={title} onChange={(e) => setTitle(e.target.value)} autoFocus />
        <label>Исполнитель</label>
        <select value={assignee} onChange={(e) => setAssignee(e.target.value)}>
          <option value="">—</option>
          {users.map((u) => (
            <option key={u.id} value={u.id}>
              {u.name}
            </option>
          ))}
        </select>
        <div className="row end gap">
          <button className="btn ghost" onClick={() => setOpen(false)}>Отмена</button>
          <button className="btn primary" disabled={!title} onClick={() => create.mutate()}>
            Создать
          </button>
        </div>
      </div>
    </div>
  );
}
