"use client";

import {Fragment, type FormEvent, useEffect, useState} from "react";
import {type Announcement, type AnnouncementInput, type AttendanceSection, type ClassRecord, type NamedRecord, type createClient, announcementCategories, announcementGroups, announcementPriorities, announcementPublication, sectionLabel} from "@vedhansh/api-client";

import {encodeAttachment} from "./encode-attachment";

type Client = ReturnType<typeof createClient>;
const message = (error: unknown) => error instanceof Error ? error.message : "Please try again.";

const months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

export function AnnouncementsTable({items, sections, edit, acknowledge, circulars = false}: {
  items: Announcement[]; sections?: AttendanceSection[]; edit?: (item: Announcement) => void;
  acknowledge?: (id: string) => Promise<void>; circulars?: boolean;
}) {
  const [opened, setOpened] = useState("");
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [year, setYear] = useState("");
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  const [month, setMonth] = useState("");
  const [calendarYear, setCalendarYear] = useState("");
  const count = 6 + Number(!!sections) + Number(circulars);
  const calendarYears = Array.from(new Set(items.flatMap(item => item.publish_on ? [item.publish_on.slice(0, 4)] : []))).sort().reverse();
  const term = search.trim().toLowerCase();
  const years = Array.from(new Map(items.flatMap(item =>
    item.academic_year_id && item.academic_year ? [[item.academic_year_id, item.academic_year] as const] : [],
  ))).sort(([, a], [, b]) => b.localeCompare(a));
  const matches = items.filter(item => (!category || category === item.category)
    && (!year || (item.academic_year_id ?? "no-year") === year)
    && (!month || item.publish_on?.slice(5, 7) === month)
    && (!calendarYear || item.publish_on?.slice(0, 4) === calendarYear)
    && [item.title, item.details, item.circular_number ?? ""].some(value => value.toLowerCase().includes(term)));

  async function markRead(id: string) {
    if (!acknowledge) return;
    setPending(id);
    setError("");
    try { await acknowledge(id); }
    catch (error) { setError(message(error)); }
    finally { setPending(""); }
  }
  if (!items.length && !circulars) return <p className="muted">No announcements yet.</p>;
  return <>
    <div className="directory-filters">
      <label>{circulars ? "Search circulars" : "Search announcements"}<input type="search" value={search} onChange={event => setSearch(event.target.value)}/></label>
      {circulars && <>
        <label>Month<select value={month} onChange={event => setMonth(event.target.value)}>
          <option value="">All months</option>
          {months.map((name, index) => <option key={name} value={String(index + 1).padStart(2, "0")}>{name}</option>)}
        </select></label>
        <label>Publication year<select value={calendarYear} onChange={event => setCalendarYear(event.target.value)}>
          <option value="">All years</option>
          {calendarYears.map(value => <option key={value}>{value}</option>)}
        </select></label>
      </>}
      <label>Category<select value={category} onChange={event => setCategory(event.target.value)}>
        <option value="">All categories</option>
        {announcementCategories.map(item => <option key={item}>{item}</option>)}
      </select></label>
      <label>Academic year<select value={year} onChange={event => setYear(event.target.value)}>
        <option value="">All years</option>
        <option value="no-year">No specific year</option>
        {years.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
      </select></label>
    </div>
    {error && <p className="error" role="alert">{error}</p>}
    {matches.length ? <div className="directory-table-wrap" role="region" aria-label={circulars ? "Circulars table" : "Announcements table"} tabIndex={0}>
    <table className="directory-table"><thead><tr>{circulars && <th scope="col">Number</th>}<th scope="col">Title</th>
      {sections && <th scope="col">Audience</th>}<th scope="col">Category</th><th scope="col">Priority</th>
      <th scope="col">Publication</th><th scope="col">{edit ? "Expiry" : "Status"}</th><th scope="col">Action</th>
    </tr></thead><tbody>{matches.map(item => {
      const section = sections?.find(section => section.id === item.section_id);
      const place = [
        item.target_class_name, item.target_branch_name, item.target_class_name ? item.academic_year : null,
      ].filter(Boolean).join(" · ");
      const audience = item.target_group ? announcementGroups[item.target_group]
        : item.target_admission_number ? "Student " + item.target_admission_number : place;
      return <Fragment key={item.id}><tr>
        {circulars && <td>{item.circular_number}</td>}<th scope="row">{item.title}</th>
        {sections && <td>{section ? sectionLabel(section) : audience || (item.section_id ? "Section" : "Whole school")}</td>}
        <td>{item.category}</td><td>{item.priority}</td>
        <td>{announcementPublication(item)}</td>
        <td>{edit ? item.expires_on ?? "—" : item.is_read ? "Read" : "Unread"}</td>
        <td><div className="announcement-actions">
          <button className="secondary" aria-expanded={opened === item.id} onClick={() => setOpened(opened === item.id ? "" : item.id)}>
            {opened === item.id ? "Close" : "View"}
          </button>
          {edit && <button className="secondary" onClick={() => edit(item)}>Edit</button>}
        </div></td>
      </tr>
      {opened === item.id && <tr><td colSpan={count}><p className="class-post-details">{item.details}</p>
        {item.publisher_name && <p className="muted">Published by {item.publisher_name}</p>}
        {item.attachment_name && <p><a href={"/api/school/announcement-attachment?" + new URLSearchParams({announcement_id: item.id})}>
          {item.attachment_name}</a></p>}
        {acknowledge && !item.is_read && <button className="secondary" disabled={!!pending} onClick={() => void markRead(item.id)}>
          {pending === item.id ? "Saving…" : "Mark as read"}</button>}
      </td></tr>}
      </Fragment>;
    })}</tbody></table>
  </div> : circulars ? <div className="circular-empty">
    <span className="circular-empty-art" aria-hidden="true"><i/><i/></span>
    <p className="muted">{month || calendarYear || search || year || category ? "No circulars match your filters." : "No circulars yet."}</p>
  </div> : <p className="muted">No announcements match your filters.</p>}</>;
}

export function AnnouncementsPanel({api, admin, branches, years, circulars = false}: {
  api: Client; admin: boolean; branches: NamedRecord[]; years: NamedRecord[]; circulars?: boolean;
}) {
  const [items, setItems] = useState<Announcement[]>();
  const [sections, setSections] = useState<AttendanceSection[]>();
  const [classes, setClasses] = useState<ClassRecord[]>();
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState<Announcement>();
  const [studentTarget, setStudentTarget] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let active = true;
    Promise.all([
      api.announcements(circulars), admin ? api.attendanceSections() : undefined, admin ? api.academicSetup() : undefined,
    ]).then(([data, available, setup]) => {
      if (active) { setItems(data); setSections(available); setClasses(setup?.classes); }
    }).catch(error => { if (active) setError(message(error)); });
    return () => { active = false; };
  }, [api, admin, circulars]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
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
      const [target, id] = String(data.get("audience")).split(":");
      await api.saveAnnouncement({
        ...attachment,
        circular_number: circulars ? String(data.get("circular_number")).trim() : undefined,
        id: editing?.id, section_id: target === "section" ? id : null,
        target_branch_id: target === "branch" ? id : null,
        target_class_id: target === "class" ? id : null,
        target_group: target === "group" ? id as AnnouncementInput["target_group"] : null,
        target_admission_number: target === "student" ? String(data.get("admission_number")).trim() : null,
        title: String(data.get("title")), details: String(data.get("details")),
        publish_on: String(data.get("publish")) || null, publish_time: String(data.get("publish_time")) || null,
        expires_on: String(data.get("expires")) || null,
        category: data.get("category") as AnnouncementInput["category"],
        priority: data.get("priority") as AnnouncementInput["priority"],
      });
      setOpen(false);
      setEditing(undefined);
      setItems(await api.announcements(circulars));
      setNotice(circulars ? "Circular saved." : "Announcement saved.");
    } catch (error) { setError(message(error)); }
    finally { setBusy(false); }
  }

  return <section className="card student-directory">
    {admin && <header className="directory-toolbar"><h2>{circulars ? (editing ? "Edit circular" : "Circular history") : editing ? "Edit announcement" : "School announcements"}</h2>
      <button className="primary" aria-expanded={open} disabled={busy || !sections || !classes} onClick={() => { setOpen(!open); setEditing(undefined); setStudentTarget(false); }}>
        {open ? "Close form" : circulars ? "Add circular" : "Add announcement"}
      </button>
    </header>}
    {error && <p role="alert" className="error">{error}</p>}
    {notice && <p role="status" className="save-feedback">{notice}</p>}
    {open && admin && <form key={editing?.id ?? "new"} className="directory-add announcement-form" onSubmit={event => void submit(event)}>
      {circulars && <label>Circular number<input name="circular_number"
        maxLength={40} defaultValue={editing?.circular_number ?? ""} required/></label>}
      <label>Title<input name="title" maxLength={160} defaultValue={editing?.title} required/></label>
      <label>Audience<select name="audience" onChange={event => setStudentTarget(event.target.value === "student")} defaultValue={
        editing?.section_id ? "section:" + editing.section_id : editing?.target_class_id ? "class:" + editing.target_class_id
          : editing?.target_branch_id ? "branch:" + editing.target_branch_id : editing?.target_group ? "group:" + editing.target_group
            : editing?.target_admission_number ? "student" : ""}>
        <option value="">Whole school</option>
        <optgroup label="People">
          {Object.entries(announcementGroups).map(([key, label]) => <option key={key} value={"group:" + key}>{label}</option>)}
          <option value="student">Individual student and linked guardians</option>
        </optgroup>
        {!!branches.length && <optgroup label="Branches">{branches.map(item =>
          <option key={item.id} value={"branch:" + item.id}>{item.name}</option>)}</optgroup>}
        {!!classes?.length && <optgroup label="Classes">{classes.map(item =>
          <option key={item.id} value={"class:" + item.id}>
            {[item.name, branches.find(branch => branch.id === item.branch_id)?.name,
              years.find(year => year.id === item.year_id)?.name].filter(Boolean).join(" · ")}
          </option>)}</optgroup>}
        {!!sections?.length && <optgroup label="Sections">{sections.map(item =>
          <option key={item.id} value={"section:" + item.id}>{sectionLabel(item)}</option>)}</optgroup>}
      </select></label>
      {studentTarget && <label>Student admission number
        <input name="admission_number" maxLength={40} defaultValue={editing?.target_admission_number ?? ""} required/>
      </label>}
      <label>Publish date<input type="date" name="publish" defaultValue={editing?.publish_on ?? ""}/></label>
      <label>Publish time ({editing?.publication_timezone ?? items?.[0]?.publication_timezone ?? "school time"})
        <input type="time" name="publish_time" step={60} defaultValue={editing?.publish_time?.slice(0, 5) ?? ""}/>
      </label>
      <label>Expiry date<input type="date" name="expires" defaultValue={editing?.expires_on ?? ""}/></label>
      <label>Category<select name="category" defaultValue={editing?.category ?? "General"}>
        {announcementCategories.map(item => <option key={item}>{item}</option>)}
      </select></label>
      <label>Priority<select name="priority" defaultValue={editing?.priority ?? "Normal"}>
        {announcementPriorities.map(item => <option key={item}>{item}</option>)}
      </select></label>
      <label className="announcement-details">{circulars ? "Circular details" : "Announcement"}<textarea name="details" rows={4} maxLength={5000} defaultValue={editing?.details} required/></label>
      <label>{editing?.attachment_name ? "Replace attachment" : "Attachment"} ({circulars ? "PDF, DOCX, PNG or JPEG" : "PDF, PNG or JPEG"}, up to 2 MB)
        <input name="attachment" type="file" accept={"application/pdf,image/png,image/jpeg" + (circulars ? ",.docx" : "")}/>
      </label>
      {editing?.attachment_name && <label className="class-post-publish">
        <input type="checkbox" name="remove_attachment"/> Remove {editing.attachment_name}
      </label>}
      <p className="muted">Leave the date and time blank for a draft. A date without a time publishes at the start of that school day.</p>
      <button className="primary" disabled={busy}>{circulars ? "Save circular" : "Save announcement"}</button>
    </form>}
    {items ? <AnnouncementsTable circulars={circulars} items={items} sections={sections} acknowledge={admin ? undefined : async id => {
      await api.acknowledgeAnnouncement(id);
      setItems(current => current?.map(item => item.id === id ? {...item, is_read: true} : item));
    }} edit={admin ? item => { if (!busy) { setEditing(item); setStudentTarget(!!item.target_admission_number); setOpen(true); } } : undefined}/>
      : !error && <p role="status">{circulars ? "Loading circulars…" : "Loading announcements…"}</p>}
  </section>;
}
