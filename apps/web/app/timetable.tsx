"use client";

import {type FormEvent, useEffect, useState} from "react";
import {
  type AttendanceSection, type createClient, type Lesson, type TeacherRecord, lessonTime, sectionLabel, weekdays,
} from "@vedhansh/api-client";

type Client = ReturnType<typeof createClient>;
const errorMessage = (error: unknown) => error instanceof Error ? error.message : "Please try again.";

export function TimetablePanel({api, admin}: {api: Client; admin: boolean}) {
  const [sections, setSections] = useState<AttendanceSection[]>();
  const [selected, setSelected] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api.attendanceSections().then(items => {
      if (active) { setSections(items); setSelected(items[0]?.id ?? ""); }
    }).catch(error => { if (active) setError(errorMessage(error)); });
    return () => { active = false; };
  }, [api]);

  return <div className="attendance-workspace">
    {error && <p role="alert" className="error">{error}</p>}
    {!sections && !error && <p role="status">Loading sections…</p>}
    {sections?.length === 0 && <p className="card">No sections available for scheduling.</p>}
    {!!sections?.length && <>
      <div className="card"><label>Section<select value={selected} onChange={event => setSelected(event.target.value)}>
        {sections.map(section => <option key={section.id} value={section.id}>{sectionLabel(section)}</option>)}
      </select></label></div>
      <WeeklySchedule key={selected} api={api} admin={admin} sectionId={selected}/>
    </>}
  </div>;
}

function WeeklySchedule({api, admin, sectionId}: {api: Client; admin: boolean; sectionId: string}) {
  const [lessons, setLessons] = useState<Lesson[]>();
  const [teachers, setTeachers] = useState<TeacherRecord[]>();
  const [editing, setEditing] = useState<Lesson>();
  const [removing, setRemoving] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<{error: boolean; text: string}>();

  useEffect(() => {
    let active = true;
    const setup = admin ? api.staffSetup() : Promise.resolve(undefined);
    Promise.all([api.timetable(sectionId), setup]).then(([rows, staff]) => {
      if (active) {
        setLessons(rows);
        setTeachers(staff?.teachers.filter(teacher =>
          staff.assignments.some(item => item.section_id === sectionId && item.account_id === teacher.id)));
      }
    }).catch(error => { if (active) setFeedback({error: true, text: errorMessage(error)}); });
    return () => { active = false; };
  }, [api, admin, sectionId]);

  async function change(action: () => Promise<void>, success: string) {
    setBusy(true);
    setFeedback(undefined);
    try {
      await action();
      setLessons(await api.timetable(sectionId));
      setFeedback({error: false, text: success});
    } catch (error) {
      setFeedback({error: true, text: errorMessage(error)});
    } finally { setBusy(false); }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const minutes = (name: string) => {
      const [hour, minute] = String(data.get(name)).split(":").map(Number);
      return hour * 60 + minute;
    };
    void change(async () => {
      await api.saveLesson({
        id: editing?.id, section_id: sectionId, teacher_id: String(data.get("teacher")),
        subject: String(data.get("subject")), room: String(data.get("room")), weekday: Number(data.get("weekday")),
        start_minute: minutes("starts"), end_minute: minutes("ends"),
      });
      form.reset();
      setEditing(undefined);
    }, "Lesson saved.");
  }

  return <div className={admin ? "directory" : undefined}>
    {admin && <section className="card"><h2>{editing ? "Edit lesson" : "Add a lesson"}</h2>
      {teachers?.length === 0 && <p className="muted">Assign a teacher to this section in Teachers before scheduling a lesson.</p>}
      {!!teachers?.length && <form key={editing?.id ?? "new"} onSubmit={submit}>
        <label>Subject<input name="subject" required maxLength={160} defaultValue={editing?.subject}/></label>
        <label>Room<input name="room" required maxLength={160} defaultValue={editing?.room}/></label>
        <label>Teacher<select name="teacher" defaultValue={editing?.teacher_id} required>
          <option value="">Select a teacher</option>{teachers.map(teacher => <option key={teacher.id} value={teacher.id}>{teacher.name} · {teacher.email}</option>)}
        </select></label>
        <label>Weekday<select name="weekday" defaultValue={editing?.weekday ?? 1}>
          {weekdays.map((day, index) => <option key={day} value={index + 1}>{day}</option>)}
        </select></label>
        <div className="attendance-filters">
          <label>Start time<input name="starts" type="time" required defaultValue={editing && lessonTime(editing.start_minute)}/></label>
          <label>End time<input name="ends" type="time" required defaultValue={editing && lessonTime(editing.end_minute)}/></label>
        </div>
        <button className="primary" disabled={busy}>Save lesson</button>
        {editing && <button type="button" className="secondary" disabled={busy} onClick={() => setEditing(undefined)}>Cancel edit</button>}
      </form>}
      {feedback && <p className={feedback.error ? "error" : "save-feedback"} role={feedback.error ? "alert" : "status"}>{feedback.text}</p>}
    </section>}
    <section className="card"><h2>Weekly schedule</h2>
      {!admin && feedback && <p className="error" role="alert">{feedback.text}</p>}
      {!lessons && !feedback && <p role="status">Loading timetable…</p>}
      {lessons?.length === 0 && <p className="muted">No lessons scheduled for this section.</p>}
      {weekdays.map((day, index) => {
        const rows = lessons?.filter(lesson => lesson.weekday === index + 1) ?? [];
        return rows.length > 0 && <div key={day} className="schedule-day"><h3>{day}</h3>
          <ul className="student-list">{rows.map(lesson => <li key={lesson.id}>
            <strong>{lesson.subject}</strong>
            <span>{lessonTime(lesson.start_minute)}–{lessonTime(lesson.end_minute)} · {lesson.room} · {lesson.teacher_name}</span>
            {admin && <div className="pagination">
              {removing === lesson.id ? <>
                <button type="button" disabled={busy} onClick={() => void change(async () => {
                  await api.removeLesson(lesson.id);
                  setRemoving(undefined);
                  if (editing?.id === lesson.id) setEditing(undefined);
                }, "Lesson removed.")}>Confirm removal</button>
                <button type="button" disabled={busy} onClick={() => setRemoving(undefined)}>Cancel</button>
              </> : <>
                <button type="button" disabled={busy} onClick={() => { setEditing(lesson); setRemoving(undefined); }}>Edit</button>
                <button type="button" disabled={busy} onClick={() => setRemoving(lesson.id)}>Remove</button>
              </>}
            </div>}
          </li>)}</ul>
        </div>;
      })}
    </section>
  </div>;
}
