import { Link, NavLink, Outlet, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../../api/client";
import type { Client, Project } from "../../api/types";
import { Loading } from "../../components/QueryState";

export default function ProjectPage() {
  const { key } = useParams();
  const { data: projects, isLoading } = useQuery({
    queryKey: ["projects"],
    queryFn: () => api<Project[]>("/projects"),
  });
  const { data: clients } = useQuery({
    queryKey: ["clients"],
    queryFn: () => api<Client[]>("/clients"),
  });

  if (isLoading) return <Loading />;
  const project = (projects ?? []).find((p) => p.key === key);
  if (!project) return <div className="page muted">Проект «{key}» не найден.</div>;
  const client = (clients ?? []).find((c) => c.id === project.client_id);

  return (
    <div className="project-workspace">
      <div className="project-header">
        <h1>
          <span className="proj-key big">{project.key}</span> {project.name}
          {project.is_archived && <span className="chip tiny">архив</span>}
        </h1>
        {client && (
          <div className="muted small">
            заказчик: <Link to={`/clients/${client.id}`}>{client.name}</Link>
            {client.contact_person && ` · ${client.contact_person}`}
            {client.phone && ` · ${client.phone}`}
          </div>
        )}
        <nav className="tabs">
          <NavLink end to={`/projects/${project.key}`} className="tab">
            Задачи
          </NavLink>
          {project.mode === "pro" && (
            <NavLink to={`/projects/${project.key}/milestones`} className="tab">
              Вехи
            </NavLink>
          )}
          <NavLink to={`/projects/${project.key}/members`} className="tab">
            Участники
          </NavLink>
          <NavLink to={`/projects/${project.key}/access`} className="tab">
            Доступы
          </NavLink>
          <NavLink to={`/projects/${project.key}/docs`} className="tab">
            Документы
          </NavLink>
          <NavLink to={`/projects/${project.key}/settings`} className="tab">
            Настройки
          </NavLink>
        </nav>
      </div>
      <div className="project-body">
        <Outlet context={project} />
      </div>
    </div>
  );
}
