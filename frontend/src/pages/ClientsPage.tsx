import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { Loading } from "../components/QueryState";
import type { Client } from "../api/types";

/** Список заказчиков: у кого сколько сайтов и где горит. */
export default function ClientsPage() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [showArchive, setShowArchive] = useState(false);
  const [error, setError] = useState("");

  const { data: clients, isLoading } = useQuery({
    queryKey: ["clients"],
    queryFn: () => api<Client[]>("/clients"),
  });

  const create = useMutation({
    mutationFn: () => api<Client>("/clients", { method: "POST", body: { name: name.trim() } }),
    onSuccess: () => {
      setName("");
      setError("");
      qc.invalidateQueries({ queryKey: ["clients"] });
    },
    onError: (e: Error) => setError(e.message),
  });

  if (isLoading) return <Loading />;

  const active = (clients ?? []).filter((c) => !c.is_archived);
  const archived = (clients ?? []).filter((c) => c.is_archived);

  const card = (c: Client) => (
    <Link key={c.id} to={`/clients/${c.id}`} className="project-tile">
      <div className="row between">
        <span className="tile-name">{c.name}</span>
        {!!c.overdue_tasks && <span className="chip tiny warn">{c.overdue_tasks} просрочено</span>}
      </div>
      <div className="muted small">{c.contact_person || "контактное лицо не указано"}</div>
      <div className="muted small">
        {c.projects_count} сайт(ов) · {c.open_tasks} задач в работе
      </div>
      {(c.phone || c.telegram) && (
        <div className="muted small">
          {[c.phone, c.telegram].filter(Boolean).join(" · ")}
        </div>
      )}
    </Link>
  );

  return (
    <div className="page">
      <h1>Клиенты</h1>
      <p className="muted">
        Заказчики и их сайты. Контакты здесь несекретные — пароли клиента живут в «Доступах»
        соответствующего проекта.
      </p>

      {isAdmin && (
        <div className="row gap" style={{ marginBottom: 14 }}>
          <input
            className="grow"
            placeholder="Название клиента, например «Пекарня Колосок»"
            value={name}
            onChange={(e) => setName(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && name.trim().length > 1 && create.mutate()}
          />
          <button
            className="btn primary"
            disabled={name.trim().length < 2 || create.isPending}
            onClick={() => create.mutate()}
          >
            + Клиент
          </button>
        </div>
      )}
      {error && <div className="error">{error}</div>}

      <div className="project-grid">
        {active.map(card)}
        {active.length === 0 && <div className="muted">Клиентов пока нет.</div>}
      </div>

      {archived.length > 0 && (
        <div className="tpl-section">
          <button className="btn ghost xs" onClick={() => setShowArchive((v) => !v)}>
            {showArchive ? "Скрыть архив" : `Архив (${archived.length})`}
          </button>
          {showArchive && <div className="project-grid archived">{archived.map(card)}</div>}
        </div>
      )}
    </div>
  );
}
