"use client";

import {type FormEvent, useEffect, useState} from "react";
import {type AttendanceSection, type NamedRecord, type ReportCard, type ReportStage, type createClient, sectionLabel} from "@vedhansh/api-client";

type Client = ReturnType<typeof createClient>;
const message = (error: unknown) => error instanceof Error ? error.message : "Please try again.";
const stages: Record<ReportStage, string> = {draft: "Draft", verified: "Marks verified", coordinator_approved: "Coordinator approved",
  principal_approved: "Principal approved", published: "Published"};
const advance: Partial<Record<ReportStage, {label: string; roles: string[]}>> = {
  draft: {label: "Verify marks", roles: ["school_admin", "teacher"]},
  verified: {label: "Coordinator approval", roles: ["coordinator"]},
  coordinator_approved: {label: "Principal approval", roles: ["principal"]},
  principal_approved: {label: "Publish report card", roles: ["school_admin"]},
};
const defaultBands = "A:90\nB:75\nC:60\nD:40\nE:0";

function pdf(id: string) {
  return "/api/school/report-card-pdf?" + new URLSearchParams({card_id: id});
}

export function ReportCardsPanel({api, role}: {api: Client; role: string}) {
  const [sections, setSections] = useState<AttendanceSection[]>();
  const [section, setSection] = useState("");
  const [reviewerForm, setReviewerForm] = useState(false);
  const [feedback, setFeedback] = useState<{error: boolean; message: string}>();
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let active = true;
    api.reportSections().then(items => { if (active) { setSections(items); setSection(items[0]?.id ?? ""); } })
      .catch(error => { if (active) setFeedback({error: true, message: message(error)}); });
    return () => { active = false; };
  }, [api]);

  async function addReviewer(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    setFeedback(undefined);
    setBusy(true);
    try {
      await api.addReviewer({name: String(values.get("name")), email: String(values.get("email")),
        password: String(values.get("password")), role: values.get("role") === "principal" ? "principal" : "coordinator"});
      setReviewerForm(false);
      setFeedback({error: false, message: "Reviewer account created."});
    } catch (error) { setFeedback({error: true, message: message(error)}); }
    finally { setBusy(false); }
  }

  return <div className="attendance-workspace">
    {feedback && <p role={feedback.error ? "alert" : "status"} className={feedback.error ? "error" : "save-feedback"}>{feedback.message}</p>}
    <section className="card student-directory">
      <header className="directory-toolbar"><h2>Term report cards</h2>
        {role === "school_admin" && <button className="secondary" aria-expanded={reviewerForm}
          onClick={() => setReviewerForm(!reviewerForm)}>{reviewerForm ? "Close reviewer form" : "Add reviewer"}</button>}
      </header>
      {reviewerForm && <form className="directory-add" onSubmit={event => void addReviewer(event)}>
        <label>Full name<input name="name" maxLength={160} required/></label>
        <label>Email<input name="email" type="email" maxLength={254} required/></label>
        <label>Role<select name="role"><option value="coordinator">Coordinator</option><option value="principal">Principal</option></select></label>
        <label>Initial password<input name="password" type="password" autoComplete="new-password" minLength={12} maxLength={256} required/></label>
        <button className="primary" disabled={busy}>Create reviewer</button>
      </form>}
      {!sections && !feedback && <p role="status">Loading sections…</p>}
      {sections?.length === 0 && <p className="muted">No sections available.</p>}
      {!!sections?.length && <label>Section<select value={section} onChange={event => setSection(event.target.value)}>
        {sections.map(item => <option key={item.id} value={item.id}>{sectionLabel(item)}</option>)}
      </select></label>}
    </section>
    {!!section && <SectionCards key={section} api={api} section={section} role={role}/>}
  </div>;
}

function SectionCards({api, section, role}: {api: Client; section: string; role: string}) {
  const [cards, setCards] = useState<ReportCard[]>();
  const [roster, setRoster] = useState<NamedRecord[]>([]);
  const [selected, setSelected] = useState("");
  const [editing, setEditing] = useState<ReportCard>();
  const [formOpen, setFormOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const authoring = role === "teacher" || role === "school_admin";
  const current = cards?.find(item => item.id === selected);

  useEffect(() => {
    let active = true;
    Promise.all([api.reportCards(section), authoring ? api.reportRoster(section) : Promise.resolve([])]).then(([items, students]) => {
      if (active) { setCards(items); setRoster(students); }
    }).catch(error => { if (active) setError(message(error)); });
    return () => { active = false; };
  }, [api, section, authoring]);

  async function change(action: () => Promise<unknown>, success: string) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
      setCards(await api.reportCards(section));
      setNotice(success);
    } catch (error) { setError(message(error)); }
    finally { setBusy(false); }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    void change(async () => {
      const grade_bands = String(data.get("bands")).split("\n").filter(line => line.trim()).map(line => {
        const match = /^([^:]+):\s*(\d+(?:\.\d+)?)\s*$/.exec(line);
        if (!match) throw new Error("Use one grade and minimum percentage per line, for example A:90.");
        return {label: match[1].trim(), minimum: Number(match[2])};
      });
      await api.saveReportCard({id: editing?.id, section_id: section, student_id: editing?.student_id ?? String(data.get("student")),
        term: String(data.get("term")), starts_on: String(data.get("start")), ends_on: String(data.get("end")),
        publish_on: String(data.get("publish")) || null, family_access: data.get("access") === "on",
        roll_number: String(data.get("roll")), teacher_remarks: String(data.get("remarks")),
        promotion_status: String(data.get("promotion")), grade_bands});
      setFormOpen(false);
      setEditing(undefined);
    }, "Draft saved.");
  }

  const step = current && advance[current.status];
  const canAdvance = step?.roles.includes(role);
  const canReturn = current && current.status !== "draft" &&
    (role === "school_admin" || (current.status !== "published" && ["coordinator", "principal"].includes(role)));

  return <div className="attendance-workspace">
    <section className="card student-directory">
      <header className="directory-toolbar"><h2>Section report cards</h2>
        {authoring && <button className="primary" aria-expanded={formOpen} disabled={busy || (!roster.length && !formOpen)}
          onClick={() => { setFormOpen(!formOpen); setEditing(undefined); }}>{formOpen ? "Close form" : "Create draft"}</button>}
      </header>
      {error && <p className="error" role="alert">{error}</p>}
      {notice && <p className="save-feedback" role="status">{notice}</p>}
      {formOpen && <form key={editing?.id ?? "new"} className="directory-add" onSubmit={submit}>
        {editing ? <p>{editing.snapshot.name}</p> : <label>Student<select name="student" required>
          <option value="">Select a student</option>{roster.map(student => <option key={student.id} value={student.id}>{student.name}</option>)}
        </select></label>}
        <label>Term<input name="term" defaultValue={editing?.term} maxLength={160} required/></label>
        <label>Term starts<input name="start" type="date" defaultValue={editing?.starts_on} required/></label>
        <label>Term ends<input name="end" type="date" defaultValue={editing?.ends_on} required/></label>
        <label>Family release date<input name="publish" type="date" defaultValue={editing?.publish_on ?? ""}/></label>
        <label>Roll number<input name="roll" maxLength={40} defaultValue={editing?.snapshot.roll_number}/></label>
        <label>Promotion status<input name="promotion" maxLength={100} defaultValue={editing?.snapshot.promotion_status}/></label>
        <label className="class-post-publish"><input name="access" type="checkbox" defaultChecked={editing?.family_access ?? true}/> Family access after publication</label>
        <label>Grade bands<textarea name="bands" rows={5} defaultValue={editing ? editing.snapshot.grade_bands.map(item => item.label + ":" + item.minimum).join("\n") : defaultBands}/></label>
        <label>Teacher remarks<textarea name="remarks" rows={5} maxLength={2000} defaultValue={editing?.snapshot.teacher_remarks}/></label>
        <button className="primary" disabled={busy}>Save draft</button>
      </form>}
      {!cards && !error && <p role="status">Loading report cards…</p>}
      {cards && <ReportCardsTable cards={cards} view={setSelected} edit={authoring ? card => {
        setEditing(card); setFormOpen(true);
      } : undefined}/>}
    </section>
    {current && <section className="card student-directory">
      <header className="directory-toolbar"><h2>{current.snapshot.name} · {current.term}</h2>
        <button className="secondary" onClick={() => setSelected("")}>Close</button>
      </header>
      <ReportSummary card={current}/>
      {(canAdvance || canReturn) && <form key={current.id + current.status} className="directory-add" onSubmit={event => {
        event.preventDefault();
        const data = new FormData(event.currentTarget);
        const submitter = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
        const action = submitter?.value === "return" ? "return" : "advance";
        void change(() => api.reviewReportCard(current.id, current.status, action, String(data.get("remarks"))), "Workflow updated.");
      }}>
        <label>Review remarks<textarea name="remarks" maxLength={2000} rows={3}/></label>
        {canAdvance && <button className="primary" value="advance" disabled={busy}>{step?.label}</button>}
        {canReturn && <button className="secondary" value="return" disabled={busy}>Return to draft</button>}
      </form>}
    </section>}
  </div>;
}

export function ReportCardsTable({cards, view, edit}: {cards: ReportCard[]; view?: (id: string) => void; edit?: (card: ReportCard) => void}) {
  if (!cards.length) return <p className="muted">No report cards available.</p>;
  return <div className="directory-table-wrap" role="region" aria-label="Report cards table" tabIndex={0}>
    <table className="directory-table"><thead><tr><th scope="col">Student</th><th scope="col">Term</th><th scope="col">Year</th>
      <th scope="col">Score</th><th scope="col">Status</th><th scope="col">Actions</th></tr></thead>
      <tbody>{cards.map(card => <tr key={card.id}><th scope="row">{card.snapshot.name}</th><td>{card.term}</td>
        <td>{card.snapshot.academic_year}</td><td>{card.snapshot.percentage}%</td><td>{stages[card.status]}</td>
        <td><div className="announcement-actions">
          {view && <button className="secondary" onClick={() => view(card.id)}>View</button>}
          {edit && card.status === "draft" && <button className="secondary" onClick={() => edit(card)}>Edit</button>}
          <a href={pdf(card.id)} className="secondary">PDF</a>
        </div></td></tr>)}</tbody>
    </table>
  </div>;
}

function ReportSummary({card}: {card: ReportCard}) {
  const report = card.snapshot;
  return <>
    <p className="muted">{report.academic_year} · {report.classroom} {report.section} · {report.admission_number}</p>
    <div className="directory-table-wrap" role="region" aria-label="Subject marks" tabIndex={0}>
      <table className="directory-table"><thead><tr><th scope="col">Subject</th><th scope="col">Marks</th><th scope="col">Grade</th></tr></thead>
        <tbody>{report.subjects.map(subject => <tr key={subject.name}><th scope="row">{subject.name}</th>
          <td>{subject.marks} / {subject.maximum}</td><td>{subject.grade ?? "—"}</td></tr>)}</tbody>
        <tfoot><tr><th scope="row">Total</th><td>{report.marks} / {report.maximum}</td><td>{report.percentage}%</td></tr></tfoot>
      </table>
    </div>
    {card.approvals.length > 0 && <ul className="student-list">{card.approvals.map((item, index) => <li key={item.at + index}>
      <strong>{stages[item.stage]} · {item.by}</strong>{item.remarks && <p className="class-post-details">{item.remarks}</p>}
    </li>)}</ul>}
  </>;
}
