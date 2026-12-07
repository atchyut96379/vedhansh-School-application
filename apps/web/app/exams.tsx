"use client";

import {type FormEvent, useEffect, useState} from "react";
import {type AttendanceSection, type Exam, type ExamResult, type MarkRow, type createClient, sectionLabel} from "@vedhansh/api-client";

type Client = ReturnType<typeof createClient>;
const errorText = (error: unknown) => error instanceof Error ? error.message : "Please try again.";

export function ExamsPanel({api, admin}: {api: Client; admin: boolean}) {
  const [sections, setSections] = useState<AttendanceSection[]>();
  const [section, setSection] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api.attendanceSections().then(items => {
      if (active) { setSections(items); setSection(items[0]?.id ?? ""); }
    }).catch(error => { if (active) setError(errorText(error)); });
    return () => { active = false; };
  }, [api]);

  return <div className="attendance-workspace">
    {error && <p className="error" role="alert">{error}</p>}
    {!sections && !error && <p role="status">Loading sections…</p>}
    {sections?.length === 0 && <p className="card">No sections available.</p>}
    {!!sections?.length && <>
      <section className="card"><label>Section<select value={section} onChange={event => setSection(event.target.value)}>
        {sections.map(item => <option key={item.id} value={item.id}>{sectionLabel(item)}</option>)}
      </select></label></section>
      <SectionExams key={section} api={api} admin={admin} section={section}/>
    </>}
  </div>;
}

function SectionExams({api, admin, section}: {api: Client; admin: boolean; section: string}) {
  const [exams, setExams] = useState<Exam[]>();
  const [selected, setSelected] = useState("");
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<Exam>();
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const activeExam = exams?.find(exam => exam.id === selected);
  useEffect(() => {
    let active = true;
    api.exams(section).then(items => { if (active) setExams(items); })
      .catch(error => { if (active) setError(errorText(error)); });
    return () => { active = false; };
  }, [api, section]);

  async function update(action: () => Promise<unknown>, success: string) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
      setExams(await api.exams(section));
      setNotice(success);
    } catch (error) { setError(errorText(error)); }
    finally { setBusy(false); }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    void update(async () => {
      await api.saveExam({
        id: editing?.id, section_id: section, title: String(data.get("title")), subject: String(data.get("subject")),
        day: String(data.get("day")), max_marks: Number(data.get("max")),
      });
      setFormOpen(false);
      setEditing(undefined);
    }, "Exam saved.");
  }

  return <div className="attendance-workspace">
    <section className="card student-directory">
      <header className="directory-toolbar"><h2>Exam schedule</h2>
        {admin && <button className="primary" disabled={busy} aria-expanded={formOpen}
          onClick={() => { setFormOpen(!formOpen); setEditing(undefined); }}>{formOpen ? "Close form" : "Add exam"}</button>}
      </header>
      {error && <p role="alert" className="error">{error}</p>}
      {notice && <p role="status" className="save-feedback">{notice}</p>}
      {formOpen && admin && <form key={editing?.id ?? "new"} className="directory-add" onSubmit={submit}>
        <label>Exam title<input name="title" maxLength={160} defaultValue={editing?.title} required/></label>
        <label>Subject<input name="subject" maxLength={160} defaultValue={editing?.subject} required/></label>
        <label>Exam date<input type="date" name="day" defaultValue={editing?.day} required/></label>
        <label>Maximum marks<input type="number" name="max" min="0.01" max="99999.99" step="0.01" defaultValue={editing?.max_marks} required/></label>
        <button className="primary" disabled={busy}>Save exam</button>
      </form>}
      {!exams && !error && <p role="status">Loading exams…</p>}
      {exams?.length === 0 && <p className="muted">No exams scheduled.</p>}
      {!!exams?.length && <div className="directory-table-wrap" role="region" aria-label="Exam schedule" tabIndex={0}>
        <table className="directory-table"><thead><tr><th scope="col">Exam</th><th scope="col">Date</th>
          <th scope="col">Maximum marks</th><th scope="col">Results</th><th scope="col">Actions</th></tr></thead>
          <tbody>{exams.map(exam => <tr key={exam.id}>
            <th scope="row">{exam.title}<br/><span className="muted">{exam.subject}</span></th>
            <td>{exam.day}</td><td>{exam.max_marks}</td><td>{exam.published ? "Published" : "Draft"}</td>
            <td><div className="announcement-actions">
              <button className="secondary" aria-expanded={selected === exam.id} onClick={() => setSelected(selected === exam.id ? "" : exam.id)}>
                {selected === exam.id ? "Close marks" : "Marks"}
              </button>
              {admin && !exam.published && <button className="secondary" disabled={busy} onClick={() => {
                setEditing(exam); setFormOpen(true);
              }}>Edit</button>}
            </div></td>
          </tr>)}</tbody>
        </table>
      </div>}
    </section>
    {activeExam && <ExamMarks key={activeExam.id + String(activeExam.published)} api={api} exam={activeExam} admin={admin}
      changePublication={() => update(() => api.publishExam(activeExam.id, !activeExam.published),
        activeExam.published ? "Results returned to draft." : "Results published.")}/>}
  </div>;
}

function ExamMarks({api, exam, admin, changePublication}: {
  api: Client; exam: Exam; admin: boolean; changePublication: () => Promise<void>;
}) {
  const [rows, setRows] = useState<MarkRow[]>();
  const [changes, setChanges] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let active = true;
    api.examMarks(exam.id).then(items => { if (active) setRows(items); })
      .catch(error => { if (active) setError(errorText(error)); });
    return () => { active = false; };
  }, [api, exam.id]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const marks = Object.fromEntries(Object.entries(changes).map(([id, value]) => [id, value === "" ? null : Number(value)]));
      await api.saveExamMarks(exam.id, marks);
      setRows(previous => previous?.map(row => row.id in marks ? {...row, marks: marks[row.id]} : row));
      setChanges({});
      setNotice("Marks saved.");
    } catch (error) { setError(errorText(error)); }
    finally { setBusy(false); }
  }

  const pending = Object.keys(changes).length > 0;
  return <section className="card student-directory">
    <header className="directory-toolbar"><div><h2>{exam.title}</h2><p className="muted">{exam.subject} · Out of {exam.max_marks}</p></div>
      {admin && rows && <button className="secondary" disabled={pending || busy} onClick={() => void changePublication()}>
        {exam.published ? "Return to draft" : "Publish results"}
      </button>}
    </header>
    {error && <p className="error" role="alert">{error}</p>}
    {notice && <p className="save-feedback" role="status">{notice}</p>}
    {!rows && !error && <p role="status">Loading marks…</p>}
    {rows?.length === 0 && <p className="muted">No students are enrolled in this section.</p>}
    {!!rows?.length && <form onSubmit={event => void submit(event)}>
      <p className="muted">{rows.filter(row => row.marks !== null).length} of {rows.length} marks recorded</p>
      <div className="directory-table-wrap" role="region" aria-label="Exam marks" tabIndex={0}>
        <table className="directory-table"><thead><tr><th scope="col">Student</th><th scope="col">Admission no.</th><th scope="col">Marks</th></tr></thead>
          <tbody>{rows.map(row => <tr key={row.id}><th scope="row">{row.name}</th><td>{row.admission_number}</td><td>
            {exam.published ? (row.marks ?? "—") :
              <input type="number" aria-label={"Marks for " + row.name} min="0" max={exam.max_marks} step="0.01"
                value={changes[row.id] ?? row.marks ?? ""} disabled={busy}
                onChange={event => {
                  const value = event.target.value;
                  setChanges(previous => {
                    const next = {...previous};
                    if (value === String(row.marks ?? "")) delete next[row.id];
                    else next[row.id] = value;
                    return next;
                  });
                }}/>}
          </td></tr>)}</tbody>
        </table>
      </div>
      {!exam.published && <button className="primary" disabled={!pending || busy}>Save marks</button>}
    </form>}
  </section>;
}

export function ExamResults({results, studentName, schoolName}: {
  results: ExamResult[]; studentName: string; schoolName: string;
}) {
  return <section className="card printable-results">
    <header className="directory-toolbar"><h2>Exam results</h2>
      {!!results.length && <button className="secondary no-print" onClick={() => window.print()}>Print results</button>}
    </header>
    <p className="print-results-identity">{schoolName} · {studentName}</p>
    {results.length ? <div className="directory-table-wrap" role="region" aria-label="Published exam results" tabIndex={0}>
    <table className="directory-table"><thead><tr><th scope="col">Exam</th><th scope="col">Date</th>
      <th scope="col">Marks</th><th scope="col">Score</th></tr></thead>
      <tbody>{results.map(result => <tr key={result.id}>
        <th scope="row">{result.title}<br/><span className="muted">{result.subject}</span></th><td>{result.day}</td>
        <td>{result.marks} / {result.max_marks}</td><td>{Math.round(result.marks / result.max_marks * 1000) / 10}%</td>
      </tr>)}</tbody>
    </table>
    </div> : <p className="muted">No exam results have been published.</p>}
  </section>;
}
