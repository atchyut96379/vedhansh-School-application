"use client";

import {Fragment, type FormEvent, useEffect, useState} from "react";
import {
  type AcademicSetup, type Context, type DirectoryStudent, type StudentDirectory, type createClient,
} from "@vedhansh/api-client";
import {encodeAttachment} from "./encode-attachment";

type Client = ReturnType<typeof createClient>;
const pageSize = 10;
const emptyFilters = {search: "", grade: "", branch_id: "", year_id: "", section_id: "", offset: "0"};
const errorText = (error: unknown) => error instanceof Error ? error.message : "Please try again.";
const earlyGrades = ["Nursery", "LKG", "UKG"];
const collator = new Intl.Collator(undefined, {numeric: true, sensitivity: "base"});
const gradeRank = (name: string) => {
  const index = earlyGrades.findIndex(grade => grade.toLowerCase() === name.toLowerCase());
  return index < 0 ? earlyGrades.length : index;
};

export function StudentsDirectory({api, context, academic, refresh, openSetup}: {
  api: Client; context: Context; academic?: AcademicSetup; refresh: () => Promise<void>; openSetup: () => void;
}) {
  const [filters, setFilters] = useState(emptyFilters);
  const [page, setPage] = useState<StudentDirectory>();
  const [offset, setOffset] = useState(0);
  const [reload, setReload] = useState(0);
  const [showAdd, setShowAdd] = useState(false);
  const [editing, setEditing] = useState<DirectoryStudent>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const classes = academic?.classes ?? [];
  const sections = academic?.sections ?? [];
  const branches = new Map(context.branches.map(item => [item.id, item.name]));
  const years = new Map(context.years.map(item => [item.id, item.name]));
  const byClass = new Map(classes.map(item => [item.id, item]));
  const matchingClasses = classes.filter(item =>
    (!filters.branch_id || item.branch_id === filters.branch_id) && (!filters.year_id || item.year_id === filters.year_id));
  const grades = [...new Set(matchingClasses.map(item => item.name))].sort((a, b) =>
    gradeRank(a) - gradeRank(b) || collator.compare(a, b));
  const matchingSections = sections.filter(item =>
    matchingClasses.some(record => record.id === item.class_id && (!filters.grade || record.name === filters.grade)));
  const placementOptions = editing ? sections.filter(item => {
    const classroom = byClass.get(item.class_id);
    return classroom?.branch_id === editing.branch_id && classroom.year_id === editing.year_id;
  }) : [];

  useEffect(() => {
    let active = true;
    api.studentDirectory({...filters, limit: String(pageSize)}).then(result => { if (active) setPage(result); })
      .catch(error => { if (active) setError(errorText(error)); });
    return () => { active = false; };
  }, [api, filters, reload]);

  function change(values: Partial<typeof emptyFilters>, nextOffset = 0) {
    setPage(undefined);
    setEditing(undefined);
    setError("");
    setStatus("");
    setOffset(nextOffset);
    setFilters(previous => ({...previous, ...values, offset: String(nextOffset)}));
  }

  function filterScope(values: Partial<typeof emptyFilters>) {
    change({grade: "", section_id: "", ...values});
  }

  async function mutate(event: FormEvent<HTMLFormElement>, action: (data: FormData) => Promise<void>, notice: string) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setStatus("");
    try {
      await action(new FormData(event.currentTarget));
      setReload(value => value + 1);
      setStatus(notice);
    } catch (error) { setError(errorText(error)); }
    finally { setBusy(false); }
  }

  const groups = new Map<string, DirectoryStudent[]>();
  for (const student of page?.items ?? []) {
    const group = student.grade ?? "Unassigned";
    const rows = groups.get(group) ?? [];
    rows.push(student);
    groups.set(group, rows);
  }

  return <section className="card student-directory">
    <header className="directory-toolbar"><div><h2>Student directory</h2>
      {page && <p className="muted" role="status">{page.total} {page.total === 1 ? "student" : "students"}</p>}
    </div><button className="primary" aria-expanded={showAdd} onClick={() => setShowAdd(!showAdd)}>{showAdd ? "Close form" : "Add student"}</button></header>
    {error && <p role="alert" className="error">{error}</p>}
    {status && <p role="status" className="save-feedback">{status}</p>}
    {showAdd && (context.branches.length && context.years.length ? <form className="directory-add" onSubmit={event => void mutate(event, async data => {
      const photo = data.get("photo");
      if (!(photo instanceof File) || !photo.size) throw new Error("Choose a student photograph.");
      await api.addStudent({name: String(data.get("name")), mobile: String(data.get("mobile")),
        branch_id: String(data.get("branch")), year_id: String(data.get("year")),
        photo_data: await encodeAttachment(photo)});
      setShowAdd(false);
      await refresh();
    }, "Student added.")}>
      <label>Full name<input name="name" maxLength={160} required/></label>
      <label>Parent mobile<input name="mobile" inputMode="numeric" minLength={10} maxLength={16} required/></label>
      <p className="muted">Siblings registered with this same mobile number appear together when either admission number is used to sign in.</p>
      <label>Photograph<input name="photo" type="file" accept="image/png,image/jpeg" required/></label>
      <p className="muted">Use a PNG or JPEG up to 2 MB. The admission number is assigned when you save.</p>
      <label>Branch<select name="branch" defaultValue={filters.branch_id || undefined}>
        {context.branches.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select></label>
      <label>Academic year<select name="year" defaultValue={filters.year_id || undefined}>
        {context.years.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select></label>
      <button className="primary" disabled={busy}>Save student</button>
    </form> : <div><p className="muted">Add a branch and an academic year before registering students.</p><button className="secondary" onClick={openSetup}>Open school setup</button></div>)}

    <div className="directory-filters">
      <form className="directory-search" onSubmit={event => {
        event.preventDefault();
        change({search: String(new FormData(event.currentTarget).get("search")).trim()});
      }}>
        <label>Search students<input type="search" name="search" maxLength={160} placeholder="Name or admission number"/></label>
        <button className="secondary" disabled={busy}>Search</button>
      </form>
      <label>Grade<select value={filters.grade} onChange={event => change({grade: event.target.value, section_id: ""})}>
        <option value="">All grades</option>{grades.map(grade => <option key={grade}>{grade}</option>)}
      </select></label>
      <label>Section<select value={filters.section_id} onChange={event => change({section_id: event.target.value})}>
        <option value="">All sections</option>{matchingSections.map(item => {
          const classroom = byClass.get(item.class_id);
          return <option key={item.id} value={item.id}>{[classroom?.name, item.name,
            classroom && branches.get(classroom.branch_id), classroom && years.get(classroom.year_id)].filter(Boolean).join(" · ")}</option>;
        })}
      </select></label>
      <label>Branch<select value={filters.branch_id} onChange={event => filterScope({branch_id: event.target.value})}>
        <option value="">All branches</option>{context.branches.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select></label>
      <label>Academic year<select value={filters.year_id} onChange={event => filterScope({year_id: event.target.value})}>
        <option value="">All academic years</option>{context.years.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select></label>
    </div>

    {!page && !error && <p role="status">Loading students…</p>}
    {page?.total === 0 && <p className="muted">No students match these filters.</p>}
    {!!page?.items.length && <div className="directory-table-wrap" role="region" aria-label="Student directory table" tabIndex={0}>
      <table className="directory-table">
        <thead><tr><th scope="col">Student</th><th scope="col">Admission no.</th><th scope="col">Parent mobile</th><th scope="col">Section</th><th scope="col">Branch</th><th scope="col">Academic year</th><th scope="col">Placement</th></tr></thead>
        {[...groups].map(([grade, rows]) => <tbody key={grade}>
          <tr className="directory-grade"><th scope="rowgroup" colSpan={7}>{grade}</th></tr>
          {rows.map(student => <Fragment key={student.id}><tr>
            <th scope="row"><span className="student-line">{student.has_photo
              ? <img className="student-face" alt="" src={"/api/school/student-photo?" + new URLSearchParams({student_id: student.id})}/>
              : <span className="student-face" aria-hidden="true">{student.name.slice(0, 1)}</span>}{student.name}</span></th><td>{student.admission_number}</td><td>{student.mobile ?? "—"}</td><td>{student.section_name ?? "—"}</td>
            <td>{branches.get(student.branch_id) ?? "—"}</td><td>{years.get(student.year_id) ?? "—"}</td>
            <td><button className="secondary" disabled={busy} aria-expanded={editing?.id === student.id} aria-label={"Edit placement for " + student.name}
              onClick={() => setEditing(editing?.id === student.id ? undefined : student)}>Edit</button></td>
          </tr>
          {editing?.id === student.id && <tr><td colSpan={7}>
            {placementOptions.length ? <form className="placement" onSubmit={event => void mutate(event, async data => {
              await api.placeStudent(student.id, String(data.get("placement")));
              const photo = data.get("photo");
              if (photo instanceof File && photo.size) await api.saveStudentPhoto(student.id, await encodeAttachment(photo));
              await api.saveStudentMobile(student.id, String(data.get("mobile")));
              setEditing(undefined);
            }, "Placement saved.")}>
              <label>Grade and section<select name="placement" defaultValue={student.section_id ?? ""} required>
                <option value="" disabled>Select a section</option>
                {placementOptions.map(item => <option key={item.id} value={item.id}>{byClass.get(item.class_id)?.name} · {item.name}</option>)}
              </select></label>
              <label>Parent mobile<input name="mobile" inputMode="numeric" minLength={10} maxLength={16} defaultValue={student.mobile ?? ""} required/></label>
              <label>{student.has_photo ? "Replace photograph" : "Photograph"}<input name="photo" type="file" accept="image/png,image/jpeg"/></label>
              <button className="primary" disabled={busy}>Save placement</button>
            </form> : <form className="placement" onSubmit={event => void mutate(event, async data => {
              const photo = data.get("photo");
              if (!(photo instanceof File) || !photo.size) throw new Error("Choose a student photograph.");
              await api.saveStudentPhoto(student.id, await encodeAttachment(photo));
              await api.saveStudentMobile(student.id, String(data.get("mobile")));
              setEditing(undefined);
            }, "Photograph saved.")}>
              <p className="muted">Set up a class and section for this student’s branch and academic year first.</p>
              <label>Parent mobile<input name="mobile" inputMode="numeric" minLength={10} maxLength={16} defaultValue={student.mobile ?? ""} required/></label>
              <label>{student.has_photo ? "Replace photograph" : "Photograph"}<input name="photo" type="file" accept="image/png,image/jpeg" required/></label>
              <button className="primary" disabled={busy}>Save photograph</button>
            </form>}
          </td></tr>}
          </Fragment>)}
        </tbody>)}
      </table>
    </div>}
    {!!page?.total && <footer className="directory-toolbar">
      <p>Showing {page.items.length ? offset + 1 : 0}–{offset + page.items.length} of {page.total}</p>
      <div className="pagination">
        <button disabled={offset === 0 || busy} onClick={() => change({}, Math.max(0, offset - pageSize))}>Previous</button>
        <button disabled={offset + pageSize >= page.total || busy} onClick={() => change({}, offset + pageSize)}>Next</button>
      </div>
    </footer>}
  </section>;
}
