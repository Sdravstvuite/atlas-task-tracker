import { NavLink, Outlet } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import type { Project } from "../api/types";

export default function AppLayout() {
  const { user, logout } = useAuth();
  const { data: projects } = useQuery({ queryKey: ["projects"], queryFn: () => api<Project[]>("/projects") });
  const { data: unread } = useQuery({
    queryKey: ["unread-count"],
    queryFn: () => api<{ count: number }>("/notifications/unread_count"),
    refetchInterval: 30000,
  });

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">Atlas</div>

        <nav className="side-nav">
          <NavLink to="/my" className="side-link">
            🗂 Моя работа
          </NavLink>
          <NavLink to="/inbox" className="side-link">
            <span className="row between">
              <span>🔔 Входящие</span>
              {!!unread?.count && <span className="badge">{unread.count}</span>}
            </span>
          </NavLink>
          <NavLink to="/projects" end className="side-link">
            📁 Проекты
          </NavLink>
        </nav>

        <div className="side-section">
          <div className="side-caption">Проекты</div>
          {(projects ?? [])
            .filter((p) => !p.is_archived)
            .map((p) => (
            <NavLink key={p.id} to={`/projects/${p.key}`} className="side-link sub">
              <span className="proj-key">{p.key}</span> {p.name}
            </NavLink>
          ))}
          {(projects ?? []).filter((p) => !p.is_archived).length === 0 && (
            <div className="muted small side-empty">Нет проектов</div>
          )}
        </div>

        <div className="side-section">
          <div className="side-caption">Ещё</div>
          <NavLink to="/clients" className="side-link">
            👤 Клиенты
          </NavLink>
          <NavLink to="/vault" className="side-link">
            🔐 Доступы
          </NavLink>
          <NavLink to="/docs" className="side-link">
            📄 Документы
          </NavLink>
          <NavLink to="/templates" className="side-link">
            🧩 Шаблоны
          </NavLink>
          <NavLink to="/tokens" className="side-link">
            🔑 Токены
          </NavLink>
          {user?.role === "admin" && (
            <NavLink to="/admin" className="side-link">
              ⚙ Админка
            </NavLink>
          )}
        </div>

        <div className="side-foot">
          <div className="muted small">
            {user?.name} · {user?.role}
          </div>
          <button className="btn ghost xs" onClick={logout}>
            Выйти
          </button>
        </div>
      </aside>

      <main className="workarea">
        <Outlet />
      </main>
    </div>
  );
}
