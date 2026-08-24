import { useState } from "react";
import { useOutletContext } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../../api/client";
import type { Milestone, Project } from "../../api/types";

export default function MilestonesTab() {
  const project = useOutletContext<Project>();
  const qc = useQueryClient();
  const [name, setName] = useState("");
  const [due, setDue] = useState("");

  const { data: milestones } = useQuery({
    queryKey: ["milestones", project.id],
    queryFn: () => api<Milestone[]>(`/projects/${project.id}/milestones`),
  });

  const create = useMutation({
    mutationFn: () =>
      api(`/projects/${project.id}/milestones`, {
        method: "POST",
        body: { name, due_date: due || null },
      }),
    onSuccess: () => {
      setName("");
      setDue("");
      qc.invalidateQueries({ queryKey: ["milestones", project.id] });
    },
  });

  const toggle = useMutation({
    mutationFn: (m: Milestone) =>
      api(`/milestones/${m.id}`, { method: "PATCH", body: { is_closed: !m.is_closed } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["milestones", project.id] }),
  });

  const del = useMutation({
    mutationFn: (id: number) => api(`/milestones/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["milestones", project.id] }),
  });

  return (
    <div className="card">
      <h3>Вехи проекта</h3>
      {(milestones ?? []).map((m) => {
        const pct = m.total_points > 0 ? Math.round((m.done_points / m.total_points) * 100) : m.total_tasks > 0 ? Math.round((m.done_tasks / m.total_tasks) * 100) : 0;
        return (
          <div key={m.id} className="milestone-row">
            <div className="row between">
              <div>
                <b>{m.name}</b>{" "}
                {m.is_closed && <span className="chip tiny">закрыта</span>}
                {m.due_date && <span className="muted small"> · до {m.due_date}</span>}
              </div>
              <div className="row gap">
                <button className="btn ghost xs" onClick={() => toggle.mutate(m)}>
                  {m.is_closed ? "открыть" : "закрыть"}
                </button>
                <button className="btn ghost xs" onClick={() => del.mutate(m.id)}>
                  удалить
                </button>
              </div>
            </div>
            <div className="progress">
              <div className="progress-bar" style={{ width: `${pct}%` }} />
              <span className="progress-text">
                {pct}% · задачи {m.done_tasks}/{m.total_tasks} · points {m.done_points}/{m.total_points}
              </span>
            </div>
          </div>
        );
      })}
      {milestones?.length === 0 && <div className="muted">Вех пока нет.</div>}

      <h4 style={{ marginTop: 16 }}>Новая веха</h4>
      <div className="row gap wrap">
        <input placeholder="Название" value={name} onChange={(e) => setName(e.target.value)} />
        <input type="date" value={due} onChange={(e) => setDue(e.target.value)} />
        <button className="btn primary" disabled={!name} onClick={() => create.mutate()}>
          Создать
        </button>
      </div>
    </div>
  );
}
