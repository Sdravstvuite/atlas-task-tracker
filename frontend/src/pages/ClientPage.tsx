import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { Loading } from "../components/QueryState";
import NewProjectModal from "../components/NewProjectModal";
import type { Client, Project, ProjectStats, Resource } from "../api/types";

const FIELDS: { key: keyof Client; label: string; placeholder: string }[] = [
  { key: "contact_person", label: "Контактное лицо", placeholder: "Ирина, директор" },
  { key: "phone", label: "Телефон", placeholder: "+7 900 000-00-00" },
  { key: "telegram", label: "Телеграм", placeholder: "@username" },
  { key: "email", label: "Почта", placeholder: "client@example.com" },
];

/** Карточка заказчика: контакты, его сайты и доступы по ним. */
export default function ClientPage() {
  const { id } = useParams();
  const clientId = Number(id);
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [draft, setDraft] = useState<Client | null>(null);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");
  const [creating, setCreating] = useState(false);

  const { data: client, isLoading } = useQuery({
    queryKey: ["client", clientId],
    queryFn: () => api<Client>(`/clients/${clientId}`),
  });
  const { data: projects } = useQuery({
    queryKey: ["client-projects", clientId],
    queryFn: () => api<Project[]>(`/clients/${clientId}/projects`),
  });
  const { data: stats } = useQuery({
    queryKey: ["project-stats"],
    queryFn: () => api<Record<string, ProjectStats>>("/projects/stats"),
  });
  const { data: resources } = useQuery({
    queryKey: ["client-resources", clientId, (projects ?? []).map((p) => p.id).join(",")],
    queryFn: async () => {
      const lists = await Promise.all(
        (projects ?? []).map(async (p) => {
          const rows = await api<Resource[]>(`/vault/projects/${p.id}/resources`);
          return rows.map((r) => ({ ...r, project: p }));
        })
      );
      return lists.flat();
    },
    enabled: !!projects?.length,
  });

  useEffect(() => setDraft(client ? { ...client } : null), [client]);

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ["client", clientId] });
    qc.invalidateQueries({ queryKey: ["clients"] });
  };

  const save = useMutation({
    mutationFn: () =>
      api<Client>(`/clients/${clientId}`, {
        method: "PATCH",
        body: {
          name: draft!.name,
          contact_person: draft!.contact_person,
          phone: draft!.phone,
          telegram: draft!.telegram,
          email: draft!.email,
          notes: draft!.notes,
        },
      }),
    onSuccess: () => {
      invalidate();
      setSaved(true);
    },
    onError: (e: Error) => setError(e.message),
  });

  const setArchived = useMutation({
    mutationFn: (is_archived: boolean) =>
      api(`/clients/${clientId}`, { method: "PATCH", body: { is_archived } }),
    onSuccess: invalidate,
  });

  const remove = useMutation({
    mutationFn: () => api(`/clients/${clientId}`, { method: "DELETE" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["clients"] });
      qc.invalidateQueries({ queryKey: ["projects"] });
      navigate("/clients");
    },
    onError: (e: Error) => setError(e.message),
  });

  if (isLoading) return <Loading />;
  if (!client || !draft) return <div className="page muted">Клиент не найден.</div>;

  return (
    <div className="page">
      <div className="row between">
        <h1>
          {client.name}
          {client.is_archived && <span className="chip tiny">архив</span>}
        </h1>
        {isAdmin && (
          <div className="row gap">
            <button className="btn primary" onClick={() => setCreating(true)}>
              + Новый сайт клиенту
            </button>
            <button className="btn ghost" onClick={() => setArchived.mutate(!client.is_archived)}>
              {client.is_archived ? "вернуть из архива" : "в архив"}
            </button>
          </div>
        )}
      </div>

      <div className="client-layout">
        <div className="card">
          <h3>Контакты</h3>
          <div className="form-grid">
            <label className="span2">
              Название
              <input
                value={draft.name}
                disabled={!isAdmin}
                onChange={(e) => setDraft({ ...draft, name: e.target.value })}
              />
            </label>
            {FIELDS.map((f) => (
              <label key={f.key}>
                {f.label}
                <input
                  value={(draft[f.key] as string) ?? ""}
                  placeholder={f.placeholder}
                  disabled={!isAdmin}
                  onChange={(e) => setDraft({ ...draft, [f.key]: e.target.value })}
                />
              </label>
            ))}
          </div>
          <label>
            Заметки (как работаем, кто принимает решения, особенности оплаты)
            <textarea
              rows={4}
              value={draft.notes}
              disabled={!isAdmin}
              onChange={(e) => setDraft({ ...draft, notes: e.target.value })}
            />
          </label>
          {error && <div className="error">{error}</div>}
          {saved && <div className="muted small">Сохранено.</div>}
          {isAdmin && (
            <div className="row gap" style={{ marginTop: 10 }}>
              <button className="btn primary" onClick={() => save.mutate()}>
                Сохранить
              </button>
              <button
                className="btn ghost"
                onClick={() =>
                  window.confirm(
                    `Удалить карточку клиента «${client.name}»? Проекты и доступы останутся, но потеряют заказчика.`
                  ) && remove.mutate()
                }
              >
                Удалить карточку
              </button>
            </div>
          )}
        </div>

        <div className="card">
          <h3>Сайты клиента</h3>
          {(projects ?? []).map((p) => {
            const s = stats?.[String(p.id)];
            const pct = s && s.total ? Math.round((s.done / s.total) * 100) : 0;
            return (
              <div key={p.id} className="client-project">
                <div className="row between">
                  <Link to={`/projects/${p.key}`}>
                    <span className="proj-key">{p.key}</span> {p.name}
                  </Link>
                  {p.is_archived && <span className="chip tiny">архив</span>}
                </div>
                {s && s.total > 0 && (
                  <>
                    <div className="tile-bar">
                      <div className="tile-bar-fill" style={{ width: `${pct}%` }} />
                    </div>
                    <div className="muted small">
                      {s.done} из {s.total} готово
                      {!!s.overdue && ` · ${s.overdue} просрочено`}
                    </div>
                  </>
                )}
              </div>
            );
          })}
          {projects?.length === 0 && <div className="muted">Пока ни одного сайта.</div>}

          <h3 style={{ marginTop: 18 }}>Доступы по сайтам</h3>
          <p className="muted small">
            Что заведено в «Доступах» проектов этого клиента. Сами логины и пароли открываются
            внутри проекта — по вашим правам.
          </p>
          {(resources ?? []).map((r) => (
            <div key={r.id} className="row between client-res">
              <span>
                <span className={`tag ${r.type}`}>{r.type}</span> {r.name}
              </span>
              <Link className="muted small" to={`/projects/${r.project.key}/access`}>
                {r.project.key}
              </Link>
            </div>
          ))}
          {!resources?.length && <div className="muted small">Доступов пока нет.</div>}
        </div>
      </div>

      {creating && (
        <NewProjectModal
          onClose={() => setCreating(false)}
          clientId={client.id}
          clientName={client.name}
        />
      )}
    </div>
  );
}
