"use client";

import {Fragment, type FormEvent, useEffect, useState} from "react";
import {type SchoolFeedback, type SchoolFeedbackInput, type createClient, schoolFeedbackKinds} from "@vedhansh/api-client";

type Client = ReturnType<typeof createClient>;
const message = (error: unknown) => error instanceof Error ? error.message : "Please try again.";

export function FeedbackPanel({api, admin = false}: {api: Client; admin?: boolean}) {
  const [items, setItems] = useState<SchoolFeedback[]>();
  const [showForm, setShowForm] = useState(false);
  const [active, setActive] = useState("");
  const [filter, setFilter] = useState("all");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const visible = items?.filter(item => filter === "all" || (filter === "reviewed") === !!item.reviewed_at);
  useEffect(() => {
    let mounted = true;
    api.schoolFeedback().then(rows => { if (mounted) setItems(rows); })
      .catch(error => { if (mounted) setError(message(error)); });
    return () => { mounted = false; };
  }, [api]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const feedback = await api.createSchoolFeedback({
        kind: data.get("kind") as SchoolFeedbackInput["kind"],
        subject: String(data.get("subject")), message: String(data.get("message")),
      });
      setItems(current => [feedback, ...(current ?? [])]);
      setShowForm(false);
      setActive(feedback.id);
      setNotice("Your feedback was sent to the school.");
    } catch (error) { setError(message(error)); }
    finally { setBusy(false); }
  }

  async function review(id: string) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api.reviewSchoolFeedback(id);
      setItems(await api.schoolFeedback());
      setNotice("Marked as reviewed.");
    } catch (error) { setError(message(error)); }
    finally { setBusy(false); }
  }

  return <section className="card student-directory">
    <header className="directory-toolbar"><h2>{admin ? "School feedback" : "Help Us Improve"}</h2>
      {!admin && <button className="primary" disabled={busy || !items} aria-expanded={showForm}
        onClick={() => setShowForm(!showForm)}>{showForm ? "Close form" : "Send feedback"}</button>}</header>
    {error && <p className="error" role="alert">{error}</p>}
    {notice && <p className="save-feedback" role="status">{notice}</p>}
    {showForm && <form className="directory-add" onSubmit={event => void submit(event)}>
      <label>Type<select name="kind">{schoolFeedbackKinds.map(kind => <option key={kind}>{kind}</option>)}</select></label>
      <label>Subject<input name="subject" maxLength={160} required/></label>
      <label className="announcement-details">Your message<textarea name="message" maxLength={5000} rows={4} required/></label>
      <button className="primary" disabled={busy}>Submit</button>
    </form>}
    {!items && !error && <p role="status">Loading feedback…</p>}
    {admin && !!items?.length && <label>Status<select value={filter} onChange={event => setFilter(event.target.value)}>
      <option value="all">All feedback</option><option value="pending">Awaiting review</option><option value="reviewed">Reviewed</option>
    </select></label>}
    {visible?.length === 0 && <p className="muted">{items?.length ? "No feedback matches this filter." : "No feedback submitted yet."}</p>}
    {!!visible?.length && <div className="directory-table-wrap"><table className="directory-table">
      <thead><tr><th scope="col">Subject</th><th scope="col">Type</th><th scope="col">Submitted</th>
        <th scope="col">Status</th><th scope="col">Action</th></tr></thead>
      <tbody>{visible.map(item => <Fragment key={item.id}>
        <tr><th scope="row">{item.subject}</th><td>{item.kind}</td>
          <td><time dateTime={item.created_at}>{item.created_at.slice(0, 10)}</time></td>
          <td>{item.reviewed_at ? "Reviewed" : "Awaiting review"}</td>
          <td><button className="secondary" aria-expanded={active === item.id}
            onClick={() => setActive(active === item.id ? "" : item.id)}>{active === item.id ? "Close" : "View"}</button></td></tr>
        {active === item.id && <tr><td colSpan={5}>
          <p className="class-post-details">{item.message}</p>
          {admin && !item.reviewed_at && <button className="secondary" disabled={busy} onClick={() => void review(item.id)}>
            Mark as reviewed</button>}
        </td></tr>}
      </Fragment>)}</tbody>
    </table></div>}
  </section>;
}
