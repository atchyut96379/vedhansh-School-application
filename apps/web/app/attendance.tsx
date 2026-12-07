"use client";

import {Fragment, type FormEvent, useEffect, useState} from "react";
import {
  attendanceLabels, type AttendancePeriod, type AttendanceRow, type AttendanceSection, type AttendanceStatus, lessonTime,
  type createClient, localDate, sectionLabel, type StaffSetup,
} from "@vedhansh/api-client";
import { CorrectionsPanel } from "./attendance-corrections";

type Client = ReturnType<typeof createClient>;
const errorText = (error: unknown) => error instanceof Error ? error.message : "Please try again.";

export function AttendancePanel({api, admin}: {api: Client; admin: boolean}) {
  const [sections, setSections] = useState<AttendanceSection[]>();
  const [sectionId, setSectionId] = useState("");
  const [day, setDay] = useState(localDate);
  const [error, setError] = useState("");
  const [corrections, setCorrections] = useState(false);
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    let active = true;
    api.attendanceSections().then(items => {
      if (active) { setSections(items); setSectionId(items[0]?.id ?? ""); }
    }).catch(error => { if (active) setError(errorText(error)); });
    return () => { active = false; };
  }, [api]);

  return <div className="attendance-workspace">
    <div className="directory-toolbar"><button className="secondary" aria-expanded={corrections}
      onClick={() => setCorrections(!corrections)}>{corrections ? "Close corrections" : "Attendance corrections"}</button></div>
    {corrections && <CorrectionsPanel api={api} admin={admin} revision={revision} onReview={() => setRevision(value => value + 1)}/>}
    {error && <p role="alert" className="error">{error}</p>}
    {!sections && !error && <p role="status">Loading sections…</p>}
    {sections?.length === 0 && <section className="card"><h2>No sections available</h2><p className="muted">Attendance becomes available when a section is set up and assigned to you.</p></section>}
    {!!sections?.length && <>
      <div className="card attendance-filters">
        <label>Section<select value={sectionId} onChange={event => setSectionId(event.target.value)}>
          {sections.map(item => <option key={item.id} value={item.id}>{sectionLabel(item)}</option>)}
        </select></label>
        <label>Date<input type="date" value={day} onChange={event => setDay(event.target.value)}/></label>
      </div>
      {day && <AttendanceDay key={sectionId + day} api={api} sectionId={sectionId} day={day}
        admin={admin} revision={revision} onRequest={() => setRevision(value => value + 1)}/>}
    </>}
  </div>;
}

type RegisterProps = {api: Client; sectionId: string; day: string; admin: boolean; revision: number; onRequest: () => void};

function AttendanceDay({api, sectionId, day, admin, revision, onRequest}: RegisterProps) {
  const [periods, setPeriods] = useState<AttendancePeriod[]>([]);
  const [periodId, setPeriodId] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api.attendancePeriods(sectionId, day).then(items => { if (active) setPeriods(items); })
      .catch(error => { if (active) setError(errorText(error)); });
    return () => { active = false; };
  }, [api, sectionId, day]);
  const period = periods.find(item => item.id === periodId);

  return <>
    <div className="card"><label>Attendance register<select value={periodId} onChange={event => setPeriodId(event.target.value)}>
      <option value="">Daily attendance</option>
      {periods.map(item => <option key={item.id} value={item.id}>
        {item.subject} · {lessonTime(item.start_minute)}–{lessonTime(item.end_minute)}{item.archived ? " · Archived" : ""}
      </option>)}
    </select></label>{error && <p className="error" role="alert">{error}</p>}</div>
    <Roster key={periodId} api={api} sectionId={sectionId} day={day} period={period}
      admin={admin} revision={revision} onRequest={onRequest}/>
  </>;
}

function Roster({api, sectionId, day, period, admin, revision, onRequest}: RegisterProps & {period?: AttendancePeriod}) {
  const [rows, setRows] = useState<AttendanceRow[]>();
  const [changes, setChanges] = useState<Record<string, AttendanceStatus>>({});
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<{error: boolean; text: string}>();
  const [correcting, setCorrecting] = useState("");

  useEffect(() => {
    let active = true;
    api.attendance(sectionId, day, period?.id).then(items => { if (active) setRows(items); })
      .catch(error => { if (active) setFeedback({error: true, text: errorText(error)}); });
    return () => { active = false; };
  }, [api, sectionId, day, period?.id, revision]);

  async function save(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setFeedback(undefined);
    try {
      await api.markAttendance(sectionId, day, changes, period?.id);
      setRows(items => items?.map(row => ({...row, status: changes[row.id] ?? row.status, approved_leave: !changes[row.id] && row.approved_leave})));
      setChanges({});
      setFeedback({error: false, text: "Attendance saved."});
    } catch (error) {
      setFeedback({error: true, text: errorText(error)});
    } finally { setBusy(false); }
  }

  async function requestCorrection(event: FormEvent<HTMLFormElement>, row: AttendanceRow) {
    event.preventDefault();
    if (!row.status) return;
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setFeedback(undefined);
    try {
      await api.requestAttendanceCorrection({section_id: sectionId, student_id: row.id, day, lesson_id: period?.id,
        expected_status: row.status, proposed_status: String(data.get("proposed")) as AttendanceStatus,
        reason: String(data.get("reason"))});
      setCorrecting("");
      setFeedback({error: false, text: "Correction sent for approval."});
      onRequest();
    } catch (error) { setFeedback({error: true, text: errorText(error)}); }
    finally { setBusy(false); }
  }

  const changedCount = Object.keys(changes).length;
  return <section className="card"><h2>{period ? period.subject + " · Period roster" : "Daily roster"}</h2>
    {period?.archived && <p className="muted">Archived attendance is read-only.</p>}
    {!rows && !feedback && <p role="status">Loading roster…</p>}
    {rows?.length === 0 && <p className="muted">No students are enrolled in this section.</p>}
    {!!rows?.length && <div className="attendance-workspace">
      <p className="muted">{rows.filter(row => row.status !== null).length} of {rows.length} students marked{changedCount > 0 && " · " + changedCount + " unsaved"}</p>
      <div className="directory-table-wrap" role="region" aria-label="Attendance roster" tabIndex={0}>
      <table className="directory-table"><thead><tr><th scope="col">Student</th><th scope="col">Admission no.</th>
        <th scope="col">Status</th>{!admin && !period?.archived && <th scope="col">Action</th>}</tr></thead>
        <tbody>{rows.map(row => <Fragment key={row.id}><tr>
        <th scope="row">{row.name}</th><td>{row.admission_number}</td><td>
        {period?.archived || (!admin && row.status && !row.approved_leave) ? (row.status ? attendanceLabels[row.status] : "Unmarked") :
        <select aria-label={"Attendance for " + row.name} value={changes[row.id] ?? row.status ?? ""} disabled={busy}
          onChange={event => {
            const status = event.target.value as AttendanceStatus;
            setChanges(previous => {
              const next = {...previous};
              if (status === row.status) delete next[row.id];
              else next[row.id] = status;
              return next;
            });
          }}>
          <option value="" disabled>Unmarked</option>
          {Object.entries(attendanceLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>}
        {row.approved_leave && changes[row.id] == null && <div className="muted">Approved leave request</div>}
      </td>{!admin && !period?.archived && <td>{row.status && !row.approved_leave && <button className="secondary" aria-expanded={correcting === row.id}
        onClick={() => setCorrecting(correcting === row.id ? "" : row.id)}>{correcting === row.id ? "Close" : "Correct"}</button>}</td>}</tr>
      {correcting === row.id && row.status && !row.approved_leave && !admin && !period?.archived && <tr><td colSpan={4}>
        <form className="directory-add" onSubmit={event => void requestCorrection(event, row)}>
          <label>Proposed status<select name="proposed" required><option value="">Select a status</option>
            {Object.entries(attendanceLabels).filter(([value]) => value !== row.status)
              .map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select></label>
          <label>Reason<input name="reason" maxLength={1000} required/></label>
          <button className="primary" disabled={busy}>Send for approval</button>
        </form>
      </td></tr>}
      </Fragment>)}</tbody></table></div>
      {!period?.archived && <form onSubmit={save}>
        <button className="primary" disabled={busy || changedCount === 0}>{busy ? "Saving…" : "Save attendance"}</button>
      </form>}
    </div>}
    {feedback && <p role={feedback.error ? "alert" : "status"} className={feedback.error ? "error" : "save-feedback"}>{feedback.text}</p>}
  </section>;
}

export function TeachersPanel({api}: {api: Client}) {
  const [staff, setStaff] = useState<StaffSetup>();
  const [selectedTeacher, setSelectedTeacher] = useState("");
  const [sections, setSections] = useState<AttendanceSection[]>([]);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<{error: boolean; text: string}>();

  useEffect(() => {
    let active = true;
    Promise.all([api.staffSetup(), api.attendanceSections()]).then(([people, classes]) => {
      if (active) { setStaff(people); setSections(classes); }
    }).catch(error => { if (active) setFeedback({error: true, text: errorText(error)}); });
    return () => { active = false; };
  }, [api]);

  async function update(action: () => Promise<unknown>, success: string) {
    setBusy(true);
    setFeedback(undefined);
    try {
      await action();
      setStaff(await api.staffSetup());
      setFeedback({error: false, text: success});
    } catch (error) {
      setFeedback({error: true, text: errorText(error)});
    } finally { setBusy(false); }
  }


  const [showAdd, setShowAdd] = useState(false);
  const [search, setSearch] = useState("");
  const [branch, setBranch] = useState("");
  const [teacherPage, setTeacherPage] = useState(0);
  const pageSize = 10;
  const term = search.trim().toLowerCase();
  const branchNames = [...new Set(sections.map(item => item.branch_name))].sort();
  const availableSections = branch ? sections.filter(item => item.branch_name === branch) : sections;
  const availableIds = new Set(availableSections.map(item => item.id));
  const counts = new Map<string, number>();
  for (const item of staff?.assignments ?? []) {
    if (!branch || availableIds.has(item.section_id)) counts.set(item.account_id, (counts.get(item.account_id) ?? 0) + 1);
  }
  const visible = staff?.teachers.filter(teacher =>
    (!branch || counts.has(teacher.id)) &&
    [teacher.name, teacher.teaching_subject, teacher.email].some(value => value?.toLowerCase().includes(term))) ?? [];
  const currentPage = Math.min(teacherPage, Math.max(0, Math.ceil(visible.length / pageSize) - 1));
  const first = currentPage * pageSize;
  const pageTeachers = visible.slice(first, first + pageSize);
  const changePage = (page: number) => { setTeacherPage(page); setSelectedTeacher(""); };
  const teacher = staff?.teachers.find(item => item.id === selectedTeacher);
  const assignmentIds = new Set(staff?.assignments
    .filter(item => item.account_id === selectedTeacher && availableIds.has(item.section_id)).map(item => item.section_id));

  return <div className="attendance-workspace">
    {feedback && <p role={feedback.error ? "alert" : "status"} className={feedback.error ? "error" : "save-feedback"}>{feedback.text}</p>}
    {!staff && !feedback && <p role="status">Loading teachers…</p>}
    {staff && <section className="card student-directory">
      <header className="directory-toolbar"><h2>Teacher directory</h2><button className="primary" aria-expanded={showAdd}
        onClick={() => setShowAdd(!showAdd)}>{showAdd ? "Close form" : "Add teacher"}</button></header>
      {showAdd && <form className="directory-add" onSubmit={event => {
        event.preventDefault();
        const values = new FormData(event.currentTarget);
        void update(async () => {
          await api.addTeacher({name: String(values.get("name")), email: String(values.get("email")),
            password: String(values.get("password")), teaching_subject: String(values.get("subject")).trim() || undefined});
          setShowAdd(false);
        }, "Teacher account created.");
      }}>
        <label>Full name<input name="name" maxLength={160} required/></label>
        <label>Email address<input type="email" name="email" maxLength={254} required/></label>
        <label>Teaching subject<input name="subject" maxLength={160}/></label>
        <label>Initial password<input type="password" name="password" minLength={12} maxLength={256} autoComplete="new-password" required/></label>
        <button className="primary" disabled={busy}>Save teacher</button>
      </form>}
      {!!staff.teachers.length && <div className="attendance-filters">
        <label>Search teachers<input type="search" value={search} onChange={event => { setSearch(event.target.value); changePage(0); }}
          placeholder="Name, subject, or email"/></label>
        <label>Branch<select value={branch} onChange={event => { setBranch(event.target.value); changePage(0); }}>
          <option value="">All branches</option>{branchNames.map(name => <option key={name}>{name}</option>)}
        </select></label>
      </div>}
      {visible.length ? <div className="directory-table-wrap" role="region" aria-label="Teacher directory table" tabIndex={0}>
        <table className="directory-table"><thead><tr>
          <th scope="col">Teacher</th><th scope="col">Subject</th><th scope="col">Email</th><th scope="col">Sections</th>
        </tr></thead><tbody>{pageTeachers.map(item => <tr key={item.id}>
          <th scope="row">{item.name}</th><td>{item.teaching_subject ?? "—"}</td><td>{item.email}</td>
          <td><button className="secondary" aria-expanded={selectedTeacher === item.id}
            aria-label={"Manage sections for " + item.name} onClick={() => setSelectedTeacher(selectedTeacher === item.id ? "" : item.id)}>
            {counts.get(item.id) ?? 0} · {selectedTeacher === item.id ? "Close" : "Manage"}
          </button></td>
        </tr>)}</tbody></table>
      </div> : <p className="muted">{staff.teachers.length ? "No teachers match these filters." : "No teachers yet."}</p>}
      {!!visible.length && <footer className="directory-toolbar">
        <p>Showing {first + 1}–{first + pageTeachers.length} of {visible.length}</p>
        <div className="pagination">
          <button disabled={currentPage === 0 || busy} onClick={() => changePage(currentPage - 1)}>Previous</button>
          <button disabled={first + pageSize >= visible.length || busy} onClick={() => changePage(currentPage + 1)}>Next</button>
        </div>
      </footer>}
    </section>}
    {teacher && <section className="card student-directory">
      <header className="directory-toolbar"><h2>{teacher.name} · Sections</h2><button className="secondary"
        onClick={() => setSelectedTeacher("")}>Close</button></header>
      {availableSections.some(item => !assignmentIds.has(item.id)) && <form key={teacher.id} className="placement" onSubmit={event => {
        event.preventDefault();
        const data = new FormData(event.currentTarget);
        void update(() => api.assignTeacher({account_id: teacher.id, section_id: String(data.get("section")), assigned: true}), "Teacher assigned.");
      }}>
        <label>Section<select name="section" required><option value="">Select a section</option>
          {availableSections.filter(item => !assignmentIds.has(item.id)).map(item => <option key={item.id} value={item.id}>{sectionLabel(item)}</option>)}
        </select></label>
        <button className="primary" disabled={busy}>Assign</button>
      </form>}
      {assignmentIds.size ? <div className="directory-table-wrap" role="region" aria-label="Teacher section assignments" tabIndex={0}>
        <table className="directory-table"><thead><tr><th scope="col">Grade</th><th scope="col">Section</th>
          <th scope="col">Branch</th><th scope="col">Academic year</th><th scope="col">Action</th></tr></thead>
          <tbody>{availableSections.filter(item => assignmentIds.has(item.id)).map(item => <tr key={item.id}>
            <th scope="row">{item.class_name}</th><td>{item.name}</td><td>{item.branch_name}</td><td>{item.year_name}</td>
            <td><button className="secondary" disabled={busy} onClick={() => void update(() =>
              api.assignTeacher({account_id: teacher.id, section_id: item.id, assigned: false}), "Assignment removed.")}>Remove</button></td>
          </tr>)}</tbody></table>
      </div> : <p className="muted">No sections assigned.</p>}
    </section>}
  </div>;
}
