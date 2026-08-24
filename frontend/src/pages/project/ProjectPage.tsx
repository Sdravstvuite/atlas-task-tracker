import { NavLink, Outlet, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../../api/client";
import type { Project } from "../../api/types";
import { Loading } from "../../components/QueryState";

export default function ProjectPage() {
  const { key } = useParams();
  const { data: projects, isLoading } = useQuery({
    queryKey: ["projects"],
    queryFn: () => api<Project[]>("/projects"),
  });

  if (isLoading) return <Loading />;
  const project = (projects ?? []).find((p) => p.key === key);
  if (!project) return <div className="page muted">Проект «{key}» не найден.</div>;

  return (
    <div className="project-workspace">
      <div className="project-header">
        <h1>
          <span className="proj-key big">{project.key}</span> {project.name}
        </h1>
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
