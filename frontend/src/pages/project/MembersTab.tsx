import { useState } from "react";
import { useOutletContext } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import {
  PROJECT_ROLE_LABELS,
  type Project,
  type ProjectMember,
  type ProjectRole,
  type User,
} from "../../api/types";

export default function MembersTab() {
  const project = useOutletContext<Project>();
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const qc = useQueryClient();
  const [uid, setUid] = useState("");
  const [role, setRole] = useState<ProjectRole>("developer");

  const { data: members } = useQuery({
    queryKey: ["members", project.id],
    queryFn: () => api<ProjectMember[]>(`/projects/${project.id}/members`),
  });
  const { data: allUsers } = useQuery({
    queryKey: ["users"],
    queryFn: () => api<User[]>("/users"),
    enabled: isAdmin,
  });

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["members", project.id] });
    // доступы проекта зависят от ролей — их тоже надо перечитать
    qc.invalidateQueries({ queryKey: ["project-resources", project.id] });
  };

  const add = useMutation({
    mutationFn: () =>
      api(`/projects/${project.id}/members`, {
        method: "POST",
        body: { user_id: Number(uid), role },
      }),
    onSuccess: () => {
      setUid("");
      refresh();
    },
  });

  const changeRole = useMutation({
    mutationFn: ({ userId, next }: { userId: number; next: ProjectRole }) =>
      api(`/projects/${project.id}/members/${userId}`, { method: "PATCH", body: { role: next } }),
    onSuccess: refresh,
  });

  const removeMember = useMutation({
    mutationFn: (userId: number) =>
      api(`/projects/${project.id}/members/${userId}`, { method: "DELETE" }),
    onSuccess: refresh,
  });

  const memberIds = new Set((members ?? []).map((m) => m.id));

  return (
    <div className="card">
      <h3>Участники проекта</h3>
      <p className="muted small">
        Роль в проекте решает две вещи: кому шаблон раздаёт задачи и кто видит доступы проекта
        (домен, хостинг, админку) без отдельной выдачи прав.
      </p>
      <table className="table">
        <thead>
          <tr>
            <th>Имя</th>
            <th>Почта</th>
            <th>Роль в проекте</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {(members ?? []).map((m) => (
            <tr key={m.id}>
              <td>
                {m.name}
                {m.role === "admin" && <span className="chip tiny">админ</span>}
              </td>
              <td className="muted">{m.email}</td>
              <td>
                {isAdmin ? (
                  <select
                    value={m.project_role}
                    onChange={(e) =>
                      changeRole.mutate({ userId: m.id, next: e.target.value as ProjectRole })
                    }
                  >
                    {(Object.keys(PROJECT_ROLE_LABELS) as ProjectRole[]).map((r) => (
                      <option key={r} value={r}>
                        {PROJECT_ROLE_LABELS[r]}
                      </option>
                    ))}
                  </select>
                ) : (
                  PROJECT_ROLE_LABELS[m.project_role]
                )}
              </td>
              <td className="row end">
                {isAdmin && (
                  <button className="btn ghost xs" onClick={() => removeMember.mutate(m.id)}>
                    Убрать
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {members?.length === 0 && <div className="muted">Пока никого.</div>}

      {isAdmin && (
        <div className="row gap" style={{ marginTop: 12 }}>
          <select value={uid} onChange={(e) => setUid(e.target.value)}>
            <option value="">+ добавить участника</option>
            {(allUsers ?? [])
              .filter((u) => !memberIds.has(u.id))
              .map((u) => (
                <option key={u.id} value={u.id}>
                  {u.name} ({u.email})
                </option>
              ))}
          </select>
          <select value={role} onChange={(e) => setRole(e.target.value as ProjectRole)}>
            {(Object.keys(PROJECT_ROLE_LABELS) as ProjectRole[]).map((r) => (
              <option key={r} value={r}>
                {PROJECT_ROLE_LABELS[r]}
              </option>
            ))}
          </select>
          <button className="btn primary" disabled={!uid} onClick={() => add.mutate()}>
            Добавить
          </button>
        </div>
      )}
    </div>
  );
}
