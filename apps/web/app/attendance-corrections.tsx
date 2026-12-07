"use client";

import {type FormEvent, useEffect, useState} from "react";
import {attendanceLabels, type AttendanceCorrection, type CorrectionState, type createClient} from "@vedhansh/api-client";

type Client = ReturnType<typeof createClient>;
const errorText = (error: unknown) => error instanceof Error ? error.message : "Please try again.";
const states: Record<CorrectionState, string> = {pending: "Pending", approved: "Approved", rejected: "Rejected"};

export function CorrectionsPanel({api, admin, revision, onReview}: {
  api: Client; admin: boolean; revision: number; onReview: () => void;
}) {
  const [state, setState] = useState<CorrectionState>("pending");
  const [page, setPage] = useState<{items: AttendanceCorrection[]; total: number}>();
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const current = page?.items.find(row => row.id === selected);

  useEffect(() => {
    let active = true;
    api.attendanceCorrections(state, offset).then(data => {
      if (!active) return;
      if (offset > 0 && offset >= data.total) setOffset(Math.max(0, Math.floor((data.total - 1) / 10) * 10));
      else setPage(data);
    }).catch(error => { if (active) setError(errorText(error)); });
    return () => { active = false; };
  }, [api, state, offset, revision]);

  function goTo(next: number) {
    setOffset(next);
    setSelected("");
    setPage(undefined);
    setError("");
    setNotice("");
  }

  async function review(event: FormEvent<HTMLFormElement>, row: AttendanceCorrection) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const submitter = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
    const decision = submitter?.value === "rejected" ? "rejected" : "approved";
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api.reviewAttendanceCorrection(row.id, decision, String(values.get("note")));
      setSelected("");
      setNotice(decision === "approved" ? "Correction approved and attendance updated." : "Correction rejected.");
      onReview();
    } catch (error) { setError(errorText(error)); }
    finally { setBusy(false); }
  }

  return <section className="card student-directory">
    <header className="directory-toolbar"><h2>{admin ? "Correction requests" : "My correction requests"}</h2>
      <label>Status<select value={state} disabled={busy} onChange={event => {
        setState(event.target.value as CorrectionState); goTo(0);
      }}>{Object.entries(states).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
    </header>
    {error && <p className="error" role="alert">{error}</p>}
    {notice && <p className="save-feedback" role="status">{notice}</p>}
    {!page && !error && <p role="status">Loading requests…</p>}
    {page?.total === 0 && <p className="muted">No {states[state].toLowerCase()} requests.</p>}
    {!!page?.items.length && <div className="directory-table-wrap" role="region" aria-label="Attendance correction requests" tabIndex={0}>
      <table className="directory-table"><thead><tr><th scope="col">Student</th><th scope="col">Register</th><th scope="col">Date</th>
        <th scope="col">Original</th><th scope="col">Requested</th><th scope="col">Action</th></tr></thead>
        <tbody>{page.items.map(row => <tr key={row.id}><th scope="row">{row.student_name}</th><td>{row.subject ?? "Daily"}</td>
          <td>{row.day}</td><td>{attendanceLabels[row.previous_status]}</td><td>{attendanceLabels[row.proposed_status]}</td>
          <td><button className="secondary" disabled={busy} aria-expanded={selected === row.id}
            onClick={() => setSelected(selected === row.id ? "" : row.id)}>{selected === row.id ? "Close" : "Open"}</button></td>
        </tr>)}</tbody>
      </table>
    </div>}
    {!!page?.total && <footer className="directory-toolbar"><p>Showing {offset + 1}–{offset + page.items.length} of {page.total}</p>
      <div className="pagination"><button disabled={!offset || busy} onClick={() => goTo(offset - 10)}>Previous</button>
        <button disabled={offset + 10 >= page.total || busy} onClick={() => goTo(offset + 10)}>Next</button></div>
    </footer>}
    {current && <div className="attendance-workspace">
      <h3>{current.student_name} · {current.admission_number}</h3>
      <p className="muted">{current.grade} {current.section_name} · {current.branch_name} · {current.year_name}</p>
      <p className="class-post-details"><strong>Reason</strong> · {current.reason}</p>
      <p>Requested by {current.requester_name}</p>
      {current.reviewer_name && <p>Reviewed by {current.reviewer_name}{current.review_note && " · " + current.review_note}</p>}
      {admin && current.state === "pending" && <form className="directory-add" onSubmit={event => void review(event, current)}>
        <label>Review note<textarea name="note" maxLength={1000} rows={2}/></label>
        <button className="primary" value="approved" disabled={busy}>Approve</button>
        <button className="secondary" value="rejected" disabled={busy}>Reject</button>
      </form>}
    </div>}
  </section>;
}
