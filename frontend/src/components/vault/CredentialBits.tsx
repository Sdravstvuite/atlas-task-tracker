/* Работа с секретами ресурса: показать/скрыть/скопировать и добавить новый.
   Общий кусок для страницы «Доступы» и вкладки доступов внутри проекта. */
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../../api/client";
import type { CredentialMeta, CredentialReveal } from "../../api/types";

const SENSITIVE = /(pass|пароль|token|токен|secret|key)/i;

export function CredentialRow({ cred, isAdmin, onDeleted }: { cred: CredentialMeta; isAdmin: boolean; onDeleted: () => void }) {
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

export function AddCredential({ resourceId }: { resourceId: number }) {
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
