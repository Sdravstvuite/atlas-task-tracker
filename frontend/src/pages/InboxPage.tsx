import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import type { Notification } from "../api/types";
import { Loading } from "../components/QueryState";

const KIND_LABEL: Record<string, string> = {
  assigned: "назначил вам задачу",
  mentioned: "упомянул вас",
  commented: "прокомментировал",
};

export default function InboxPage() {
  const qc = useQueryClient();
  const navigate = useNavigate();

  const { data: items, isLoading } = useQuery({
    queryKey: ["notifications"],
    queryFn: () => api<Notification[]>("/notifications"),
  });

  const read = useMutation({
    mutationFn: (id: number) => api(`/notifications/${id}/read`, { method: "POST" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["notifications"] });
      qc.invalidateQueries({ queryKey: ["unread-count"] });
    },
  });
  const readAll = useMutation({
    mutationFn: () => api(`/notifications/read_all`, { method: "POST" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["notifications"] });
      qc.invalidateQueries({ queryKey: ["unread-count"] });
    },
  });

  function open(n: Notification) {
    if (!n.is_read) read.mutate(n.id);
    if (n.task_ref) {
      const key = n.task_ref.split("-")[0];
      navigate(`/projects/${key}?task=${n.task_ref}`);
    }
  }

  if (isLoading) return <Loading />;

  return (
    <div className="page">
      <div className="row between">
        <h1>Входящие</h1>
        <button className="btn ghost" onClick={() => readAll.mutate()}>
          Отметить всё прочитанным
        </button>
      </div>

      {items?.length === 0 && <div className="muted">Уведомлений нет 🎉</div>}
      {(items ?? []).map((n) => (
        <div key={n.id} className={`notif ${n.is_read ? "read" : "unread"}`} onClick={() => open(n)}>
          <div className="row between">
            <span>
              <b>{n.actor?.name ?? "—"}</b> {KIND_LABEL[n.kind] ?? n.kind}{" "}
              {n.task_ref && <span className="ref">{n.task_ref}</span>}
            </span>
            <span className="muted small">{new Date(n.created_at).toLocaleString()}</span>
          </div>
          {n.text && <div className="muted small notif-text">{n.text}</div>}
        </div>
      ))}
    </div>
  );
}
