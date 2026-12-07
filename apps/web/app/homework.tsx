"use client";

import {type FormEvent, useEffect, useState} from "react";
import {type ClassPost, type HomeworkRecord, type HomeworkRosterRow, type createClient, homeworkStatus} from "@vedhansh/api-client";

import {encodeAttachment} from "./encode-attachment";

type Client = ReturnType<typeof createClient>;
const message = (error: unknown) => error instanceof Error ? error.message : "Please try again.";
const fileUrl = (post_id: string, student_id: string) =>
  "/api/school/homework-file?" + new URLSearchParams({post_id, student_id});

export function HomeworkRoster({api, post, close}: {api: Client; post: ClassPost; close: () => void}) {
  const [rows, setRows] = useState<HomeworkRosterRow[]>();
  const [selected, setSelected] = useState<HomeworkRosterRow>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let active = true;
    api.homeworkRoster(post.id).then(data => { if (active) setRows(data); })
      .catch(error => { if (active) setError(message(error)); });
    return () => { active = false; };
  }, [api, post.id]);

  async function review(event: FormEvent<HTMLFormElement>, student: HomeworkRosterRow) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const marks = data.get("marks");
    setBusy(true);
    setError("");
    try {
      await api.reviewHomework({post_id: post.id, student_id: student.id, marks: marks ? Number(marks) : null,
        grade: String(data.get("grade")), feedback: String(data.get("feedback"))});
      setRows(await api.homeworkRoster(post.id));
      setSelected(undefined);
    } catch (error) { setError(message(error)); }
    finally { setBusy(false); }
  }

  return <section className="card">
    <div className="directory-toolbar"><h2>Submissions · {post.title}</h2>
      <button className="secondary" disabled={busy} onClick={close}>Close submissions</button></div>
    {error && <p className="error" role="alert">{error}</p>}
    {!rows && !error && <p role="status">Loading submissions…</p>}
    {rows?.length === 0 && <p className="muted">No students in this section.</p>}
    {!!rows?.length && <div className="directory-table-wrap"><table className="directory-table">
      <thead><tr><th scope="col">Student</th><th scope="col">Admission number</th><th scope="col">Status</th>
        <th scope="col">Marks</th><th scope="col">Action</th></tr></thead>
      <tbody>{rows.map(row => <tr key={row.id}><th scope="row">{row.name}</th><td>{row.admission_number}</td>
        <td>{homeworkStatus(row.submission)}</td><td>{row.submission?.marks ?? "—"}{row.submission?.marks != null && " / " + post.maximum_marks}</td>
        <td>{post.published && (row.submission || post.submission_mode === "offline") &&
          <button className="secondary" disabled={busy} onClick={() => { setError(""); setSelected(row); }}>
            {row.submission ? "Review" : "Record hand-in"}</button>}</td></tr>)}</tbody>
    </table></div>}
    {selected && <form key={selected.id} onSubmit={event => void review(event, selected)}>
      <h3>{selected.name}</h3>
      {selected.submission?.response && <p className="class-post-details">{selected.submission.response}</p>}
      {selected.submission?.file_name && <a href={fileUrl(post.id, selected.id)}>{selected.submission.file_name}</a>}
      {post.maximum_marks != null && <label>Marks out of {post.maximum_marks}
        <input name="marks" type="number" min={0} max={post.maximum_marks} step="0.01" defaultValue={selected.submission?.marks ?? ""}/>
      </label>}
      <label>Grade<input name="grade" maxLength={40} defaultValue={selected.submission?.grade}/></label>
      <label>Feedback<textarea name="feedback" rows={3} maxLength={2000} defaultValue={selected.submission?.feedback}/></label>
      <button className="primary" disabled={busy}>{selected.submission ? "Save review" : "Save hand-in"}</button>
      <button className="secondary" type="button" disabled={busy} onClick={() => setSelected(undefined)}>Cancel</button>
    </form>}
  </section>;
}

export function FamilyHomework({api, posts, submissions, student, studentLogin, refresh}: {
  api: Client; posts: ClassPost[]; submissions: HomeworkRecord[]; student: string; studentLogin: boolean; refresh: () => Promise<void>;
}) {
  const [selected, setSelected] = useState<ClassPost>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  if (!posts.length) return null;
  const current = submissions.find(item => item.post_id === selected?.id);

  async function submit(event: FormEvent<HTMLFormElement>, post: ClassPost) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const file = data.get("file");
    const response = String(data.get("response")).trim();
    setError("");
    setBusy(true);
    try {
      let attachment: {file_name: string; base64_data: string} | undefined;
      if (file instanceof File && file.name) {
        const encoded = await encodeAttachment(file);
        attachment = {file_name: file.name, base64_data: encoded};
      }
      if (!response && !attachment) throw new Error("Enter a response or choose a file.");
      await api.submitHomework({post_id: post.id, student_id: student, response, ...attachment});
      await refresh();
      setSelected(undefined);
    } catch (error) { setError(message(error)); }
    finally { setBusy(false); }
  }

  return <section className="card"><h2>Homework submissions</h2>
    <div className="directory-table-wrap"><table className="directory-table">
      <thead><tr><th scope="col">Homework</th><th scope="col">Due</th><th scope="col">Status</th>
        <th scope="col">Results and feedback</th>{studentLogin && <th scope="col">Action</th>}</tr></thead>
      <tbody>{posts.map(post => {
        const submission = submissions.find(item => item.post_id === post.id);
        return <tr key={post.id} id={"homework-" + post.id}><th scope="row">{post.title}<br/><span className="muted">{post.subject}</span></th>
          <td>{post.due_on}<br/>{post.submission_mode === "online" ? "Online" : "In class"}</td>
          <td>{homeworkStatus(submission)}{submission?.file_name && <><br/><a href={fileUrl(post.id, student)}>{submission.file_name}</a></>}</td>
          <td>{submission?.marks != null && <div>{submission.marks} / {post.maximum_marks}</div>}
            {submission?.grade && <div>Grade {submission.grade}</div>}{submission?.feedback && <div>{submission.feedback}</div>}</td>
          {studentLogin && <td>{post.submission_mode === "online" && !submission?.reviewed_at &&
            <button className="secondary" disabled={busy} onClick={() => { setError(""); setSelected(post); }}>
              {submission ? "Update submission" : "Submit homework"}</button>}</td>}</tr>;
      })}</tbody>
    </table></div>
    {selected && <form key={selected.id} onSubmit={event => void submit(event, selected)}>
      <h3>{selected.title}</h3>
      {error && <p className="error" role="alert">{error}</p>}
      <label>Response<textarea name="response" rows={4} maxLength={5000} defaultValue={current?.response}/></label>
      <label>{current?.file_name ? "Replace attachment" : "Attachment"} (PDF, PNG or JPEG, up to 2 MB)
        <input name="file" type="file" accept="application/pdf,image/png,image/jpeg"/>
      </label>
      <button className="primary" disabled={busy}>Save submission</button>
      <button className="secondary" type="button" disabled={busy} onClick={() => setSelected(undefined)}>Cancel</button>
    </form>}
  </section>;
}
