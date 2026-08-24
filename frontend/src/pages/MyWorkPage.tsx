import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import type { Task, User } from "../api/types";
import TaskViews from "../components/views/TaskViews";
import TaskModal from "../components/TaskModal";
import { Loading } from "../components/QueryState";

export default function MyWorkPage() {
  const { user } = useAuth();
  const [openRef, setOpenRef] = useState<string | null>(null);
  const [showDone, setShowDone] = useState(false);

  const { data: tasks, isLoading } = useQuery({
    queryKey: ["my-tasks", user?.id],
    queryFn: () => api<Task[]>(`/tasks?assignee_id=${user!.id}&limit=500`),
    enabled: !!user,
  });
  const { data: users } = useQuery({
    queryKey: ["users"],
    queryFn: () => api<User[]>("/users/directory"),
    enabled: !!user,
  });

  const visible = useMemo(
    () => (tasks ?? []).filter((t) => showDone || !t.status.is_done),
    [tasks, showDone]
  );

  if (isLoading) return <Loading />;

  return (
    <div className="page wide">
      <div className="row between">
        <h1>Моя работа</h1>
        <label className="row gap muted small" style={{ cursor: "pointer" }}>
          <input type="checkbox" checked={showDone} onChange={(e) => setShowDone(e.target.checked)} />
          показывать завершённые
        </label>
      </div>
      <p className="muted small">Все твои задачи по всем проектам. Доска доступна внутри проекта.</p>

      <TaskViews tasks={visible} onOpen={setOpenRef} />

      {openRef && (
        <TaskModal taskRef={openRef} users={users ?? []} onClose={() => setOpenRef(null)} onOpenRef={setOpenRef} />
      )}
    </div>
  );
}
