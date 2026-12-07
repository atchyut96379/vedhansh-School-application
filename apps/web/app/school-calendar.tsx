"use client";

import {type FormEvent, useEffect, useState} from "react";
import {type AttendanceSection, type ClassRecord, type NamedRecord, type SchoolEvent, type SchoolEventInput,
  type EventReminder, type EventResponse, type createClient, calendarMonth, eventCategories, eventIsHoliday, eventWhen, eventReminderLabel, lessonTime, sectionLabel} from "@vedhansh/api-client";

import {encodeAttachment} from "./encode-attachment";

type Client = ReturnType<typeof createClient>;
const weekdays = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const dateLabel = (year: number, month: number, day: number) =>
  [String(year).padStart(4, "0"), String(month + 1).padStart(2, "0"), String(day).padStart(2, "0")].join("-");
const message = (error: unknown) => error instanceof Error ? error.message : "Please try again.";

function minute(value: FormDataEntryValue | null) {
  if (!value) return null;
  const [hour, minutes] = String(value).split(":").map(Number);
  return hour * 60 + minutes;
}

export function SchoolCalendar({api, student, admin = false, branches = [], years = []}: {
  api: Client; student?: string; admin?: boolean; branches?: NamedRecord[]; years?: NamedRecord[];
}) {
  const [month, setMonth] = useState(() => calendarMonth(new Date()));
  const [items, setItems] = useState<SchoolEvent[]>();
  const [reminders, setReminders] = useState<EventReminder[]>([]);
  const [sections, setSections] = useState<AttendanceSection[]>([]);
  const [classes, setClasses] = useState<ClassRecord[]>([]);
  const [holidays, setHolidays] = useState(false);
  const [view, setView] = useState<"month" | "week" | "list">("month");
  const [week, setWeek] = useState(0);
  const [selected, setSelected] = useState<SchoolEvent>();
  const [editing, setEditing] = useState<SchoolEvent>();
  const [open, setOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [responding, setResponding] = useState(false);
  const [error, setError] = useState("");
  const year = month.getFullYear();
  const monthIndex = month.getMonth();
  const days = new Date(year, monthIndex + 1, 0).getDate();
  const leading = (month.getDay() + 6) % 7;
  const grid = Array.from({length: Math.ceil((days + leading) / 7) * 7}, (_, index) => index - leading + 1);
  const matches = items?.filter(item => eventIsHoliday(item) === holidays) ?? [];
  const visibleDays = view === "week" ? grid.slice(week * 7, week * 7 + 7) : grid;

  useEffect(() => {
    let active = true;
    Promise.all([api.schoolEvents(year, monthIndex + 1, student), api.schoolEventReminders(student)])
      .then(([data, upcoming]) => { if (active) { setItems(data); setReminders(upcoming); } })
      .catch(error => { if (active) setError(message(error)); });
    return () => { active = false; };
  }, [api, student, year, monthIndex]);

  useEffect(() => {
    if (!admin) return;
    let active = true;
    Promise.all([api.attendanceSections(), api.academicSetup()]).then(([roster, setup]) => {
      if (active) { setSections(roster); setClasses(setup.classes); }
    }).catch(error => { if (active) setError(message(error)); });
    return () => { active = false; };
  }, [admin, api]);

  function move(next: Date) {
    if (responding || saving || next.getFullYear() < 1900 || next.getFullYear() > 9998 || next.getTime() === month.getTime()) return;
    setItems(undefined);
    setSelected(undefined);
    setError("");
    setWeek(0);
    setMonth(next);
  }

  async function respond(event: SchoolEvent, action: Pick<EventResponse, "attendance" | "acknowledge">) {
    if (!student) return;
    setResponding(true);
    setError("");
    try {
      await api.respondToSchoolEvent({event_id: event.id, student_id: student, revision: event.revision, ...action});
      const data = await api.schoolEvents(year, monthIndex + 1, student);
      setItems(data);
      setSelected(data.find(item => item.id === event.id));
    } catch (error) { setError(message(error)); }
    finally { setResponding(false); }
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const [target, id] = String(data.get("audience")).split(":");
    setSaving(true);
    setError("");
    try {
      const file = data.get("attachment");
      const remove = data.get("remove_attachment") === "on";
      if (remove && file instanceof File && file.name) throw new Error("Choose either replace or remove.");
      const attachment = file instanceof File && file.name
        ? {attachment_name: file.name, attachment_data: await encodeAttachment(file)}
        : {remove_attachment: remove};
      await api.saveSchoolEvent({
        ...attachment,
        id: editing?.id, class_id: target === "class" ? id : null, section_id: target === "section" ? id : null,
        title: String(data.get("title")), category: data.get("category") as SchoolEventInput["category"],
        location: String(data.get("location")), description: String(data.get("description")),
        start_on: String(data.get("start")), end_on: String(data.get("end")),
        start_minute: minute(data.get("start_time")), end_minute: minute(data.get("end_time")),
        allow_rsvp: data.get("allow_rsvp") === "on", requires_acknowledgement: data.get("requires_ack") === "on", show_reminder: data.get("reminder") === "on",
      });
      const [updatedEvents, upcoming] = await Promise.all([api.schoolEvents(year, monthIndex + 1, student), api.schoolEventReminders(student)]);
      setItems(updatedEvents);
      setReminders(upcoming);
      setOpen(false);
      setEditing(undefined);
    } catch (error) { setError(message(error)); }
    finally { setSaving(false); }
  }

  return <section className="card student-directory">
    <header className="directory-toolbar"><h2>School calendar</h2>
      {admin && <button className="primary" aria-expanded={open} disabled={saving}
        onClick={() => { setOpen(!open); setEditing(undefined); }}>{open ? "Close form" : "Add event"}</button>}
    </header>
    {error && <p role="alert" className="error">{error}</p>}
    {open && <form key={editing?.id ?? "new"} className="directory-add" onSubmit={event => void save(event)}>
      <label>Title<input name="title" required maxLength={160} defaultValue={editing?.title}/></label>
      <label>Category<select name="category" defaultValue={editing?.category ?? (holidays ? "Holiday" : "General")}>
        {eventCategories.map(item => <option key={item}>{item}</option>)}</select></label>
      <label>Audience<select name="audience" defaultValue={editing?.section_id ? "section:" + editing.section_id
        : editing?.class_id ? "class:" + editing.class_id : ""}>
        <option value="">Whole school</option>
        {!!classes.length && <optgroup label="Classes">{classes.map(item => <option key={item.id} value={"class:" + item.id}>
          {[item.name, branches.find(branch => branch.id === item.branch_id)?.name, years.find(y => y.id === item.year_id)?.name]
            .filter(Boolean).join(" · ")}</option>)}</optgroup>}
        {!!sections.length && <optgroup label="Sections">{sections.map(item =>
          <option key={item.id} value={"section:" + item.id}>{sectionLabel(item)}</option>)}</optgroup>}
      </select></label>
      <label>Location<input name="location" maxLength={160} defaultValue={editing?.location}/></label>
      <label>Start date<input name="start" type="date" required defaultValue={editing?.start_on ?? dateLabel(year, monthIndex, 1)}/></label>
      <label>End date<input name="end" type="date" required defaultValue={editing?.end_on ?? dateLabel(year, monthIndex, 1)}/></label>
      <label>Start time<input name="start_time" type="time" defaultValue={editing?.start_minute == null ? "" : lessonTime(editing.start_minute)}/></label>
      <label>End time<input name="end_time" type="time" defaultValue={editing?.end_minute == null ? "" : lessonTime(editing.end_minute)}/></label>
      <label className="announcement-details">Description<textarea name="description" maxLength={2000} defaultValue={editing?.description}/></label>
      <label className="class-post-publish"><input name="allow_rsvp" type="checkbox" defaultChecked={editing?.allow_rsvp}/>
        Ask guardians to RSVP</label>
      <label className="class-post-publish"><input name="requires_ack" type="checkbox" defaultChecked={editing?.requires_acknowledgement}/>
        Require guardian acknowledgement</label>
      <label className="class-post-publish"><input name="reminder" type="checkbox" defaultChecked={editing?.show_reminder ?? true}/>
        Show an in-app reminder</label>
      <label>{editing?.attachment_name ? "Replace attachment" : "Attachment"} (PDF, DOCX, PNG or JPEG, up to 2 MB)
        <input type="file" name="attachment" accept=".pdf,.docx,.jpg,.jpeg,.png"/></label>
      {editing?.attachment_name && <label className="class-post-publish">
        <input type="checkbox" name="remove_attachment"/> Remove {editing.attachment_name}</label>}
      {editing && (editing.allow_rsvp || editing.requires_acknowledgement) &&
        <p className="muted">Changes to the event require fresh responses.</p>}
      <button className="primary" disabled={saving}>Save event</button>
    </form>}
    {!!reminders.length && <section aria-label="Upcoming events">
      <h3>Upcoming events</h3>
      <div className="directory-table-wrap"><table className="directory-table">
        <thead><tr><th scope="col">Event</th><th scope="col">Starts</th><th scope="col">Location</th></tr></thead>
        <tbody>{reminders.map(item => <tr key={item.id}><th scope="row">{item.title}</th>
          <td>{eventReminderLabel(item.days_remaining)} · {item.start_on}{item.start_minute == null ? "" : " " + lessonTime(item.start_minute)}</td>
          <td>{item.location || "—"}</td></tr>)}</tbody>
      </table></div>
    </section>}
    <div className="announcement-actions">
      <button className="secondary" aria-pressed={!holidays} onClick={() => { setHolidays(false); setSelected(undefined); }}>Events</button>
      <button className="secondary" aria-pressed={holidays} onClick={() => { setHolidays(true); setSelected(undefined); }}>Holidays</button>
    </div>
    <div className="directory-filters">
      <label>Month<input type="month" min="1900-01" max="9998-12" value={dateLabel(year, monthIndex, 1).slice(0, 7)}
        onChange={event => {
          const [y, m] = event.target.value.split("-").map(Number);
          if (y >= 1900 && y <= 9998 && m >= 1 && m <= 12) move(new Date(y, m - 1, 1));
        }}/></label>
      <label>View<select value={view} onChange={event => setView(event.target.value as typeof view)}>
        <option value="month">Month</option><option value="week">Week</option><option value="list">List</option></select></label>
      {view === "week" && <label>Week<select value={week} onChange={event => setWeek(Number(event.target.value))}>
        {Array.from({length: grid.length / 7}, (_, index) => <option key={index} value={index}>Week {index + 1}</option>)}
      </select></label>}
    </div>
    <div className="announcement-actions">
      <button className="secondary" onClick={() => move(calendarMonth(month, -1))}>Previous month</button>
      <button className="secondary" onClick={() => move(calendarMonth(month, 1))}>Next month</button>
    </div>
    {!items && !error && <p role="status">Loading calendar…</p>}
    {items && view !== "list" && <div className="directory-table-wrap"><table className="directory-table calendar-grid">
      <thead><tr>{weekdays.map(day => <th scope="col" key={day}>{day}</th>)}</tr></thead>
      <tbody>{Array.from({length: visibleDays.length / 7}, (_, index) => <tr key={index}>
        {visibleDays.slice(index * 7, index * 7 + 7).map(day => {
          const label = dateLabel(year, monthIndex, day);
          return <td key={day}>{day >= 1 && day <= days && <>
            <time dateTime={label}>{day}</time>
            {matches.filter(item => item.start_on <= label && item.end_on >= label).map(item =>
              <button className="secondary" key={item.id} onClick={() => setSelected(item)}>{item.title}</button>)}
          </>}</td>;
        })}
      </tr>)}</tbody>
    </table></div>}
    {items && view === "list" && (matches.length ? <div className="directory-table-wrap"><table className="directory-table">
      <thead><tr><th scope="col">Title</th><th scope="col">Category</th><th scope="col">When</th><th scope="col">Location</th></tr></thead>
      <tbody>{matches.map(item => <tr key={item.id}><th scope="row">
        <button className="secondary" onClick={() => setSelected(item)}>{item.title}</button>
      </th><td>{item.category}</td><td>{eventWhen(item)}</td><td>{item.location || "—"}</td></tr>)}</tbody>
    </table></div> : <p className="muted">{holidays ? "No holidays this month." : "No events this month."}</p>)}
    {selected && <section className="directory-add"><div className="announcement-details">
      <h3>{selected.title}</h3><p>{selected.category} · {eventWhen(selected)}</p>
      {selected.location && <p>{selected.location}</p>}
      {selected.description && <p className="class-post-details">{selected.description}</p>}
      {selected.attachment_name && <p><a href={"/api/school/school-event-attachment?" + new URLSearchParams({event_id: selected.id})}>
        {selected.attachment_name}</a></p>}
      {selected.response_summary && (selected.allow_rsvp || selected.requires_acknowledgement) && <div>
        {selected.allow_rsvp && <p>{selected.response_summary.attending} attending · {selected.response_summary.declined} declined</p>}
        {selected.requires_acknowledgement && <p>{selected.response_summary.acknowledged} acknowledged</p>}
      </div>}
      {!!student && <div>
        {selected.allow_rsvp && <p>RSVP · {selected.attendance === "attending" ? "Attending" : selected.attendance === "declined" ? "Declined" : "Pending"}</p>}
        {selected.requires_acknowledgement && <p>Parent acknowledgement · {selected.acknowledged ? "Received" : "Pending"}</p>}
        {selected.can_respond && <div className="announcement-actions">
          {selected.allow_rsvp && <>
            <button className="secondary" aria-pressed={selected.attendance === "attending"} disabled={responding}
              onClick={() => void respond(selected, {attendance: "attending"})}>Attending</button>
            <button className="secondary" aria-pressed={selected.attendance === "declined"} disabled={responding}
              onClick={() => void respond(selected, {attendance: "declined"})}>Decline</button>
          </>}
          {selected.requires_acknowledgement && !selected.acknowledged && <button className="secondary" disabled={responding}
            onClick={() => void respond(selected, {acknowledge: true})}>Acknowledge</button>}
        </div>}
      </div>}
      <div className="announcement-actions">
        <button className="secondary" disabled={responding} onClick={() => setSelected(undefined)}>Close details</button>
        {admin && <button className="secondary" onClick={() => { setEditing(selected); setSelected(undefined); setOpen(true); }}>Edit event</button>}
      </div>
    </div></section>}
  </section>;
}
