import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import type { Project, Task } from "../api/types";
import { Loading } from "../components/QueryState";
import NewProjectModal from "../components/NewProjectModal";

function today(): string {
  return new Date().toISOString().slice(0, 10);
}

export default function HomePage() {
  const { user } = useAuth();
  const [creating, setCreating] = useState(false);
  const { data: projects, isLoading } = useQuery({
    queryKey: ["projects"],
    queryFn: () => api<Project[]>("/projects"),
  });
  const { data: myTasks } = useQuery({
    queryKey: ["my-tasks", user?.id],
    queryFn: () => api<Task[]>(`/tasks?assignee_id=${user!.id}&limit=500`),
    enabled: !!user,
  });

  const summary = useMemo(() => {
    const open = (myTasks ?? []).filter((t) => !t.status.is_done);
    const t = today();
    return {
      open: open.length,
      overdue: open.filter((x) => x.due_date && x.due_date < t).length,
      today: open.filter((x) => x.due_date === t).length,
    };
  }, [myTasks]);

  if (isLoading) return <Loading />;

  return (
    <div className="page">
      <h1>Привет, {user?.name}</h1>

      <div className="summary-row">
        <Link to="/my" className="stat-card">
          <div className="stat-num">{summary.open}</div>
          <div className="muted">Мои открытые</div>
        </Link>
        <Link to="/my" className={`stat-card ${summary.overdue ? "danger" : ""}`}>
          <div className="stat-num">{summary.overdue}</div>
          <div className="muted">Просрочено</div>
        </Link>
        <Link to="/my" className="stat-card">
          <div className="stat-num">{summary.today}</div>
          <div className="muted">На сегодня</div>
        </Link>
      </div>

      <div className="row between">
        <h2>Проекты</h2>
        {user?.role === "admin" && (
          <button className="btn primary" onClick={() => setCreating(true)}>
            + Новый проект
          </button>
        )}
      </div>
      <div className="project-grid">
        {(projects ?? []).map((p) => (
          <Link key={p.id} to={`/projects/${p.key}`} className="project-tile">
            <div className="row between">
              <span className="proj-key big">{p.key}</span>
            </div>
            <div className="tile-name">{p.name}</div>
            <div className="muted small">{p.description || "—"}</div>
          </Link>
        ))}
        {projects?.length === 0 && <div className="muted">Проектов нет.</div>}
      </div>

      {creating && <NewProjectModal onClose={() => setCreating(false)} />}
    </div>
  );
}
