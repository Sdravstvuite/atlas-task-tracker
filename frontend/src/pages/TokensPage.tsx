import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import type { ApiToken, TokenCreated } from "../api/types";

export default function TokensPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const { data: tokens } = useQuery({ queryKey: ["tokens"], queryFn: () => api<ApiToken[]>("/tokens") });

  const [name, setName] = useState("");
  const [scope, setScope] = useState("personal");
  const [created, setCreated] = useState<TokenCreated | null>(null);

  const create = useMutation({
    mutationFn: () => api<TokenCreated>("/tokens", { method: "POST", body: { name, scope } }),
    onSuccess: (d) => {
      setCreated(d);
      setName("");
      qc.invalidateQueries({ queryKey: ["tokens"] });
    },
  });
  const revoke = useMutation({
    mutationFn: (id: number) => api(`/tokens/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["tokens"] }),
  });

  return (
    <div className="card">
      <h2>API-токены для ИИ</h2>
      <p className="muted small">
        Токеном подключается любой MCP-клиент (ИИ-ассистент, скрипт). personal — доступ только к вашим задачам;
        admin (только для админов) — ко всем. Доступа к модулю доступов у токенов нет.
      </p>

      {created && (
        <div className="token-created">
          <b>Скопируйте токен — он показывается один раз:</b>
          <pre className="secret">{created.token}</pre>
          <button className="btn ghost" onClick={() => setCreated(null)}>
            Скрыть
          </button>
        </div>
      )}

      <div className="row gap">
        <input placeholder="Название" value={name} onChange={(e) => setName(e.target.value)} />
        <select value={scope} onChange={(e) => setScope(e.target.value)}>
          <option value="personal">personal</option>
          {user?.role === "admin" && <option value="admin">admin</option>}
        </select>
        <button className="btn primary" disabled={!name} onClick={() => create.mutate()}>
          Выпустить
        </button>
      </div>

      <table className="table">
        <thead>
          <tr>
            <th>Название</th>
            <th>Префикс</th>
            <th>Scope</th>
            <th>Использован</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {(tokens ?? []).map((t) => (
            <tr key={t.id}>
              <td>{t.name}</td>
              <td>
                <code>{t.token_prefix}…</code>
              </td>
              <td>{t.scope}</td>
              <td className="muted">{t.last_used_at ? new Date(t.last_used_at).toLocaleString() : "—"}</td>
              <td>
                <button className="btn ghost" onClick={() => revoke.mutate(t.id)}>
                  Отозвать
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
