"use client";

import {type FormEvent, useEffect, useState} from "react";
import {type GatePass, type GatePassInput, type createClient, gatePassTypes, gateTime} from "@vedhansh/api-client";

type Client = ReturnType<typeof createClient>;
const message = (error: unknown) => error instanceof Error ? error.message : "Please try again.";
const groups = {
  pending: (item: GatePass) => item.status === "Pending",
  approved: (item: GatePass) => item.status === "Approved",
  history: (item: GatePass) => !["Pending", "Approved"].includes(item.status),
} as const;

export function GatePassPanel({api, admin = false, student}: {api: Client; admin?: boolean; student?: string}) {
  const [items, setItems] = useState<GatePass[]>();
  const [tab, setTab] = useState<keyof typeof groups>(admin ? "pending" : "approved");
  const [showForm, setShowForm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function load() {
    setItems(await api.gatePasses(admin ? undefined : student));
  }
  useEffect(() => {
    let mounted = true;
    api.gatePasses(admin ? undefined : student).then(rows => { if (mounted) setItems(rows); })
      .catch(failure => { if (mounted) setError(message(failure)); });
    return () => { mounted = false; };
  }, [api, admin, student]);

  async function run(task: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    setNotice("");
    try { await task(); await load(); }
    catch (failure) { setError(message(failure)); }
    finally { setBusy(false); }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const [hour, minute] = String(data.get("pickup_time")).split(":").map(Number);
    if (!student || Number.isNaN(hour) || Number.isNaN(minute)) return;
    const input: GatePassInput = {
      student_id: student,
      request_type: data.get("request_type") as GatePassInput["request_type"],
      person_name: String(data.get("person_name")),
      relationship: String(data.get("relationship")),
      contact: String(data.get("contact")),
      pickup_on: String(data.get("pickup_on")),
      pickup_minute: hour * 60 + minute,
      reason: String(data.get("reason")),
    };
    void run(async () => {
      await api.requestGatePass(input);
      setShowForm(false);
      setTab("pending");
      setNotice("The school will review this pickup request.");
    });
  }

  const visible = items?.filter(groups[tab]);
  return <section className="card student-directory">
    <header className="directory-toolbar"><h2>{admin ? "Gate passes" : "Student pickup"}</h2>
      {!admin && <button className="primary" type="button" disabled={busy || !items} aria-expanded={showForm}
        onClick={() => setShowForm(!showForm)}>{showForm ? "Close form" : "Request pickup"}</button>}
    </header>
    <p className="muted">A pickup code confirms the request. School staff still check the adult’s identity before the student leaves.</p>
    {error && <p className="error" role="alert">{error}</p>}
    {notice && <p className="save-feedback" role="status">{notice}</p>}
    {showForm && <form className="directory-add" onSubmit={submit}>
      <label>Request type<select name="request_type">{gatePassTypes.map(kind => <option key={kind}>{kind}</option>)}</select></label>
      <label>Pickup person<input name="person_name" maxLength={160} required/></label>
      <label>Relationship<input name="relationship" maxLength={80} required/></label>
      <label>Contact number<input name="contact" inputMode="tel" minLength={6} maxLength={32} pattern="[0-9+ ]+" required/></label>
      <label>Date<input name="pickup_on" type="date" required/></label>
      <label>Time<input name="pickup_time" type="time" required/></label>
      <label className="announcement-details">Reason<textarea name="reason" maxLength={2000} rows={3} required/></label>
      <button className="primary" disabled={busy}>Submit request</button>
    </form>}
    <div className="directory-toolbar" role="tablist" aria-label="Gate pass status">
      {([["approved", "Pre-approved"], ["pending", "Pending"], ["history", "History"]] as const).map(([value, label]) =>
        <button key={value} type="button" className={tab === value ? "primary" : "secondary"} role="tab"
          aria-selected={tab === value} onClick={() => setTab(value)}>{label}</button>)}
    </div>
    {!items && !error && <p role="status">Loading gate passes…</p>}
    {visible?.length === 0 && <div>
      <img src="/gate.svg" alt="Illustration of a school gate and a pickup badge" width={280} height={160}/>
      <p className="muted">{items?.length ? "Nothing in this list." : "No pickup requests yet."}</p>
    </div>}
    {!!visible?.length && <div className="directory-table-wrap"><table className="directory-table">
      <thead><tr><th scope="col">Student</th><th scope="col">Pickup</th><th scope="col">When</th>
        <th scope="col">Status</th><th scope="col">Action</th></tr></thead>
      <tbody>{visible.map(item => <tr key={item.id}>
        <th scope="row">{item.student_name}<br/><span className="muted">{item.person_name} · {item.relationship}</span></th>
        <td>{item.request_type}<br/><span className="muted">{item.reason}</span></td>
        <td><time dateTime={item.pickup_on}>{item.pickup_on}</time> · {gateTime(item.pickup_minute)}</td>
        <td>{item.status}{item.otp && <strong> · Code {item.otp}</strong>}
          {item.decision_note && <span className="muted"><br/>{item.decision_note}</span>}</td>
        <td>{admin && item.status === "Pending" && <>
          <button className="primary" type="button" disabled={busy} onClick={() => void run(() => api.updateGatePass(item.id, "approve").then(() => setNotice("Approved. The guardian can view the pickup code.")))}>Approve</button>
          <button className="secondary" type="button" disabled={busy} onClick={() => void run(() => api.updateGatePass(item.id, "reject", "Not approved"))}>Reject</button>
        </>}
        {admin && item.status === "Approved" && <form onSubmit={event => {
          event.preventDefault();
          const otp = String(new FormData(event.currentTarget).get("otp"));
          void run(() => api.updateGatePass(item.id, "complete", "Student handed over after identity check", otp));
        }}>
          <label>Pickup code<input name="otp" inputMode="numeric" pattern="\d{6}" minLength={6} maxLength={6} required/></label>
          <button className="primary" disabled={busy}>Confirm handover</button>
        </form>}
        {!admin && ["Pending", "Approved"].includes(item.status) && <button className="secondary" type="button" disabled={busy}
          onClick={() => void run(() => api.updateGatePass(item.id, "cancel"))}>Cancel</button>}
        </td>
      </tr>)}</tbody>
    </table></div>}
  </section>;
}
