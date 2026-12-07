"use client";

import {type FormEvent, useEffect, useState} from "react";
import {type AttendanceSection, type ClassRecord, type MaterialInput, type NamedRecord, type StudyMaterial,
  type createClient, materialKinds, newStudyMaterials, sectionLabel} from "@vedhansh/api-client";
import {encodeAttachment} from "./encode-attachment";

type Client = ReturnType<typeof createClient>;
const message = (error: unknown) => error instanceof Error ? error.message : "Please try again.";

export function StudyMaterialsPanel({api, student, staff = false, admin = false, branches = [], years = []}: {
  api: Client; student?: string; staff?: boolean; admin?: boolean; branches?: NamedRecord[]; years?: NamedRecord[];
}) {
  const [items, setItems] = useState<StudyMaterial[]>();
  const [sections, setSections] = useState<AttendanceSection[]>([]);
  const [classes, setClasses] = useState<ClassRecord[]>([]);
  const [editing, setEditing] = useState<StudyMaterial>();
  const [kind, setKind] = useState<MaterialInput["kind"]>("document");
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [downloading, setDownloading] = useState("");
  const [marking, setMarking] = useState("");
  const [showNew, setShowNew] = useState(false);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [subject, setSubject] = useState("");
  const [chapter, setChapter] = useState("");
  const unread = newStudyMaterials(items ?? []);
  const subjects = Array.from(new Set(items?.map(item => item.subject))).sort();
  const chapters = Array.from(new Set(items?.filter(item => !subject || item.subject === subject).map(item => item.chapter))).sort();
  const term = search.trim().toLowerCase();
  const matches = (showNew ? unread : items)?.filter(item => (!subject || item.subject === subject) && (!chapter || item.chapter === chapter)
    && [item.title, item.subject, item.chapter, item.description].some(value => value.toLowerCase().includes(term)));

  useEffect(() => {
    let active = true;
    Promise.all([api.studyMaterials(student), staff ? api.attendanceSections() : [], admin ? api.academicSetup() : undefined])
      .then(([data, assigned, academic]) => {
        if (active) { setItems(data); setSections(assigned); setClasses(academic?.classes ?? []); }
      }).catch(error => { if (active) setError(message(error)); });
    return () => { active = false; };
  }, [api, student, staff, admin]);

  async function markRead(id: string) {
    setError("");
    setMarking(id);
    try {
      await api.markStudyMaterialRead(id, student);
      setItems(current => current?.map(item => item.id === id ? {...item, is_new: false} : item));
    } catch (error) { setError(message(error)); }
    finally { setMarking(""); }
  }

  async function download(id: string) {
    setError("");
    setDownloading(id);
    try {
      const {path} = await api.studyMaterialDownload(id);
      window.location.assign("/api/school" + path);
    } catch (error) { setError(message(error)); }
    finally { setDownloading(""); }
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const [audience, id] = String(data.get("audience")).split(":");
    const section = audience === "section" ? sections.find(item => item.id === id) : undefined;
    const file = data.get("file");
    const remove = data.get("remove") === "on";
    setError("");
    setBusy(true);
    try {
      if (remove && file instanceof File && file.name) throw new Error("Choose either replace or remove.");
      const attachment = file instanceof File && file.name
        ? {attachment_name: file.name, attachment_data: await encodeAttachment(file, kind === "video" ? 10 : 2)} : {remove_attachment: remove};
      await api.saveStudyMaterial({...attachment, id: editing?.id, class_id: section?.class_id ?? id,
        section_id: section?.id ?? null, title: String(data.get("title")), subject: String(data.get("subject")),
        chapter: String(data.get("chapter")), kind,
        description: String(data.get("description")), url: String(data.get("url")).trim() || null,
        published: data.get("published") === "on"});
      setItems(await api.studyMaterials(student));
      setOpen(false);
      setEditing(undefined);
    } catch (error) { setError(message(error)); }
    finally { setBusy(false); }
  }

  return <section className="card student-directory">
    <header className="directory-toolbar"><h2>Study materials</h2>
      {staff && <button className="primary" disabled={busy || !(sections.length || classes.length)}
        aria-expanded={open} onClick={() => { setEditing(undefined); setKind("document"); setOpen(!open); }}>
        {open ? "Close form" : "Add material"}</button>}
    </header>
    {!!unread.length && <div className="directory-toolbar">
      <p role="status">{unread.length} new {unread.length === 1 ? "study material" : "study materials"}</p>
      <button type="button" className="secondary" aria-pressed={showNew} onClick={() => {
        setShowNew(!showNew); setSearch(""); setSubject(""); setChapter("");
      }}>{showNew ? "Show all materials" : "Show new materials"}</button>
    </div>}
    {showNew && !unread.length && <button type="button" className="secondary" onClick={() => setShowNew(false)}>Show all materials</button>}
    {error && <p role="alert" className="error">{error}</p>}
    {open && <form key={editing?.id ?? "new"} className="directory-add" onSubmit={event => void save(event)}>
      <label>Title<input name="title" required maxLength={160} defaultValue={editing?.title}/></label>
      <label>Subject<input name="subject" required maxLength={160} defaultValue={editing?.subject}/></label>
      <label>Chapter<input name="chapter" required maxLength={160} defaultValue={editing?.chapter}/></label>
      <label>Type<select value={kind} onChange={event => setKind(event.target.value as MaterialInput["kind"])}>{Object.entries(materialKinds).map(([key, label]) =>
        <option key={key} value={key}>{label}</option>)}</select></label>
      <label>Audience<select name="audience" required defaultValue={editing ? editing.section_id
        ? "section:" + editing.section_id : "class:" + editing.class_id : ""}>
        <option value="" disabled>Choose an audience</option>
        {!!classes.length && <optgroup label="Classes">{classes.map(item => <option key={item.id} value={"class:" + item.id}>
          {[item.name, branches.find(branch => branch.id === item.branch_id)?.name, years.find(year => year.id === item.year_id)?.name]
            .filter(Boolean).join(" · ")}</option>)}</optgroup>}
        {!!sections.length && <optgroup label="Sections">{sections.map(item => <option key={item.id}
          value={"section:" + item.id}>{sectionLabel(item)}</option>)}</optgroup>}
      </select></label>
      <label>Learning or video URL<input name="url" type="url" maxLength={2048} defaultValue={editing?.url ?? ""}/></label>
      <label>{editing?.attachment_name ? "Replace file" : "File"}
        {kind === "video" ? " (MP4, up to 10 MB)" : " (PDF, DOCX, PPTX, PNG or JPEG, up to 2 MB)"}
        <input name="file" type="file" accept={kind === "video" ? "video/mp4,.mp4" : ".pdf,.docx,.pptx,.png,.jpg,.jpeg"}/></label>
      {editing?.attachment_name && <label className="class-post-publish">
        <input name="remove" type="checkbox"/>Remove {editing.attachment_name}</label>}
      <label className="announcement-details">Description<textarea name="description" maxLength={2000} defaultValue={editing?.description}/></label>
      <label className="class-post-publish"><input type="checkbox" name="published" defaultChecked={editing?.published}/> Publish to portal</label>
      <button className="primary" disabled={busy}>Save material</button>
    </form>}
    {!items && !error && <p role="status">Loading study materials…</p>}
    {!!items?.length && <div className="directory-filters">
      <label>Search materials<input type="search" value={search} onChange={event => setSearch(event.target.value)}/></label>
      <label>Subject<select value={subject} onChange={event => { setSubject(event.target.value); setChapter(""); }}>
        <option value="">All subjects</option>{subjects.map(value => <option key={value}>{value}</option>)}</select></label>
      <label>Chapter<select value={chapter} onChange={event => setChapter(event.target.value)}>
        <option value="">All chapters</option>{chapters.map(value => <option key={value}>{value}</option>)}</select></label>
    </div>}
    {matches?.length === 0 && <p className="muted">{showNew && !unread.length ? "You’re caught up." : items?.length ? "No materials match your filters." : "No study materials yet."}</p>}
    {!!matches?.length && <div className="directory-table-wrap"><table className="directory-table">
      <thead><tr><th scope="col">Resource</th><th scope="col">Subject</th><th scope="col">Chapter</th>
        <th scope="col">Type</th>{staff && <th scope="col">Status</th>}<th scope="col">Access</th></tr></thead>
      <tbody>{matches.map(item => <tr key={item.id}><th scope="row">{item.title}{item.is_new && <div className="muted">New</div>}
        {item.description && <div className="muted">{item.description}</div>}</th>
        <td>{item.subject}</td><td>{item.chapter}</td><td>{materialKinds[item.kind]}</td>
        {staff && <td>{item.published ? "Published" : "Draft"}</td>}
        <td>{item.attachment_name && <div><button type="button" className="secondary" disabled={!!downloading} onClick={() => void download(item.id)}>
          {downloading === item.id ? "Preparing download…" : "Download " + item.attachment_name}</button></div>}
          {item.url && <div><a href={item.url} target="_blank" rel="noreferrer">Open link</a></div>}
          {item.is_new && <button type="button" className="secondary" disabled={!!marking}
            onClick={() => void markRead(item.id)}>{marking === item.id ? "Saving…" : "Mark as read"}</button>}
          {staff && item.can_edit && <button type="button" className="secondary" disabled={busy}
            onClick={() => { setEditing(item); setKind(item.kind); setOpen(true); }}>Edit</button>}
        </td></tr>)}</tbody>
    </table></div>}
  </section>;
}
