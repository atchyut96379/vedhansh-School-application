"use client";

import {type FormEvent, useEffect, useState} from "react";
import {type Concern, type ConcernDetail, type ConcernInput, type createClient, concernCategories, concernNumber,
  concernPriorities, concernStatuses} from "@vedhansh/api-client";

import {encodeAttachment} from "./encode-attachment";

type Client = ReturnType<typeof createClient>;
const errorMessage = (error: unknown) => error instanceof Error ? error.message : "Please try again.";
const dateLabel = (value: string) => new Date(value.endsWith("Z") || /[+-]\d\d:\d\d$/.test(value) ? value : value + "Z").toLocaleString();

export function ConcernsPanel({api, admin = false}: {api: Client; admin?: boolean}) {
  const [tickets, setTickets] = useState<Concern[]>();
  const [selected, setSelected] = useState<ConcernDetail>();
  const [open, setOpen] = useState(false);
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const term = search.trim().toLowerCase();
  const matching = tickets?.filter(ticket => (!status || ticket.status === status)
    && [concernNumber(ticket), ticket.subject, ticket.category].some(value => value.toLowerCase().includes(term)));

  useEffect(() => {
    let active = true;
    api.concerns().then(rows => { if (active) setTickets(rows); })
      .catch(error => { if (active) setError(errorMessage(error)); });
    return () => { active = false; };
  }, [api]);

  async function load(ticketId: string) {
    setError("");
    setBusy(true);
    try { setSelected(await api.concern(ticketId)); }
    catch (error) { setError(errorMessage(error)); }
    finally { setBusy(false); }
  }

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setError("");
    setBusy(true);
    try {
      const file = data.get("attachment");
      const attachment = file instanceof File && file.name
        ? {attachment_name: file.name, attachment_data: await encodeAttachment(file)} : {};
      const ticket = await api.createConcern({
        ...attachment,
        subject: String(data.get("subject")), description: String(data.get("description")),
        category: data.get("category") as ConcernInput["category"],
        priority: data.get("priority") as ConcernInput["priority"],
      });
      setOpen(false);
      const [rows, detail] = await Promise.all([api.concerns(), api.concern(ticket.id)]);
      setTickets(rows);
      setSelected(detail);
    } catch (error) { setError(errorMessage(error)); }
    finally { setBusy(false); }
  }

  async function rate(event: FormEvent<HTMLFormElement>, ticket: ConcernDetail) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setError("");
    setBusy(true);
    try {
      await api.rateConcern(ticket.id, Number(data.get("rating")), String(data.get("comment")));
      const [rows, detail] = await Promise.all([api.concerns(), api.concern(ticket.id)]);
      setTickets(rows);
      setSelected(detail);
    } catch (error) { setError(errorMessage(error)); }
    finally { setBusy(false); }
  }

  async function update(event: FormEvent<HTMLFormElement>, ticket: ConcernDetail) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    setError("");
    setBusy(true);
    try {
      await api.updateConcern({
        ticket_id: ticket.id, message: String(data.get("message")),
        ...(admin ? {status: data.get("status") as Concern["status"], department: String(data.get("department")), escalate: data.get("escalate") === "on"}
          : {reopen: ticket.status === "Resolved" || ticket.status === "Closed"}),
      });
      const [rows, detail] = await Promise.all([api.concerns(), api.concern(ticket.id)]);
      form.reset();
      setTickets(rows);
      setSelected(detail);
    } catch (error) { setError(errorMessage(error)); }
    finally { setBusy(false); }
  }

  return <section className="card student-directory">
    <header className="directory-toolbar"><h2>{admin ? "School concerns" : "Raise a concern"}</h2>
      {!admin && <button className="primary" aria-expanded={open} disabled={busy}
        onClick={() => setOpen(!open)}>{open ? "Close form" : "New concern"}</button>}</header>
    {error && <p role="alert" className="error">{error}</p>}
    {open && <form className="directory-add" onSubmit={event => void create(event)}>
      <label>Subject<input name="subject" maxLength={160} required/></label>
      <label>Category<select name="category" defaultValue="General concerns">
        {concernCategories.map(item => <option key={item}>{item}</option>)}</select></label>
      <label>Priority<select name="priority">{concernPriorities.map(item => <option key={item}>{item}</option>)}</select></label>
      <label className="announcement-details">Description<textarea name="description" rows={4} maxLength={5000} required/></label>
      <label>Attachment (optional, up to 2 MB)
        <input type="file" name="attachment" accept=".pdf,.docx,.jpg,.jpeg,.png"/></label>
      <button className="primary" disabled={busy}>Submit concern</button>
    </form>}
    {!tickets && !error && <p role="status">Loading concerns…</p>}
    {!!tickets?.length && <div className="directory-filters">
      <label>Search concerns<input type="search" value={search} onChange={event => setSearch(event.target.value)}/></label>
      <label>Status<select value={status} onChange={event => setStatus(event.target.value)}><option value="">All statuses</option>
        {concernStatuses.map(value => <option key={value}>{value}</option>)}</select></label>
    </div>}
    {matching?.length === 0 && <p className="muted">{tickets?.length ? "No concerns match your filters." : "No concerns yet."}</p>}
    {!!matching?.length && <div className="directory-table-wrap"><table className="directory-table">
      <thead><tr><th scope="col">Ticket</th><th scope="col">Subject</th><th scope="col">Priority</th>
        <th scope="col">Status</th><th scope="col">Department</th><th scope="col">Action</th></tr></thead>
      <tbody>{matching.map(ticket => <tr key={ticket.id}><th scope="row">{concernNumber(ticket)}</th><td>{ticket.subject}</td>
        <td>{ticket.priority}{ticket.escalation_level > 0 && <div className="muted">Escalated · Level {ticket.escalation_level}</div>}</td><td>{ticket.status}</td><td>{ticket.department || "Unassigned"}</td>
        <td><button className="secondary" disabled={busy} onClick={() => void load(ticket.id)}>View</button></td></tr>)}</tbody>
    </table></div>}
    {selected && <section className="directory-add" aria-label="Concern details"><div className="announcement-details">
      <header className="directory-toolbar"><h3>{concernNumber(selected)} · {selected.subject}</h3>
        <button className="secondary" disabled={busy} onClick={() => setSelected(undefined)}>Close details</button></header>
      <p className="muted">{selected.category} · {selected.status} · {dateLabel(selected.created_at)}</p>
      <p className="class-post-details">{selected.description}</p>
      {selected.attachment_name && <p><a href={"/api/school/concern-attachment?" + new URLSearchParams({ticket_id: selected.id})}>
        {selected.attachment_name}</a></p>}
      <h4>Ticket history</h4>
      {selected.history.length ? <ul className="student-list">{selected.history.map(entry => <li key={entry.id}>
        <strong>{entry.rating == null ? (entry.escalated ? "Escalated" : entry.actor) + " · " + entry.status : "Resolution rated " + entry.rating + " out of 5"}</strong><span>{dateLabel(entry.created_at)}{entry.department && " · " + entry.department}</span>
        {entry.message && <p className="class-post-details">{entry.message}</p>}
      </li>)}</ul> : <p className="muted">No updates yet.</p>}
      {selected.resolution_rating != null && <p>Resolution rating · {selected.resolution_rating} out of 5</p>}
      {!admin && selected.resolution_rating == null && (selected.status === "Resolved" || selected.status === "Closed")
        && <form key={selected.id + "-rating"} className="directory-add" onSubmit={event => void rate(event, selected)}>
          <label>Rate the resolution<select name="rating" defaultValue="" required>
            <option value="" disabled>Choose a rating</option>
            {[1, 2, 3, 4, 5].map(value => <option key={value} value={value}>{value} out of 5</option>)}
          </select></label>
          <label className="announcement-details">Comment (optional)<textarea name="comment" rows={2} maxLength={1000}/></label>
          <button className="primary" disabled={busy}>Submit rating</button>
        </form>}
      <form key={selected.id + selected.updated_at} onSubmit={event => void update(event, selected)}>
        {admin && <>
          <label>Department<input name="department" maxLength={160} defaultValue={selected.department}/></label>
          <label>Status<select name="status" defaultValue={selected.status}>
            {concernStatuses.map(item => <option key={item}>{item}</option>)}</select></label>
          {selected.status !== "Resolved" && selected.status !== "Closed" && <label className="class-post-publish">
            <input name="escalate" type="checkbox"/> Escalate this concern to the designated department
          </label>}
        </>}
        <label>{admin ? "Reply or resolution note" : "Your reply"}<textarea name="message" rows={3} maxLength={5000} required={!admin}/></label>
        <button className="primary" disabled={busy}>{admin ? "Save update" : selected.status === "Resolved" || selected.status === "Closed"
          ? "Send reply and reopen" : "Send reply"}</button>
      </form>
    </div></section>}
  </section>;
}
