import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import type { Project, User } from "../api/types";

export default function AdminPage() {
  return (
    <div className="admin">
      <UsersPanel />
      <ProjectsPanel />
    </div>
  );
}

function UsersPanel() {
  const qc = useQueryClient();
  const { data: users } = useQuery({ queryKey: ["users"], queryFn: () => api<User[]>("/users") });
  const [form, setForm] = useState({ email: "", name: "", password: "", role: "member" });

  const create = useMutation({
    mutationFn: () => api<User>("/users", { method: "POST", body: form }),
    onSuccess: () => {
      setForm({ email: "", name: "", password: "", role: "member" });
      qc.invalidateQueries({ queryKey: ["users"] });
    },
  });
  const toggle = useMutation({
    mutationFn: (u: User) => api(`/users/${u.id}`, { method: "PATCH", body: { is_active: !u.is_active } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["users"] }),
  });

  return (
    <div className="card">
      <h2>Пользователи</h2>
      <table className="table">
        <thead>
          <tr>
            <th>Имя</th>
            <th>Почта</th>
            <th>Роль</th>
            <th>Активен</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {(users ?? []).map((u) => (
            <tr key={u.id}>
              <td>{u.name}</td>
              <td>{u.email}</td>
              <td>{u.role}</td>
              <td>{u.is_active ? "да" : "нет"}</td>
              <td>
                <button className="btn ghost" onClick={() => toggle.mutate(u)}>
                  {u.is_active ? "Деактивировать" : "Активировать"}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <h3>Новый пользователь</h3>
      <div className="row gap wrap">
        <input placeholder="Имя" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
        <input placeholder="Почта" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
        <input
          placeholder="Пароль"
          type="password"
          value={form.password}
          onChange={(e) => setForm({ ...form, password: e.target.value })}
        />
        <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
          <option value="member">member</option>
          <option value="admin">admin</option>
        </select>
        <button
          className="btn primary"
          disabled={!form.email || !form.name || !form.password}
          onClick={() => create.mutate()}
        >
          Создать
        </button>
      </div>
    </div>
  );
}

function ProjectsPanel() {
  const qc = useQueryClient();
  const { data: projects } = useQuery({ queryKey: ["projects"], queryFn: () => api<Project[]>("/projects") });
  const { data: users } = useQuery({ queryKey: ["users"], queryFn: () => api<User[]>("/users") });
  const [form, setForm] = useState({ key: "", name: "", mode: "simple" });

  const create = useMutation({
    mutationFn: () => api<Project>("/projects", { method: "POST", body: form }),
    onSuccess: () => {
      setForm({ key: "", name: "", mode: "simple" });
      qc.invalidateQueries({ queryKey: ["projects"] });
    },
  });

  return (
    <div className="card">
      <h2>Проекты</h2>
      {(projects ?? []).map((p) => (
        <ProjectRow key={p.id} project={p} users={users ?? []} />
      ))}

      <h3>Новый проект</h3>
      <div className="row gap">
        <input
          placeholder="Ключ (ATL)"
          value={form.key}
          onChange={(e) => setForm({ ...form, key: e.target.value.toUpperCase() })}
          style={{ width: 100 }}
        />
        <input placeholder="Название" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
        <select value={form.mode} onChange={(e) => setForm({ ...form, mode: e.target.value })}>
          <option value="simple">простой</option>
          <option value="pro">профессиональный</option>
        </select>
        <button className="btn primary" disabled={!form.key || !form.name} onClick={() => create.mutate()}>
          Создать
        </button>
      </div>
    </div>
  );
}

function ProjectRow({ project, users }: { project: Project; users: User[] }) {
  const qc = useQueryClient();
  const [uid, setUid] = useState("");
  const addMember = useMutation({
    mutationFn: () =>
      api(`/projects/${project.id}/members`, { method: "POST", body: { user_id: Number(uid) } }),
    onSuccess: () => {
      setUid("");
      qc.invalidateQueries({ queryKey: ["projects"] });
    },
  });
  return (
    <div className="project-row">
      <div className="row between">
        <b>
          {project.key} — {project.name}
        </b>
        <div className="row gap">
          <select value={uid} onChange={(e) => setUid(e.target.value)}>
            <option value="">+ участник</option>
            {users.map((u) => (
              <option key={u.id} value={u.id}>
                {u.name}
              </option>
            ))}
          </select>
          <button className="btn ghost" disabled={!uid} onClick={() => addMember.mutate()}>
            Добавить
          </button>
        </div>
      </div>
    </div>
  );
}
