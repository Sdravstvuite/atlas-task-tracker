import { useState } from "react";
import { useOutletContext } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../../api/client";
import { useAuth } from "../../auth/AuthContext";
import type { Project, User } from "../../api/types";

export default function MembersTab() {
  const project = useOutletContext<Project>();
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const qc = useQueryClient();
  const [uid, setUid] = useState("");

  const { data: members } = useQuery({
    queryKey: ["members", project.id],
    queryFn: () => api<User[]>(`/projects/${project.id}/members`),
  });
  const { data: allUsers } = useQuery({
    queryKey: ["users"],
    queryFn: () => api<User[]>("/users"),
    enabled: isAdmin,
  });

  const add = useMutation({
    mutationFn: () =>
      api(`/projects/${project.id}/members`, { method: "POST", body: { user_id: Number(uid) } }),
    onSuccess: () => {
      setUid("");
      qc.invalidateQueries({ queryKey: ["members", project.id] });
    },
  });

  const memberIds = new Set((members ?? []).map((m) => m.id));

  return (
    <div className="card">
      <h3>Участники проекта</h3>
      <table className="table">
        <thead>
          <tr>
            <th>Имя</th>
            <th>Почта</th>
            <th>Роль</th>
          </tr>
        </thead>
        <tbody>
          {(members ?? []).map((m) => (
            <tr key={m.id}>
              <td>{m.name}</td>
              <td className="muted">{m.email}</td>
              <td>{m.role}</td>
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
          <button className="btn primary" disabled={!uid} onClick={() => add.mutate()}>
            Добавить
          </button>
        </div>
      )}
    </div>
  );
}
