"use client";

import {useEffect, useState} from "react";
import {attendanceLabels, type AttendanceStatus, type EmployeeAttendanceRow, type createClient} from "@vedhansh/api-client";

export function EmployeeAttendance({api, admin}: {api: ReturnType<typeof createClient>; admin: boolean}) {
  const [day, setDay] = useState(() => new Date().toLocaleDateString("sv-SE"));
  const [rows, setRows] = useState<EmployeeAttendanceRow[]>();
  const [changes, setChanges] = useState<Record<string, AttendanceStatus>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  useEffect(() => {
    if (!day) return;
    let active = true;
    api.employeeAttendance(day).then(items => { if (active) setRows(items); })
      .catch(error => { if (active) setError(error instanceof Error ? error.message : "Could not load attendance."); });
    return () => { active = false; };
  }, [api, day]);

  async function save() {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api.markEmployeeAttendance(day, changes);
      setRows(await api.employeeAttendance(day));
      setChanges({});
      setNotice("Employee attendance saved.");
    } catch (error) { setError(error instanceof Error ? error.message : "Could not save attendance."); }
    finally { setBusy(false); }
  }

  return <section className="card student-directory">
    <h2>{admin ? "Employee attendance" : "My attendance"}</h2>
    <label>Date<input type="date" value={day} disabled={busy} onChange={event => {
      setDay(event.target.value); setRows(undefined); setChanges({}); setError(""); setNotice("");
    }}/></label>
    {!!error && <p className="error" role="alert">{error}</p>}
    {!!notice && <p className="save-feedback" role="status">{notice}</p>}
    {day && !rows && !error && <p role="status">Loading attendance…</p>}
    {rows?.length === 0 && <p className="muted">No employees found.</p>}
    {!!rows?.length && <div className="directory-table-wrap"><table className="directory-table">
      <thead><tr><th scope="col">Employee</th><th scope="col">Status</th></tr></thead>
      <tbody>{rows.map(row => <tr key={row.id}><th scope="row">{row.name}</th><td>
        {admin ? <select aria-label={"Attendance for " + row.name} value={changes[row.id] ?? row.status ?? ""} disabled={busy}
          onChange={event => {
            const value = event.target.value as AttendanceStatus;
            setChanges(current => {
              const next = {...current};
              if (value === row.status) delete next[row.id];
              else next[row.id] = value;
              return next;
            });
          }}>
          <option value="" disabled>Unmarked</option>
          {Object.entries(attendanceLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select> : row.status ? attendanceLabels[row.status] : "Unmarked"}
        {row.approved_leave && !changes[row.id] && <div className="muted">Approved leave request</div>}
      </td></tr>)}</tbody>
    </table></div>}
    {admin && <button className="primary" disabled={busy || !Object.keys(changes).length}
      onClick={() => void save()}>Save attendance</button>}
  </section>;
}
