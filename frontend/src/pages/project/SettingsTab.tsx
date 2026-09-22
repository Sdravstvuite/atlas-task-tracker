import { useState } from "react";
import { useNavigate, useOutletContext } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import type { Client, Project } from "../../api/types";

export default function SettingsTab() {
  const project = useOutletContext<Project>();
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [confirmKey, setConfirmKey] = useState("");
  const [error, setError] = useState("");

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["projects"] });
    qc.invalidateQueries({ queryKey: ["project", project.key] });
  };

  const { data: clients } = useQuery({
    queryKey: ["clients"],
    queryFn: () => api<Client[]>("/clients"),
  });

  const setClient = useMutation({
    // -1 снимает заказчика: проект становится внутренним
    mutationFn: (client_id: number) =>
      api(`/projects/${project.id}`, { method: "PATCH", body: { client_id } }),
    onSuccess: () => {
      refresh();
      qc.invalidateQueries({ queryKey: ["clients"] });
    },
  });

  const setMode = useMutation({
    mutationFn: (mode: "simple" | "pro") =>
      api(`/projects/${project.id}`, { method: "PATCH", body: { mode } }),
    onSuccess: refresh,
  });

  const setArchived = useMutation({
    mutationFn: (is_archived: boolean) =>
      api(`/projects/${project.id}`, { method: "PATCH", body: { is_archived } }),
    onSuccess: refresh,
  });

  const removeProject = useMutation({
    mutationFn: () => api(`/projects/${project.id}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["projects"] });
      navigate("/projects");
    },
    onError: (e: Error) => setError(e.message),
  });

  return (
    <>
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
            <tr>
              <td className="muted">Заказчик</td>
              <td>
                {isAdmin ? (
                  <select
                    value={project.client_id ? String(project.client_id) : ""}
                    onChange={(e) => setClient.mutate(Number(e.target.value || -1))}
                  >
                    <option value="">— внутренний проект —</option>
                    {(clients ?? []).map((c) => (
                      <option key={c.id} value={String(c.id)}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                ) : (
                  (clients ?? []).find((c) => c.id === project.client_id)?.name || "—"
                )}
              </td>
            </tr>
            <tr>
              <td className="muted">Состояние</td>
              <td>
                {project.is_archived ? "в архиве" : "активный"}
                {isAdmin && (
                  <button
                    className="btn ghost xs"
                    style={{ marginLeft: 10 }}
                    onClick={() => setArchived.mutate(!project.is_archived)}
                  >
                    {project.is_archived ? "вернуть в работу" : "в архив"}
                  </button>
                )}
              </td>
            </tr>
          </tbody>
        </table>
        <p className="muted small">
          Простой режим прячет вехи, оценки, зависимости, типы задач и Гант — минимум для обычной
          работы. Профессиональный открывает всё. Переключение не удаляет данные. Сданный сайт
          лучше отправлять в архив: он пропадает из списков, но задачи и доступы сохраняются.
        </p>
      </div>

      {isAdmin && (
        <div className="card danger-zone">
          <h3>Удалить проект</h3>
          <p className="muted small">
            Необратимо удалит проект со всеми задачами, комментариями, вехами и документами.
            Ресурсы доступов (домен, хостинг, админка) останутся в «Доступах» — пароли клиента
            сами по себе не пропадут. Для сданных проектов используйте архив.
          </p>
          <div className="row gap">
            <input
              className="grow"
              placeholder={`Введите ключ ${project.key} для подтверждения`}
              value={confirmKey}
              onChange={(e) => setConfirmKey(e.target.value.toUpperCase())}
            />
            <button
              className="btn danger"
              disabled={confirmKey !== project.key || removeProject.isPending}
              onClick={() => removeProject.mutate()}
            >
              Удалить навсегда
            </button>
          </div>
          {error && <div className="error">{error}</div>}
        </div>
      )}
    </>
  );
}
