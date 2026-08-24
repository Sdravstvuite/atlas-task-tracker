import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import type { CredentialMeta, CredentialReveal, Project, Resource } from "../api/types";

const TYPES = ["server", "domain", "hosting_account", "person", "service", "other"];
const SENSITIVE = /(pass|пароль|token|токен|secret|key)/i;

export default function VaultPage() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const qc = useQueryClient();
  const [openProject, setOpenProject] = useState<number | "none" | null>(null);

  const { data: resources } = useQuery({
    queryKey: ["resources"],
    queryFn: () => api<Resource[]>("/vault/resources"),
  });
  const { data: projects } = useQuery({
    queryKey: ["projects"],
    queryFn: () => api<Project[]>("/projects"),
  });

  // связи ресурс↔проект: тянем ресурсы каждого проекта (масштаб демо невелик)
  const { data: links } = useQuery({
    queryKey: ["project-resources-all", (projects ?? []).map((p) => p.id).join(",")],
    queryFn: async () => {
      const out: Record<number, number[]> = {};
      for (const p of projects ?? []) {
        const rs = await api<Resource[]>(`/vault/projects/${p.id}/resources`);
        out[p.id] = rs.map((r) => r.id);
      }
      return out;
    },
    enabled: !!projects && projects.length > 0,
  });

  const byProject = useMemo(() => {
    const res = resources ?? [];
    const grouped = new Set<number>();
    for (const ids of Object.values(links ?? {})) ids.forEach((id) => grouped.add(id));
    return {
      groups: (projects ?? []).map((p) => ({
        project: p,
        items: res.filter((r) => (links ?? {})[p.id]?.includes(r.id)),
      })),
      unlinked: res.filter((r) => !grouped.has(r.id)),
    };
  }, [resources, projects, links]);

  const [nType, setNType] = useState("server");
  const [nname, setNName] = useState("");
  const createRes = useMutation({
    mutationFn: () => api<Resource>("/vault/resources", { method: "POST", body: { type: nType, name: nname } }),
    onSuccess: () => {
      setNName("");
      qc.invalidateQueries({ queryKey: ["resources"] });
    },
  });
  const deleteRes = useMutation({
    mutationFn: (id: number) => api(`/vault/resources/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setOpenProject(null);
      qc.invalidateQueries({ queryKey: ["resources"] });
      qc.invalidateQueries({ queryKey: ["project-resources-all"] });
    },
  });

  return (
    <div className="vault">
      <div className="vault-list card">
        <h2>Модуль доступов</h2>
        <p className="muted small">
          Секреты по проектам. Раскрой проект → выбери ресурс → покажи и скопируй нужное.
          Пароли скрыты, но копируются. ИИ сюда доступа не имеет.
        </p>

        {byProject.groups.map(({ project, items }) => (
          <div key={project.id} className="proj-group">
            <div
              className="row between proj-head"
              style={{ cursor: "pointer" }}
              onClick={() => setOpenProject(openProject === project.id ? null : project.id)}
            >
              <b>
                {openProject === project.id ? "▼" : "▶"} {project.key} — {project.name}
              </b>
              <span className="muted small">{items.length}</span>
            </div>
            {openProject === project.id &&
              items.map((r) => (
                <ResourceBlock key={r.id} resource={r} isAdmin={isAdmin} onDelete={() => deleteRes.mutate(r.id)} />
              ))}
            {openProject === project.id && items.length === 0 && (
              <div className="muted small">К проекту ресурсы не привязаны.</div>
            )}
          </div>
        ))}

        {byProject.unlinked.length > 0 && (
          <div className="proj-group">
            <div
              className="row between proj-head"
              style={{ cursor: "pointer" }}
              onClick={() => setOpenProject(openProject === "none" ? null : "none")}
            >
              <b>{openProject === "none" ? "▼" : "▶"} Без проекта</b>
              <span className="muted small">{byProject.unlinked.length}</span>
            </div>
            {openProject === "none" &&
              byProject.unlinked.map((r) => (
                <ResourceBlock key={r.id} resource={r} isAdmin={isAdmin} onDelete={() => deleteRes.mutate(r.id)} />
              ))}
          </div>
        )}

        {(resources ?? []).length === 0 && <div className="muted">Пока пусто.</div>}

        {isAdmin && (
          <div className="new-res">
            <select value={nType} onChange={(e) => setNType(e.target.value)}>
              {TYPES.map((t) => (
                <option key={t}>{t}</option>
              ))}
            </select>
            <input placeholder="Название" value={nname} onChange={(e) => setNName(e.target.value)} />
            <button className="btn primary" disabled={!nname} onClick={() => createRes.mutate()}>
              + Ресурс
            </button>
          </div>
        )}
      </div>

      <div className="vault-detail" />
    </div>
  );
}

function ResourceBlock({
  resource,
  isAdmin,
  onDelete,
}: {
  resource: Resource;
  isAdmin: boolean;
  onDelete: () => void;
}) {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const { data: creds } = useQuery({
    queryKey: ["creds", resource.id],
    queryFn: () => api<CredentialMeta[]>(`/vault/resources/${resource.id}/credentials`),
    enabled: open,
  });
  const delCred = useMutation({
    mutationFn: (id: number) => api(`/vault/credentials/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["creds", resource.id] }),
  });

  return (
    <div className="res-item-block">
      <div className="row between" style={{ cursor: "pointer", paddingLeft: 14 }} onClick={() => setOpen((v) => !v)}>
        <span>
          <span className={`tag ${resource.type}`}>{resource.type}</span> {resource.name}
        </span>
        <span className="muted">{open ? "▲" : "▼"}</span>
      </div>
      {open && (
        <div className="res-creds" style={{ paddingLeft: 24 }}>
          {(creds ?? []).map((c) => (
            <CredentialRow key={c.id} cred={c} onDeleted={() => delCred.mutate(c.id)} isAdmin={isAdmin} />
          ))}
          {creds?.length === 0 && <div className="muted small">Секретов нет.</div>}
          {isAdmin && <AddCredential resourceId={resource.id} />}
        </div>
      )}
      {open && isAdmin && (
        <button className="btn ghost xs" style={{ marginLeft: 24 }} onClick={onDelete}>
          удалить ресурс
        </button>
      )}
    </div>
  );
}

function CredentialRow({ cred, isAdmin, onDeleted }: { cred: CredentialMeta; isAdmin: boolean; onDeleted: () => void }) {
  const [secret, setSecret] = useState<Record<string, unknown> | null>(null);
  const [shownKeys, setShownKeys] = useState<Set<string>>(new Set());
  const [copied, setCopied] = useState("");
  const reveal = useMutation({
    mutationFn: () => api<CredentialReveal>(`/vault/credentials/${cred.id}/reveal`),
    onSuccess: (d) => setSecret(d.secret),
  });

  const copy = (k: string, v: unknown) => {
    navigator.clipboard.writeText(String(v)).then(() => {
      setCopied(k);
      setTimeout(() => setCopied(""), 1200);
    });
  };
  const toggleShown = (k: string) =>
    setShownKeys((prev) => {
      const next = new Set(prev);
      if (next.has(k)) next.delete(k);
      else next.add(k);
      return next;
    });

  return (
    <div className="cred-row">
      <div className="row between">
        <b>{cred.label}</b>
        <span className="row gap">
          {!secret ? (
            <button className="btn ghost xs" onClick={() => reveal.mutate()}>
              Показать
            </button>
          ) : (
            <button
              className="btn ghost xs"
              onClick={() => {
                setSecret(null);
                setShownKeys(new Set());
              }}
            >
              Скрыть
            </button>
          )}
          {isAdmin && (
            <button
              className="btn ghost xs"
              title="удалить секрет"
              onClick={() => window.confirm(`Удалить секрет «${cred.label}»?`) && onDeleted()}
            >
              ✕
            </button>
          )}
        </span>
      </div>
      {secret && (
        <table className="secret-table">
          <tbody>
            {Object.entries(secret).map(([k, v]) => {
              const sensitive = SENSITIVE.test(k);
              const shown = !sensitive || shownKeys.has(k);
              return (
                <tr key={k}>
                  <td className="muted small">{k}</td>
                  <td className="secret-val">{shown ? String(v) : "••••••••"}</td>
                  <td className="row gap" style={{ whiteSpace: "nowrap" }}>
                    {sensitive && (
                      <button className="btn ghost xs" title="показать значение" onClick={() => toggleShown(k)}>
                        {shown ? "🙈" : "👁"}
                      </button>
                    )}
                    <button className="btn ghost xs" title="копировать" onClick={() => copy(k, v)}>
                      {copied === k ? "✓" : "📋"}
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </div>
  );
}

const FIELDS = [
  { key: "host", label: "Хост / IP", type: "text" },
  { key: "user", label: "Логин", type: "text" },
  { key: "password", label: "Пароль", type: "password" },
  { key: "api_token", label: "API-токен", type: "password" },
];

function AddCredential({ resourceId }: { resourceId: number }) {
  const qc = useQueryClient();
  const [label, setLabel] = useState("");
  const [vals, setVals] = useState<Record<string, string>>({});
  const [extra, setExtra] = useState("{}");
  const [asJson, setAsJson] = useState(false);
  const [json, setJson] = useState('{\n  "host": "",\n  "user": "",\n  "password": ""\n}');
  const [err, setErr] = useState<string | null>(null);

  const addCred = useMutation({
    mutationFn: () => {
      let secret: Record<string, unknown>;
      if (asJson) {
        try {
          secret = JSON.parse(json);
        } catch {
          throw new Error("Некорректный JSON секрета");
        }
      } else {
        secret = Object.fromEntries(Object.entries(vals).filter(([, v]) => v !== ""));
        try {
          Object.assign(secret, JSON.parse(extra || "{}"));
        } catch {
          throw new Error("Некорректный JSON в доп. полях");
        }
      }
      return api(`/vault/resources/${resourceId}/credentials`, { method: "POST", body: { label, secret } });
    },
    onSuccess: () => {
      setLabel("");
      setVals({});
      setExtra("{}");
      setErr(null);
      qc.invalidateQueries({ queryKey: ["creds", resourceId] });
    },
    onError: (e) => setErr((e as Error).message),
  });

  return (
    <div className="add-cred">
      <h4>Добавить секрет</h4>
      <label>Метка</label>
      <input value={label} onChange={(e) => setLabel(e.target.value)} placeholder="root SSH" />
      {!asJson ? (
        <>
          {FIELDS.map((f) => (
            <div key={f.key}>
              <label>{f.label}</label>
              <input
                type={f.type}
                value={vals[f.key] ?? ""}
                onChange={(e) => setVals((v) => ({ ...v, [f.key]: e.target.value }))}
              />
            </div>
          ))}
          <label>Доп. поля (JSON)</label>
          <textarea rows={2} value={extra} onChange={(e) => setExtra(e.target.value)} />
        </>
      ) : (
        <>
          <label>Секрет (JSON)</label>
          <textarea rows={6} value={json} onChange={(e) => setJson(e.target.value)} />
        </>
      )}
      <label className="muted small" style={{ cursor: "pointer" }}>
        <input type="checkbox" checked={asJson} onChange={(e) => setAsJson(e.target.checked)} /> режим JSON
      </label>
      {err && <div className="error">{err}</div>}
      <button className="btn primary" disabled={!label} onClick={() => addCred.mutate()}>
        Сохранить (зашифровать)
      </button>
    </div>
  );
}
