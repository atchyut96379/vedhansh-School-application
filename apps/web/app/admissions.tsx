"use client";

import {type FormEvent, useEffect, useState} from "react";
import {
  type AcademicSetup, type AdmissionDocument, type AdmissionStatus, type ApplicationRecord, type ApplicationReview, type ApplicationTracking,
  type Context, type Intake, createClient, localDate,
} from "@vedhansh/api-client";

type Client = ReturnType<typeof createClient>;
const errorMessage = (error: unknown) => error instanceof Error ? error.message : "Please try again.";
const states: Record<AdmissionStatus, string> = {
  enquiry: "Enquiry", submitted: "Submitted", waitlisted: "Waitlisted", approved: "Approved",
  rejected: "Rejected", enrolled: "Enrolled",
};
const appointments = {interview: "Interview", entrance_test: "Entrance test"};
const dateTime = (value: string) => value.replace("T", " ").slice(0, 16);

export function AdmissionsPanel({api, context, academic, refresh}: {
  api: Client; context: Context; academic?: AcademicSetup; refresh: () => Promise<void>;
}) {
  const [result, setResult] = useState<{items: ApplicationRecord[]; total: number}>();
  const [status, setStatus] = useState<AdmissionStatus | "">("");
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const [reload, setReload] = useState(0);
  const [selected, setSelected] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [reportOpen, setReportOpen] = useState(false);
  const selectedApplication = result?.items.find(item => item.id === selected);
  useEffect(() => {
    let active = true;
    api.admissions(offset, status, search).then(data => {
      if (!active) return;
      if (offset > 0 && offset >= data.total) setOffset(Math.max(0, Math.floor((data.total - 1) / 10) * 10));
      else setResult(data);
    })
      .catch(error => { if (active) setError(errorMessage(error)); });
    return () => { active = false; };
  }, [api, offset, status, search, reload]);

  async function update(action: () => Promise<unknown>, success: string) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
      setReload(value => value + 1);
      setNotice(success);
    } catch (error) { setError(errorMessage(error)); }
    finally { setBusy(false); }
  }

  function resetPage() {
    setResult(undefined);
    setError("");
    setSelected("");
    setOffset(0);
    setReload(value => value + 1);
  }

  return <div className="attendance-workspace">
    <section className="card student-directory">
      <header className="directory-toolbar"><h2>Admission applications</h2>
        <div className="announcement-actions">
          <button className="secondary" aria-expanded={reportOpen} onClick={() => setReportOpen(!reportOpen)}>
            {reportOpen ? "Close report" : "Status report"}
          </button>
          <a className="secondary" href={"/apply/" + context.institution.id} target="_blank" rel="noreferrer">Open application form</a>
        </div>
      </header>
      {reportOpen && <AdmissionsSummary api={api} context={context} refreshKey={reload}/>}
      {error && <p className="error" role="alert">{error}</p>}
      {notice && <p className="save-feedback" role="status">{notice}</p>}
      <div className="attendance-filters">
        <form className="placement" onSubmit={event => {
          event.preventDefault();
          setSearch(String(new FormData(event.currentTarget).get("search")).trim());
          resetPage();
        }}><label>Search<input type="search" name="search" maxLength={160} placeholder="Applicant, guardian or reference"/></label>
          <button className="secondary" disabled={busy}>Search</button>
        </form>
        <label>Status<select value={status} disabled={busy} onChange={event => { setStatus(event.target.value as AdmissionStatus | ""); resetPage(); }}>
          <option value="">All statuses</option>
          {Object.entries(states).map(([key, label]) => <option value={key} key={key}>{label}</option>)}
        </select></label>
      </div>
      {!result && !error && <p role="status">Loading applications…</p>}
      {result?.total === 0 && <p className="muted">No applications match these filters.</p>}
      {!!result?.items.length && <div className="directory-table-wrap" role="region" aria-label="Admission applications" tabIndex={0}>
        <table className="directory-table"><thead><tr><th scope="col">Applicant</th><th scope="col">Requested grade</th>
          <th scope="col">Branch</th><th scope="col">Status</th><th scope="col">Action</th></tr></thead>
          <tbody>{result.items.map(item => <tr key={item.id}>
            <th scope="row">{item.name}</th><td>{item.requested_grade}</td>
            <td>{context.branches.find(branch => branch.id === item.branch_id)?.name}</td><td>{states[item.status]}</td>
            <td><button className="secondary" aria-expanded={selected === item.id} disabled={busy}
              onClick={() => setSelected(selected === item.id ? "" : item.id)}>{selected === item.id ? "Close" : "Open"}</button></td>
          </tr>)}</tbody>
        </table>
      </div>}
      {!!result?.total && <footer className="directory-toolbar">
        <p>Showing {offset + 1}–{offset + result.items.length} of {result.total}</p>
        <div className="pagination"><button disabled={offset === 0 || busy} onClick={() => { setOffset(offset - 10); setSelected(""); }}>Previous</button>
          <button disabled={offset + 10 >= result.total || busy} onClick={() => { setOffset(offset + 10); setSelected(""); }}>Next</button></div>
      </footer>}
    </section>
    {selectedApplication && <ApplicationDetails key={selectedApplication.id + selectedApplication.status} item={selectedApplication}
      api={api} context={context} academic={academic} busy={busy}
      review={(change, success) => update(() => api.reviewApplication({id: selectedApplication.id, expected_status: selectedApplication.status, ...change}), success)}
      enroll={section => update(async () => { await api.enrollApplication(selectedApplication.id, section); await refresh(); }, "Student enrolled.")}/>}
  </div>;
}

function AdmissionsSummary({api, context, refreshKey}: {api: Client; context: Context; refreshKey: number}) {
  const [branch, setBranch] = useState("");
  const [year, setYear] = useState("");
  const [counts, setCounts] = useState<{status: AdmissionStatus; count: number}[]>();
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    const filters: Record<string, string> = {};
    if (branch) filters.branch_id = branch;
    if (year) filters.year_id = year;
    api.admissionSummary(filters).then(rows => { if (active) { setCounts(rows); setError(""); } })
      .catch(error => { if (active) setError(errorMessage(error)); });
    return () => { active = false; };
  }, [api, branch, year, refreshKey]);

  return <section className="attendance-workspace">
    <div className="attendance-filters">
      <label>Report branch<select value={branch} onChange={event => { setCounts(undefined); setBranch(event.target.value); }}>
        <option value="">All branches</option>{context.branches.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select></label>
      <label>Report academic year<select value={year} onChange={event => { setCounts(undefined); setYear(event.target.value); }}>
        <option value="">All academic years</option>{context.years.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select></label>
    </div>
    {error && <p className="error" role="alert">{error}</p>}
    {counts && <div className="directory-table-wrap">
      <table className="directory-table"><thead><tr><th scope="col">Status</th><th scope="col">Applications</th></tr></thead>
        <tbody>{Object.entries(states).map(([status, label]) => <tr key={status}>
          <th scope="row">{label}</th><td>{counts.find(item => item.status === status)?.count ?? 0}</td>
        </tr>)}</tbody></table>
    </div>}
  </section>;
}

function ApplicationDetails({item, api, context, academic, busy, review, enroll}: {
  item: ApplicationRecord; api: Client; context: Context; academic?: AcademicSetup; busy: boolean;
  review: (change: Omit<ApplicationReview, "id" | "expected_status">, success: string) => Promise<void>;
  enroll: (section: string) => Promise<void>;
}) {
  const [expanded, setExpanded] = useState<"schedule" | "fee" | "enroll" | "">("");
  const reviewable = item.status === "submitted" || item.status === "waitlisted";
  const sectionOptions = academic?.sections.flatMap(section => {
    const classroom = academic.classes.find(candidate => candidate.id === section.class_id);
    return classroom?.branch_id === item.branch_id && classroom.year_id === item.year_id
      ? [{id: section.id, label: classroom.name + " · " + section.name}] : [];
  }) ?? [];
  const placement = sectionOptions.find(section => section.id === item.section_id);
  const submit = (event: FormEvent<HTMLFormElement>, action: (values: FormData) => Promise<void>) => {
    event.preventDefault();
    void action(new FormData(event.currentTarget));
  };

  return <section className="card student-directory">
    <div className="application-print">
      <header className="directory-toolbar"><div>
        <p className="eyebrow print-admission-school">{context.institution.name}</p>
        <h2>{item.status === "enrolled" ? "Admission confirmation" : "Admission application"}</h2>
      </div><button className="secondary no-print" onClick={() => window.print()}>Print</button></header>
      <dl className="admission-details">
        <div><dt>Applicant</dt><dd>{item.name}</dd></div><div><dt>Status</dt><dd>{states[item.status]}</dd></div>
        <div><dt>Requested grade</dt><dd>{item.requested_grade}</dd></div>
        <div><dt>Branch</dt><dd>{context.branches.find(branch => branch.id === item.branch_id)?.name}</dd></div>
        <div><dt>Academic year</dt><dd>{context.years.find(year => year.id === item.year_id)?.name}</dd></div>
        <div><dt>Date of birth</dt><dd>{item.birth_date ?? "—"}</dd></div>
        <div><dt>Guardian</dt><dd>{item.guardian_name}</dd></div>
        <div><dt>Contact</dt><dd>{item.email} · {item.phone}</dd></div>
        <div><dt>Previous school</dt><dd>{item.previous_school || "—"}</dd></div>
        {item.admission_number && <div><dt>Admission number</dt><dd>{item.admission_number}</dd></div>}
        {placement && <div><dt>Class and section</dt><dd>{placement.label}</dd></div>}
        {item.appointment_kind && item.appointment_on && <div><dt>{appointments[item.appointment_kind]}</dt>
          <dd>{dateTime(item.appointment_on)} · {item.appointment_location}</dd></div>}
        {item.fee_amount !== null && <div><dt>Offline admission fee</dt><dd>{item.fee_amount} · {item.fee_reference}</dd></div>}
      </dl>
    </div>
    <p className="muted">Tracking reference · <code>{item.reference}</code></p>
    <ApplicationDocuments application={item.id} api={api}/>
    {item.review_notes && <p className="class-post-details">{item.review_notes}</p>}
    {item.status === "enquiry" && <form className="directory-add" onSubmit={event => submit(event, async data =>
      review({action: "submit", birth_date: String(data.get("birth"))}, "Enquiry converted to an application."))}>
      <label>Date of birth<input type="date" name="birth" max={localDate()} required defaultValue={item.birth_date ?? ""}/></label>
      <button className="primary" disabled={busy}>Convert to application</button>
    </form>}
    {reviewable && <>
      <form className="directory-add" onSubmit={event => {
        const button = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
        const action = button?.value;
        if (action === "approve" || action === "waitlist" || action === "reject") {
          submit(event, async data => review({action, notes: String(data.get("notes"))}, "Application status updated."));
        } else event.preventDefault();
      }}>
        <label className="announcement-details">Review notes<textarea name="notes" rows={2} maxLength={2000} defaultValue={item.review_notes}/></label>
        <button className="primary" value="approve" disabled={busy}>Approve</button>
        {item.status !== "waitlisted" && <button className="secondary" value="waitlist" disabled={busy}>Waitlist</button>}
        <button className="secondary" value="reject" disabled={busy}>Reject</button>
      </form>
      <button className="secondary" aria-expanded={expanded === "schedule"} onClick={() => setExpanded(expanded === "schedule" ? "" : "schedule")}>
        {item.appointment_kind ? "Change appointment" : "Schedule appointment"}</button>
      {expanded === "schedule" && <form className="directory-add" onSubmit={event => submit(event, async data =>
        review({action: "schedule", appointment_kind: data.get("kind") === "entrance_test" ? "entrance_test" : "interview",
          appointment_on: String(data.get("time")), appointment_location: String(data.get("location"))}, "Appointment scheduled."))}>
        <label>Type<select name="kind" defaultValue={item.appointment_kind ?? "interview"}>
          <option value="interview">Interview</option><option value="entrance_test">Entrance test</option>
        </select></label>
        <label>School local date and time<input name="time" type="datetime-local" defaultValue={item.appointment_on?.slice(0, 16)} required/></label>
        <label>Location<input name="location" maxLength={160} defaultValue={item.appointment_location} required/></label>
        <button className="primary" disabled={busy}>Save appointment</button>
      </form>}
    </>}
    {item.status === "approved" && <>
      <div className="announcement-actions">
        <button className="secondary" aria-expanded={expanded === "fee"} onClick={() => setExpanded(expanded === "fee" ? "" : "fee")}>Record offline fee</button>
        <button className="primary" aria-expanded={expanded === "enroll"} onClick={() => setExpanded(expanded === "enroll" ? "" : "enroll")}>Enroll student</button>
      </div>
      {expanded === "fee" && <form className="directory-add" onSubmit={event => submit(event, async data =>
        review({action: "record_fee", fee_amount: Number(data.get("amount")), fee_reference: String(data.get("receipt"))}, "Offline fee recorded."))}>
        <label>Amount received<input name="amount" type="number" min="0.01" max="99999999.99" step="0.01" defaultValue={item.fee_amount ?? undefined} required/></label>
        <label>Receipt reference<input name="receipt" defaultValue={item.fee_reference} maxLength={160} required/></label>
        <button className="primary" disabled={busy}>Save fee record</button>
      </form>}
      {expanded === "enroll" && (sectionOptions.length ? <form className="placement" onSubmit={event => submit(event, async data => enroll(String(data.get("section"))))}>
        <label>Class and section<select name="section" required><option value="">Select a section</option>
          {sectionOptions.map(section => <option key={section.id} value={section.id}>{section.label}</option>)}
        </select></label><button className="primary" disabled={busy}>Confirm enrollment</button>
      </form> : <p className="muted">Set up a section in this branch and academic year first.</p>)}
    </>}
  </section>;
}

function ApplicationDocuments({application, api}: {application: string; api: Client}) {
  const [docs, setDocs] = useState<AdmissionDocument[]>();
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api.admissionDocuments(application).then(data => { if (active) setDocs(data); })
      .catch(error => { if (active) setError(errorMessage(error)); });
    return () => { active = false; };
  }, [api, application]);

  return <div><h3>Application documents</h3>
    {error && <p className="error" role="alert">{error}</p>}
    {docs?.length === 0 && <p className="muted">No documents uploaded.</p>}
    {!!docs?.length && <ul className="student-list">{docs.map(item => <li key={item.id}>
      <a href={"/api/school/admission-document?" + new URLSearchParams({document_id: item.id})}>{item.filename}</a>
      <span>{Math.ceil(item.size / 1024)} KB</span>
    </li>)}</ul>}
  </div>;
}

const publicApi = createClient("/api/school");

function DocumentUpload({school, reference}: {school: string; reference: string}) {
  const [feedback, setFeedback] = useState<{error: boolean; message: string}>();
  const [busy, setBusy] = useState(false);
  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const file = new FormData(form).get("document");
    if (!(file instanceof File) || !file.size) return;
    setBusy(true);
    setFeedback(undefined);
    try {
      if (file.size > 2 * 1024 * 1024) throw new Error("Choose a file under 2 MB.");
      const encoded = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result).split(",")[1]);
        reader.onerror = () => reject(new Error("Could not read the selected file."));
        reader.readAsDataURL(file);
      });
      await publicApi.uploadAdmissionDocument(school, reference, file.name, encoded);
      form.reset();
      setFeedback({error: false, message: "Document uploaded."});
    } catch (error) {
      setFeedback({error: true, message: errorMessage(error)});
    } finally { setBusy(false); }
  }
  return <form className="directory-add" onSubmit={event => void upload(event)}>
    {feedback && <p className={feedback.error ? "error" : "save-feedback"} role={feedback.error ? "alert" : "status"}>{feedback.message}</p>}
    <label>Supporting document<input name="document" type="file" accept="application/pdf,image/png,image/jpeg" required/></label>
    <p className="muted">PDF, JPEG or PNG. Up to 3 documents, 2 MB each.</p>
    <button className="primary" disabled={busy}>{busy ? "Uploading…" : "Upload document"}</button>
  </form>;
}

export function PublicAdmissions({school}: {school: string}) {
  const [intake, setIntake] = useState<Intake>();
  const [kind, setKind] = useState<"application" | "enquiry">("application");
  const [mode, setMode] = useState<"apply" | "track">("apply");
  const [result, setResult] = useState<ApplicationTracking>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    publicApi.intake(school).then(data => { if (active) setIntake(data); })
      .catch(error => { if (active) setError(errorMessage(error)); });
    return () => { active = false; };
  }, [school]);

  async function run(event: FormEvent<HTMLFormElement>, action: (data: FormData) => Promise<ApplicationTracking>) {
    event.preventDefault();
    setError("");
    setBusy(true);
    setResult(undefined);
    try { setResult(await action(new FormData(event.currentTarget))); }
    catch (error) { setError(errorMessage(error)); }
    finally { setBusy(false); }
  }

  return <div className="shell"><main className="workspace public-admissions">
    <header className="top"><div><p className="eyebrow">{intake?.school.name ?? "Vedhansh Schools"}</p><h1>Admissions</h1></div></header>
    {error && <p className="error" role="alert">{error}</p>}
    {!intake && !error && <p role="status">Loading admissions…</p>}
    {intake && <section className="card student-directory">
      <div className="announcement-actions">
        <button className={mode === "apply" ? "primary" : "secondary"} disabled={busy} onClick={() => { setMode("apply"); setResult(undefined); setError(""); }}>Apply or enquire</button>
        <button className={mode === "track" ? "primary" : "secondary"} disabled={busy} onClick={() => { setMode("track"); setResult(undefined); setError(""); }}>Track application</button>
      </div>
      {result && <div className="save-feedback" role="status">
        <strong>{states[result.status]}</strong>
        <p>Save this reference to check your status later.</p><code>{result.reference}</code>
        {result.appointment_kind && result.appointment_on && ["submitted", "waitlisted"].includes(result.status) &&
          <p>{appointments[result.appointment_kind]} · {dateTime(result.appointment_on)} · {result.appointment_location} (school local time)</p>}
      </div>}
      {result && !["enrolled", "rejected"].includes(result.status) &&
        <DocumentUpload key={result.reference} school={school} reference={result.reference}/>}
      {mode === "track" ? <form className="placement" onSubmit={event => void run(event, data =>
        publicApi.trackApplication(school, String(data.get("reference")).trim()))}>
        <label>Tracking reference<input name="reference" minLength={32} maxLength={32} required/></label>
        <button className="primary" disabled={busy}>Check status</button>
      </form> : !result && (intake.branches.length && intake.years.length ? <form className="directory-add" onSubmit={event => void run(event, data =>
        publicApi.submitApplication({institution_id: school, kind, name: String(data.get("name")), guardian_name: String(data.get("guardian")),
          email: String(data.get("email")), phone: String(data.get("phone")), requested_grade: String(data.get("grade")),
          branch_id: String(data.get("branch")), year_id: String(data.get("year")),
          birth_date: String(data.get("birth") ?? "") || null, previous_school: String(data.get("previous"))}))}>
        <label>Request type<select value={kind} onChange={event => setKind(event.target.value === "enquiry" ? "enquiry" : "application")}>
          <option value="application">Admission application</option><option value="enquiry">Enquiry</option>
        </select></label>
        <label>Student full name<input name="name" maxLength={160} required/></label>
        {kind === "application" && <label>Date of birth<input type="date" name="birth" max={localDate()} required/></label>}
        <label>Guardian full name<input name="guardian" maxLength={160} required/></label>
        <label>Guardian email<input type="email" name="email" maxLength={254} required/></label>
        <label>Guardian phone<input type="tel" name="phone" minLength={5} maxLength={32} required/></label>
        <label>Requested grade<input name="grade" maxLength={160} required/></label>
        <label>Previous school<input name="previous" maxLength={160}/></label>
        <label>Branch<select name="branch" required>{intake.branches.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
        <label>Academic year<select name="year" required>{intake.years.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
        <button className="primary" disabled={busy}>{busy ? "Submitting…" : "Submit"}</button>
      </form> : <p className="muted">Admissions are not configured for this school yet.</p>)}
    </section>}
  </main></div>;
}
