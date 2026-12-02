import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { Link } from "react-router";
import { api, type Job } from "../api";
import { JOB_LABELS, JOB_PAGES } from "../jobs";

/** "Em andamento" list on every page, so work started elsewhere stays visible. */
export function ActiveJobs() {
  const [list, setList] = useState<Job[]>([]);

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = async () => {
      let next: Job[] = [];
      try {
        next = await api<Job[]>("/jobs?active=true&limit=10");
      } catch {
        next = [];
      }
      if (stopped) return;
      setList(next);
      timer = setTimeout(tick, next.length ? 3000 : 10000);
    };
    void tick();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, []);

  if (!list.length) return null;
  return (
    <section className="active-jobs" aria-label="Em andamento" role="status">
      <strong className="small">Em andamento</strong>
      <ul>
        {list.map((job) => {
          const label = JOB_LABELS[job.kind] ?? job.kind;
          const to = JOB_PAGES[job.kind];
          return (
            <li key={job.id}>
              <Loader2 size={14} className="spin" aria-hidden="true" />
              {to ? <Link to={to}>{label}</Link> : <span>{label}</span>}
              {job.progress > 0 && <span className="muted small">{Math.round(job.progress * 100)}%</span>}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
