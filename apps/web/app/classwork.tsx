"use client";

import {type FormEvent, useEffect, useState} from "react";
import {type AttendanceSection, type ClassPost, type SubmissionMode, type createClient, sectionLabel} from "@vedhansh/api-client";

import {encodeAttachment} from "./encode-attachment";
import {HomeworkRoster} from "./homework";

type Client = ReturnType<typeof createClient>;
const message = (error: unknown) => error instanceof Error ? error.message : "Please try again.";

export function ClassPostList({posts, edit, submissions}: {posts: ClassPost[]; edit?: (post: ClassPost) => void; submissions?: (post: ClassPost) => void}) {
  return posts.length ? <ul className="student-list">{posts.map(post => <li key={post.id}>
    <strong>{post.title}</strong>
    <span>{post.kind === "homework" ? "Homework" : "Diary"} · {post.subject}
      {post.due_on && " · Due " + post.due_on}{edit && (post.published ? " · Published" : " · Draft")}</span>
    <p className="class-post-details">{post.details}</p>
    {post.attachment_name && <a href={"/api/school/class-post-attachment?" + new URLSearchParams({post_id: post.id})}>
      {post.attachment_name}</a>}
    {submissions && post.can_edit && post.submission_mode !== "none" &&
      <button className="secondary" onClick={() => submissions(post)}>Submissions</button>}
    {edit && post.can_edit && <button className="secondary" onClick={() => edit(post)}>Edit</button>}
  </li>)}</ul> : <p className="muted">No class posts yet.</p>;
}

export function ClassworkPanel({api}: {api: Client}) {
  const [sections, setSections] = useState<AttendanceSection[]>();
  const [section, setSection] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api.attendanceSections().then(items => {
      if (active) { setSections(items); setSection(items[0]?.id ?? ""); }
    }).catch(error => { if (active) setError(message(error)); });
    return () => { active = false; };
  }, [api]);

  return <div className="attendance-workspace">
    {error && <p role="alert" className="error">{error}</p>}
    {!sections && !error && <p role="status">Loading sections…</p>}
    {sections?.length === 0 && <p className="card">No sections available for classwork.</p>}
    {!!sections?.length && <>
      <section className="card"><label>Section<select value={section} onChange={event => setSection(event.target.value)}>
        {sections.map(item => <option key={item.id} value={item.id}>{sectionLabel(item)}</option>)}
      </select></label></section>
      <SectionClasswork key={section} api={api} section={section}/>
    </>}
  </div>;
}

function SectionClasswork({api, section}: {api: Client; section: string}) {
  const [posts, setPosts] = useState<ClassPost[]>();
  const [rosterPost, setRosterPost] = useState<ClassPost>();
  const [mode, setMode] = useState<SubmissionMode>("none");
  const [editing, setEditing] = useState<ClassPost>();
  const [kind, setKind] = useState<ClassPost["kind"]>("homework");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    api.classPosts(section).then(data => { if (active) setPosts(data); })
      .catch(error => { if (active) setError(message(error)); });
    return () => { active = false; };
  }, [api, section]);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const file = data.get("attachment");
      const remove = data.get("remove_attachment") === "on";
      if (remove && file instanceof File && file.name) throw new Error("Choose either replace or remove.");
      const attachment = file instanceof File && file.name
        ? {attachment_name: file.name, attachment_data: await encodeAttachment(file)}
        : {remove_attachment: remove};
      await api.saveClassPost({
        ...attachment,
        id: editing?.id, section_id: section, kind, title: String(data.get("title")),
        subject: String(data.get("subject")), details: String(data.get("details")),
        due_on: kind === "homework" ? String(data.get("due")) : null,
        submission_mode: kind === "homework" ? mode : "none",
        maximum_marks: data.get("maximum_marks") ? Number(data.get("maximum_marks")) : null,
        published: data.get("published") === "on",
      });
      form.reset();
      setEditing(undefined);
      setMode("none");
      setRosterPost(undefined);
      setPosts(await api.classPosts(section));
      setNotice("Class post saved.");
    } catch (error) { setError(message(error)); }
    finally { setBusy(false); }
  }

  return <div className="attendance-workspace"><div className="directory">
    <section className="card"><h2>{editing ? "Edit class post" : "Add a class post"}</h2>
      {error && <p className="error" role="alert">{error}</p>}
      {notice && <p className="save-feedback" role="status">{notice}</p>}
      <form key={editing?.id ?? "new"} onSubmit={event => void save(event)}>
        <label>Type<select value={kind} onChange={event => setKind(event.target.value === "diary" ? "diary" : "homework")}>
          <option value="homework">Homework</option><option value="diary">Class diary</option>
        </select></label>
        <label>Title<input name="title" maxLength={160} defaultValue={editing?.title} required/></label>
        <label>Subject<input name="subject" maxLength={160} defaultValue={editing?.subject} required/></label>
        {kind === "homework" && <label>Due date<input name="due" type="date" defaultValue={editing?.due_on ?? ""} required/></label>}
        {kind === "homework" && <label>Submission method<select value={mode} onChange={event => setMode(event.target.value as SubmissionMode)}>
          <option value="none">No submission</option><option value="online">Online</option><option value="offline">In class</option>
        </select></label>}
        {kind === "homework" && mode !== "none" && <label>Maximum marks<input name="maximum_marks" type="number"
          min="0.01" max="99999.99" step="0.01" defaultValue={editing?.maximum_marks ?? ""}/></label>}
        <label>Details<textarea name="details" rows={5} maxLength={5000} defaultValue={editing?.details} required/></label>
        <label>{editing?.attachment_name ? "Replace attachment" : "Attachment"} (PDF, PNG or JPEG, up to 2 MB)
          <input name="attachment" type="file" accept="application/pdf,image/png,image/jpeg"/>
        </label>
        {editing?.attachment_name && <label className="class-post-publish">
          <input type="checkbox" name="remove_attachment"/> Remove {editing.attachment_name}
        </label>}
        <label className="class-post-publish"><input type="checkbox" name="published" defaultChecked={editing?.published}/> Show in family portal</label>
        <button className="primary" disabled={busy}>Save class post</button>
        {editing && <button type="button" className="secondary" disabled={busy} onClick={() => { setEditing(undefined); setKind("homework"); setMode("none"); }}>Cancel edit</button>}
      </form>
    </section>
    <section className="card"><h2>Class diary and homework</h2>
      {posts ? <ClassPostList posts={posts} submissions={setRosterPost}
        edit={post => { if (!busy) { setEditing(post); setKind(post.kind); setMode(post.submission_mode); } }}/>
        : !error && <p role="status">Loading class posts…</p>}
    </section>
  </div>{rosterPost && <HomeworkRoster key={rosterPost.id} api={api} post={rosterPost} close={() => setRosterPost(undefined)}/>}</div>;
}
