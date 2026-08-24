import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import type { CredentialMeta, CredentialReveal, Grant, Resource, User } from "../api/types";

const TYPES = ["server", "domain", "hosting_account", "person", "service", "other"];

export default function VaultPage() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const qc = useQueryClient();
  const [selected, setSelected] = useState<number | null>(null);

  const { data: resources } = useQuery({
    queryKey: ["resources"],
    queryFn: () => api<Resource[]>("/vault/resources"),
  });

  const [nType, setNType] = useState("server");
  const [nname, setNName] = useState("");
  const createRes = useMutation({
    mutationFn: () => api<Resource>("/vault/resources", { method: "POST", body: { type: nType, name: nname } }),
    onSuccess: () => {
      setNName("");
      qc.invalidateQueries({ queryKey: ["resources"] });
    },
  });

  return (
    <div className="vault">
      <div className="vault-list card">
        <h2>Модуль доступов</h2>
        <p className="muted small">
          Централизованное хранилище серверов, доменов, аккаунтов и людей. Секреты шифруются;
          ИИ сюда доступа не имеет.
        </p>
        {(resources ?? []).map((r) => (
          <div
            key={r.id}
            className={`res-item ${selected === r.id ? "active" : ""}`}
            onClick={() => setSelected(r.id)}
          >
            <span className={`tag ${r.type}`}>{r.type}</span> {r.name}
          </div>
        ))}
        {resources?.length === 0 && <div className="muted">Пока пусто.</div>}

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

      <div className="vault-detail">
        {selected ? (
          <ResourceDetail resourceId={selected} isAdmin={isAdmin} />
        ) : (
          <div className="muted center">Выберите ресурс слева</div>
        )}
      </div>
    </div>
  );
}

function ResourceDetail({ resourceId, isAdmin }: { resourceId: number; isAdmin: boolean }) {
  const qc = useQueryClient();
  const { data: creds } = useQuery({
    queryKey: ["creds", resourceId],
    queryFn: () => api<CredentialMeta[]>(`/vault/resources/${resourceId}/credentials`),
  });

  const [label, setLabel] = useState("");
  const [json, setJson] = useState('{\n  "host": "",\n  "user": "",\n  "password": ""\n}');
  const [err, setErr] = useState<string | null>(null);
  const addCred = useMutation({
    mutationFn: () => {
      let secret: unknown;
      try {
        secret = JSON.parse(json);
      } catch {
        throw new Error("Некорректный JSON секрета");
      }
      return api(`/vault/resources/${resourceId}/credentials`, {
        method: "POST",
        body: { label, secret },
      });
    },
    onSuccess: () => {
      setLabel("");
      setErr(null);
      qc.invalidateQueries({ queryKey: ["creds", resourceId] });
    },
    onError: (e) => setErr((e as Error).message),
  });

  return (
    <div className="card">
      <h3>Секреты ресурса</h3>
      {(creds ?? []).map((c) => (
        <CredentialRow key={c.id} cred={c} />
      ))}
      {creds?.length === 0 && <div className="muted">Секретов нет.</div>}

      {isAdmin && (
        <div className="add-cred">
          <h4>Добавить секрет</h4>
          <label>Метка</label>
          <input value={label} onChange={(e) => setLabel(e.target.value)} placeholder="root SSH" />
          <label>Секрет (JSON)</label>
          <textarea rows={6} value={json} onChange={(e) => setJson(e.target.value)} />
          {err && <div className="error">{err}</div>}
          <button className="btn primary" disabled={!label} onClick={() => addCred.mutate()}>
            Сохранить (зашифровать)
          </button>
        </div>
      )}

      {isAdmin && <GrantEditor resourceId={resourceId} />}
    </div>
  );
}

function CredentialRow({ cred }: { cred: CredentialMeta }) {
  const [secret, setSecret] = useState<Record<string, unknown> | null>(null);
  const reveal = useMutation({
    mutationFn: () => api<CredentialReveal>(`/vault/credentials/${cred.id}/reveal`),
    onSuccess: (d) => setSecret(d.secret),
  });
  return (
    <div className="cred-row">
      <div className="row between">
        <b>{cred.label}</b>
        {!secret ? (
          <button className="btn ghost" onClick={() => reveal.mutate()}>
            Показать
          </button>
        ) : (
          <button className="btn ghost" onClick={() => setSecret(null)}>
            Скрыть
          </button>
        )}
      </div>
      {secret && <pre className="secret">{JSON.stringify(secret, null, 2)}</pre>}
    </div>
  );
}

function GrantEditor({ resourceId }: { resourceId: number }) {
  const qc = useQueryClient();
  const { data: grants } = useQuery({
    queryKey: ["grants", resourceId],
    queryFn: () => api<Grant[]>(`/access/resources/${resourceId}/grants`),
  });
  const { data: users } = useQuery({ queryKey: ["users"], queryFn: () => api<User[]>("/users") });
  const [uid, setUid] = useState("");
  const [perm, setPerm] = useState("read");

  const grant = useMutation({
    mutationFn: () =>
      api(`/access/resources/${resourceId}/grants`, {
        method: "POST",
        body: { user_id: Number(uid), permission: perm },
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["grants", resourceId] }),
  });
  const revoke = useMutation({
    mutationFn: (userId: number) =>
      api(`/access/resources/${resourceId}/grants/${userId}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["grants", resourceId] }),
  });

  const nameOf = (id: number) => users?.find((u) => u.id === id)?.name ?? `#${id}`;

  return (
    <div className="grants">
      <h4>Доступ (кто видит ресурс)</h4>
      {(grants ?? []).map((g) => (
        <div key={g.id} className="row between grant-row">
          <span>
            {nameOf(g.user_id)} — <b>{g.permission}</b>
          </span>
          <button className="btn ghost" onClick={() => revoke.mutate(g.user_id)}>
            Отозвать
          </button>
        </div>
      ))}
      <div className="row gap">
        <select value={uid} onChange={(e) => setUid(e.target.value)}>
          <option value="">— пользователь —</option>
          {users?.map((u) => (
            <option key={u.id} value={u.id}>
              {u.name}
            </option>
          ))}
        </select>
        <select value={perm} onChange={(e) => setPerm(e.target.value)}>
          <option value="read">read</option>
          <option value="manage">manage</option>
        </select>
        <button className="btn" disabled={!uid} onClick={() => grant.mutate()}>
          Выдать
        </button>
      </div>
    </div>
  );
}
