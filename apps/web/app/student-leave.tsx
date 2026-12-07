"use client";

import {type FormEvent, useEffect, useState} from "react";
import {type EmployeeLeave, type LeaveAction, type StudentLeave, type StudentLeaveInput, type createClient, leaveDecisionLabels, leaveKinds} from "@vedhansh/api-client";

import {encodeAttachment} from "./encode-attachment";

type Client = ReturnType<typeof createClient>;
type LeaveRow = StudentLeave | EmployeeLeave;
const person = (item: LeaveRow) => "student_name" in item ? item.student_name : item.employee_name;


export function LeavePanel({api, student, admin = false, guardian = false, employee = false}: {
  api: Client; student?: string; admin?: boolean; guardian?: boolean; employee?: boolean;
}) {
  const [rows, setRows] = useState<LeaveRow[]>();
  const [open, setOpen] = useState(false);
  const [review, setReview] = useState<LeaveRow>();
  const [filter, setFilter] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    (employee ? api.employeeLeave() : api.studentLeave(student)).then(items => { if (active) setRows(items); })
      .catch(error => { if (active) setError(error instanceof Error ? error.message : "Could not load leave requests."); });
    return () => { active = false; };
  }, [api, student, employee]);

  async function run(task: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await task();
      setOpen(false);
      setReview(undefined);
      setRows(await (employee ? api.employeeLeave() : api.studentLeave(student)));
    } catch (error) { setError(error instanceof Error ? error.message : "Could not save the leave request."); }
    finally { setBusy(false); }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!student && !employee) return;
    const data = new FormData(event.currentTarget);
    void run(async () => {
      const details = {kind: data.get("kind") as StudentLeaveInput["kind"], starts_on: String(data.get("starts")),
        ends_on: String(data.get("ends")), reason: String(data.get("reason"))};
      const file = data.get("attachment");
      const attachment = file instanceof File && file.name
        ? {attachment_name: file.name, attachment_data: await encodeAttachment(file)} : {};
      if (employee) await api.requestEmployeeLeave({...details, ...attachment});
      else if (student) await api.requestLeave({...details, ...attachment, student_id: student});
    });
  }

  function decide(event: FormEvent<HTMLFormElement>, request: LeaveRow) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const action = data.get("action") as LeaveAction;
    const note = String(data.get("note"));
    void run(() => employee ? api.decideEmployeeLeave(request.id, action, note) : api.decideLeave(request.id, action, note));
  }

  const unread = rows?.filter(row => row.unread_decision != null).length ?? 0;
  const visible = rows?.filter(item => !filter || item.status === filter);
  return <section className="card student-directory">
    <header className="directory-toolbar"><h2>{employee ? "Employee leave" : "Student leave"}</h2>
      {(guardian || employee) && <button className="primary" aria-expanded={open} disabled={busy}
        onClick={() => setOpen(!open)}>{open ? "Close form" : "Request leave"}</button>}
    </header>
    {unread > 0 && <p className="save-feedback" role="status">{unread} new leave {unread === 1 ? "decision" : "decisions"}</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {open && <form className="directory-add" onSubmit={submit}>
      <label>Leave type<select name="kind">{leaveKinds.map(kind => <option key={kind}>{kind}</option>)}</select></label>
      <label>Start date<input type="date" name="starts" required/></label>
      <label>End date<input type="date" name="ends" required/></label>
      <label className="announcement-details">Reason<textarea name="reason" maxLength={2000} rows={3} required/></label>
      <label>Supporting document (optional, up to 2 MB)
        <input type="file" name="attachment" accept=".pdf,.docx,.png,.jpg,.jpeg"/></label>
      <button className="primary" disabled={busy}>Submit request</button>
    </form>}
    {!rows && !error && <p role="status">Loading leave requests…</p>}
    {admin && !!rows?.length && <label>Status<select value={filter} onChange={event => setFilter(event.target.value)}>
      <option value="">All statuses</option>
      {["Pending", "Approved", "Rejected", "Cancellation requested", "Cancelled"].map(status => <option key={status}>{status}</option>)}
    </select></label>}
    {visible?.length === 0 && <p className="muted">{rows?.length ? "No requests match this status." : "No leave requests yet."}</p>}
    {!!visible?.length && <div className="directory-table-wrap"><table className="directory-table">
      <thead><tr>{admin && <th scope="col">{employee ? "Employee" : "Student"}</th>}<th scope="col">Type</th><th scope="col">Dates</th>
        <th scope="col">Status</th><th scope="col">Reason and decision</th><th scope="col">Action</th></tr></thead>
      <tbody>{visible.map(item => <tr key={item.id}>
        {admin && <td>{person(item)}</td>}<th scope="row">{item.kind}</th>
        <td>{item.starts_on} – {item.ends_on}</td><td>{item.status}
          {item.unread_decision && <div className="save-feedback">New · {leaveDecisionLabels[item.unread_decision]}</div>}
        </td>
        <td>{item.reason}{item.decision_note && <p className="muted">{item.decision_note}</p>}
          {item.attachment_name && <div><a href={"/api/school/" + (employee ? "employee" : "student") + "-leave-attachment?" + new URLSearchParams({leave_id: item.id})}>
            {item.attachment_name}</a></div>}</td>
        <td>{item.unread_decision_version != null && <button className="secondary" disabled={busy}
          onClick={() => {
            const version = item.unread_decision_version;
            if (version !== null) void run(() => api.markLeaveDecisionRead(item.id, version, employee));
          }}>
          Mark decision as read</button>}
          {admin && !("own_request" in item && item.own_request) && ["Pending", "Cancellation requested"].includes(item.status) && <button className="secondary"
          disabled={busy} onClick={() => setReview(item)}>Review</button>}
          {(guardian || ("own_request" in item && item.own_request)) && ["Pending", "Approved"].includes(item.status) && <button className="secondary" disabled={busy}
            onClick={() => void run(() => employee ? api.decideEmployeeLeave(item.id, "cancel") : api.decideLeave(item.id, "cancel"))}>
            {item.status === "Approved" ? "Request cancellation" : "Cancel request"}</button>}</td>
      </tr>)}</tbody>
    </table></div>}
    {review && <form className="directory-add" key={review.id} onSubmit={event => decide(event, review)}>
      <h3>{person(review)} · {review.kind} leave</h3>
      <label>Decision<select name="action">{review.status === "Pending" ? <>
        <option value="approve">Approve leave</option><option value="reject">Reject leave</option></> : <>
        <option value="approve_cancellation">Approve cancellation</option><option value="decline_cancellation">Keep leave approved</option></>}
      </select></label>
      <label className="announcement-details">Decision note<textarea name="note" rows={2} maxLength={1000}/></label>
      <button className="primary" disabled={busy}>Save decision</button>
      <button type="button" className="secondary" disabled={busy} onClick={() => setReview(undefined)}>Close review</button>
    </form>}
  </section>;
}
