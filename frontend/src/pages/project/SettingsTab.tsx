import { useOutletContext } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import type { Project } from "../../api/types";

export default function SettingsTab() {
  const project = useOutletContext<Project>();
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const qc = useQueryClient();

  const setMode = useMutation({
    mutationFn: (mode: "simple" | "pro") => api(`/projects/${project.id}`, { method: "PATCH", body: { mode } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["projects"] }),
  });

  return (
    <div className="card">
      <h3>Настройки проекта</h3>
      <table className="table">
        <tbody>
          <tr>
            <td className="muted">Ключ</td>
            <td>
              <span className="proj-key">{project.key}</span>
            </td>
          </tr>
          <tr>
            <td className="muted">Название</td>
            <td>{project.name}</td>
          </tr>
          <tr>
            <td className="muted">Описание</td>
            <td>{project.description || "—"}</td>
          </tr>
          <tr>
            <td className="muted">Колонки доски</td>
            <td>{project.statuses.map((s) => s.name).join(" · ")}</td>
          </tr>
          <tr>
            <td className="muted">Режим</td>
            <td>
              {project.mode === "pro" ? "профессиональный" : "простой"}
              {isAdmin && (
                <button
                  className="btn ghost xs"
                  style={{ marginLeft: 10 }}
                  onClick={() => setMode.mutate(project.mode === "pro" ? "simple" : "pro")}
                >
                  переключить на {project.mode === "pro" ? "простой" : "профессиональный"}
                </button>
              )}
            </td>
          </tr>
        </tbody>
      </table>
      <p className="muted small">
        Простой режим прячет вехи, оценки, зависимости, типы задач и Гант — минимум для обычной работы.
        Профессиональный открывает всё. Переключение не удаляет данные.
      </p>
    </div>
  );
}
