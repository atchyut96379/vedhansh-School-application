"use client";

import { Award, Bell, BookOpen, Building2, Bus, CalendarDays, CalendarRange, ClipboardCheck, DoorOpen, FileCheck, GraduationCap, HeartPulse, Images, LayoutDashboard, Library, Lock, LogOut, Mail, Megaphone, MessageCircleWarning, Moon, NotebookPen, Receipt, Settings2, Sun, ThumbsUp, UsersRound, Wallet } from "lucide-react";
import { type FormEvent, useEffect, useState } from "react";
import { ApiError, type AcademicSetup, type Context, createClient } from "@vedhansh/api-client";
import { AttendancePanel, TeachersPanel } from "./attendance";
import { TimetablePanel } from "./timetable";
import { FamilyPanel, GuardiansPanel } from "./family";
import { StudentsDirectory } from "./students-directory";
import { ClassworkPanel } from "./classwork";
import {EmployeeAttendance} from "./employee-attendance";
import {LeavePanel} from "./student-leave";
import {FeedbackPanel} from "./school-feedback";
import {ConcernsPanel} from "./concerns";
import {SchoolCalendar} from "./school-calendar";
import {StudyMaterialsPanel} from "./study-materials";
import { AnnouncementsPanel } from "./announcements";
import { ExamsPanel } from "./exams";
import { ReportCardsPanel } from "./report-cards";
import { AdmissionsPanel } from "./admissions";
import { GatePassPanel } from "./gate-pass";
import { FeesPanel } from "./fees";
import { CertificatesPanel, EmployeesPanel, GalleryPanel, HealthPanel, LibraryPanel, NotificationsPanel, OfficePanel, OtherPaymentsPanel, PlatformPanel, ReportsPanel, TransportPanel, VisitorsPanel } from "./school-modules";

const api = createClient("/api/school");
const sections = [
  {label: "Overview", icon: LayoutDashboard, color: "#294fa3", wash: "#e7eefc"},
  {label: "Students", icon: UsersRound, color: "#1d6b8a", wash: "#d9f3fb"},
  {label: "Admissions", icon: GraduationCap, color: "#7a4e12", wash: "#fff1d6"},
  {label: "Attendance", icon: ClipboardCheck, color: "#1f7a4d", wash: "#def8ea"},
  {label: "Timetable", icon: CalendarDays, color: "#2451a6", wash: "#e4ecff"},
  {label: "Classwork", icon: NotebookPen, color: "#6b3fa0", wash: "#f3e8ff"},
  {label: "Announcements", icon: Bell, color: "#b45309", wash: "#ffedd5"},
  {label: "Study materials", icon: BookOpen, color: "#1d4e89", wash: "#dbeafe"},
  {label: "Feedback", icon: ThumbsUp, color: "#0f766e", wash: "#ccfbf1"},
  {label: "Leave", icon: CalendarRange, color: "#9a3412", wash: "#ffedd5"},
  {label: "Concerns", icon: MessageCircleWarning, color: "#9f1239", wash: "#ffe4e6"},
  {label: "Gate passes", icon: DoorOpen, color: "#155e75", wash: "#cffafe"},
  {label: "Fees", icon: Receipt, color: "#166534", wash: "#dcfce7"},
  {label: "Transport", icon: Bus, color: "#1e40af", wash: "#dbeafe"},
  {label: "Library", icon: Library, color: "#6d28d9", wash: "#ede9fe"},
  {label: "Gallery", icon: Images, color: "#be185d", wash: "#fce7f3"},
  {label: "Health", icon: HeartPulse, color: "#be123c", wash: "#ffe4e6"},
  {label: "Other payments", icon: Wallet, color: "#0f766e", wash: "#ccfbf1"},
  {label: "Notifications", icon: Bell, color: "#c2410c", wash: "#ffedd5"},
  {label: "Employees", icon: UsersRound, color: "#1d4ed8", wash: "#dbeafe"},
  {label: "Visitors", icon: UsersRound, color: "#0e7490", wash: "#cffafe"},
  {label: "Certificates", icon: Award, color: "#a16207", wash: "#fef3c7"},
  {label: "Reports", icon: FileCheck, color: "#1e3a8a", wash: "#e0e7ff"},
  {label: "Office", icon: Building2, color: "#334155", wash: "#e2e8f0"},
  {label: "Platform", icon: Settings2, color: "#4338ca", wash: "#e0e7ff"},
  {label: "Calendar", icon: CalendarDays, color: "#0369a1", wash: "#e0f2fe"},
  {label: "Circulars", icon: Megaphone, color: "#b45309", wash: "#ffedd5"},
  {label: "Exams", icon: FileCheck, color: "#6d28d9", wash: "#ede9fe"},
  {label: "Report cards", icon: Award, color: "#a16207", wash: "#fef9c3"},
  {label: "Teachers", icon: GraduationCap, color: "#1d4e89", wash: "#dbeafe"},
  {label: "Guardians", icon: UsersRound, color: "#0f766e", wash: "#ccfbf1"},
  {label: "School setup", icon: Settings2, color: "#334155", wash: "#e2e8f0"},
] as const;
type Section = typeof sections[number]["label"];
const message = (error: unknown) => error instanceof Error ? error.message : "The request failed. Please try again.";

export default function School() {
  const [context, setContext] = useState<Context>();
  const [section, setSection] = useState<Section>("Overview");
  const [academic, setAcademic] = useState<AcademicSetup>();
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const [dark, setDark] = useState(false);
  const admin = context?.institution.role === "school_admin";
  const platform = context?.institution.role === "platform_admin";
  const studentLogin = context?.institution.role === "demo_student";
  const reviewer = ["coordinator", "principal"].includes(context?.institution.role ?? "");
  const guardian = context?.institution.role === "guardian" || studentLogin;

  async function refresh() { setContext(await api.context()); }
  useEffect(() => {
    api.context().then(setContext).catch((failure: unknown) => {
      if (!(failure instanceof ApiError && failure.status === 401)) setError(message(failure));
    }).finally(() => setReady(true));
  }, []);
  useEffect(() => {
    if (!admin) return;
    let current = true;
    api.academicSetup().then(data => { if (current) setAcademic(data); }).catch((failure: unknown) => {
      if (current) setError(message(failure));
    });
    return () => { current = false; };
  }, [admin, context?.institution.id]);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try { await action(); }
    catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) setContext(undefined);
      setError(message(failure));
    } finally { setBusy(false); }
  }

  function submit(event: FormEvent<HTMLFormElement>, action: (values: FormData) => Promise<void>, reset = false) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    void run(async () => { await action(values); if (reset) form.reset(); });
  }

  const brand = <div className="brand"><img className="brand-mark" src="/mark.svg" alt=""/><span>Vedhansh <b>Schools</b><small>EDUCATIONAL INSTITUTIONS</small></span></div>;
  const feedback = error && <p className="error" role="alert">{error}</p>;

  if (!context) return <div className={dark ? "shell dark" : "shell"}><main className="login"><div className="login-copy">
    {brand}<div><p className="eyebrow">SCHOOL WORKSPACE</p><h1>Welcome back.</h1><p className="muted">Sign in to manage your school.</p></div>
    <form onSubmit={event => submit(event, async values => {
      await api.login(String(values.get("email")), String(values.get("password")));
      await refresh();
    })}>
      <label>Email or admission number<span className="field"><Mail size={18} aria-hidden="true"/><input name="email" type="text" autoComplete="username" autoCapitalize="none" required /></span></label>
      <label>Password<span className="field"><Lock size={18} aria-hidden="true"/><input name="password" type="password" autoComplete="current-password" required /></span></label>
      {feedback}
      <button className="primary" disabled={busy || !ready}>{busy ? "Signing in…" : "Sign in"}</button>
    </form><footer>Powered by Vedhansh Solutions</footer>
  </div><div className="login-art"><img className="login-logo" src="/mark.svg" alt="Vedhansh Schools"/><img src="/campus.svg" alt="Illustration of a school with a clock tower"/><p>The school day, all in one place.</p></div></main></div>;

  return <div className={dark ? "shell dark" : "shell"}><aside className="sidebar">
    {brand}
    <nav aria-label="School navigation">{sections.filter(item => item.label === "Platform" ? platform : platform ? item.label === "Overview" : admin || (!guardian &&
      (reviewer ? ["Overview", "Leave", "Announcements", "Calendar", "Circulars", "Report cards", "Notifications"] : ["Overview", "Attendance", "Timetable", "Leave", "Classwork", "Study materials", "Announcements", "Calendar", "Circulars", "Exams", "Report cards", "Notifications"]).includes(item.label))).map(({label, icon: Icon, color, wash}) =>
      <button aria-current={section === label ? "page" : undefined} key={label} onClick={() => { setError(""); setSection(label); }}><span className="nav-mark" style={{color, background: wash}}><Icon size={16}/></span>{label}</button>
    )}</nav>
    <div className="side-footer"><button disabled={busy} onClick={() => void run(async () => {
      await api.logout(); setContext(undefined); setSection("Overview"); setAcademic(undefined);
    })}><LogOut size={18}/> Sign out</button><footer>Powered by Vedhansh Solutions</footer></div>
  </aside><main className="workspace">
    <header className="top"><div><p className="eyebrow">{context.institution.name}</p><h1>{studentLogin ? "Student portal" : guardian ? "Family portal" : section}</h1></div><div className="top-actions">
      {context.institutions.length > 1 && <select aria-label="Current school" value={context.institution.id} disabled={busy} onChange={event => {
        const id = event.target.value;
        void run(async () => { await api.switchSchool(id); setAcademic(undefined); setSection("Overview"); await refresh(); });
      }}>{context.institutions.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select>}
      <button className="icon-button" aria-label={dark ? "Use light mode" : "Use dark mode"} onClick={() => setDark(!dark)}>{dark ? <Sun size={20}/> : <Moon size={20}/>}</button>
      <span className="avatar" title={context.name}>{context.name.slice(0, 1)}</span>
    </div></header>
    {feedback}
    {guardian && <FamilyPanel key={context.institution.id} api={api} schoolName={context.institution.name} studentLogin={studentLogin} accountId={context.account_id}/>}
    {section === "Guardians" && admin && <GuardiansPanel key={context.institution.id} api={api}/>}
    {section === "Admissions" && admin && <AdmissionsPanel key={context.institution.id} api={api} context={context} academic={academic} refresh={refresh}/>}
    {section === "Attendance" && <AttendancePanel key={context.institution.id} api={api} admin={admin}/>}
    {section === "Timetable" && <TimetablePanel key={context.institution.id} api={api} admin={admin}/>}
    {section === "Classwork" && <ClassworkPanel key={context.institution.id} api={api}/>}
    {section === "Study materials" && <StudyMaterialsPanel key={context.institution.id} api={api} staff admin={admin} branches={context.branches} years={context.years}/>}
    {section === "Feedback" && admin && <FeedbackPanel key={context.institution.id} api={api} admin/>}
    {section === "Leave" && !guardian && <div className="attendance-workspace" key={context.institution.id}>
      {admin && <LeavePanel api={api} admin/>}
      <LeavePanel api={api} admin={admin} employee/>
      <EmployeeAttendance api={api} admin={admin}/>
    </div>}
    {section === "Concerns" && admin && <ConcernsPanel key={context.institution.id} api={api} admin/>}
    {section === "Gate passes" && admin && <GatePassPanel key={context.institution.id} api={api} admin/>}
    {section === "Fees" && admin && <FeesPanel key={context.institution.id} api={api} classes={academic?.classes ?? []}/>}
    {section === "Transport" && admin && <TransportPanel key={context.institution.id} api={api}/>}
    {section === "Library" && admin && <LibraryPanel key={context.institution.id} api={api}/>}
    {section === "Gallery" && admin && <GalleryPanel key={context.institution.id} api={api} classes={academic?.classes ?? []}/>}
    {section === "Health" && admin && <HealthPanel key={context.institution.id} api={api}/>}
    {section === "Other payments" && admin && <OtherPaymentsPanel key={context.institution.id} api={api}/>}
    {section === "Notifications" && !guardian && <NotificationsPanel key={context.institution.id} api={api} admin={admin}/>}
    {section === "Employees" && admin && <EmployeesPanel key={context.institution.id} api={api}/>}
    {section === "Visitors" && admin && <VisitorsPanel key={context.institution.id} api={api}/>}
    {section === "Certificates" && admin && <CertificatesPanel key={context.institution.id} api={api} admin/>}
    {section === "Reports" && admin && <ReportsPanel key={context.institution.id} api={api}/>}
    {section === "Office" && admin && <OfficePanel key={context.institution.id} api={api} academic={academic}/>}
    {section === "Platform" && platform && <PlatformPanel key={context.institution.id} api={api}/>}
    {section === "Calendar" && <SchoolCalendar key={context.institution.id} api={api} admin={admin} branches={context.branches} years={context.years}/>}
    {section === "Circulars" && <AnnouncementsPanel key={context.institution.id} api={api} admin={admin} branches={context.branches} years={context.years} circulars/>}
    {section === "Announcements" && <AnnouncementsPanel key={context.institution.id} api={api} admin={admin} branches={context.branches} years={context.years}/>}
    {section === "Exams" && <ExamsPanel key={context.institution.id} api={api} admin={admin}/>}
    {section === "Report cards" && <ReportCardsPanel key={context.institution.id} api={api} role={context.institution.role}/>}
    {section === "Teachers" && admin && <TeachersPanel key={context.institution.id} api={api}/>}
    {section === "Overview" && !guardian && <><section className="hero"><div><p className="eyebrow">{context.institution.name}</p><h2>Welcome, {context.name.split(" ")[0]}.</h2><p>See how your school is set up and manage student records from your workspace.</p>{admin && <button onClick={() => setSection("Students")}>View student directory</button>}</div><img src="/campus.svg" alt="Illustration of a school with a clock tower"/></section>
      <h2 className="section-title">School at a glance</h2><div className="stats">
        {[[UsersRound, "Students", context.student_count], [Building2, "Branches", context.branches.length], [CalendarDays, "Academic years", context.years.length], [GraduationCap, "Classes", context.class_count], [LayoutDashboard, "Sections", context.section_count]].map(([Icon, label, count]) => {
          const MetricIcon = Icon as typeof UsersRound;
          return <article className="card metric" key={String(label)}><span className="metric-icon"><MetricIcon size={22}/></span><p>{String(label)}</p><strong>{String(count)}</strong></article>;
        })}
      </div></>}
    {section === "School setup" && admin && <div className="stats setup">
      {([{title: "Branches", records: context.branches, add: api.addBranch, placeholder: "Branch name"}, {title: "Academic years", records: context.years, add: api.addYear, placeholder: "Academic year name"}]).map(item => <section className="card" key={item.title}>
        <h2>{item.title}</h2><form onSubmit={event => submit(event, async data => { await item.add(String(data.get("name"))); await refresh(); }, true)}>
          <label>{item.placeholder}<input name="name" maxLength={160} required /></label><button className="primary" disabled={busy}>Add {item.title === "Branches" ? "branch" : "year"}</button>
        </form>{item.records.length ? <ul>{item.records.map(record => <li key={record.id}>{record.name}</li>)}</ul> : <p className="muted">No records yet.</p>}
      </section>)}
      {academic && <><section className="card"><h2>Classes</h2>
        {context.branches.length > 0 && context.years.length > 0
          ? <form onSubmit={event => submit(event, async data => {
            await api.addClass({name: String(data.get("name")), branch_id: String(data.get("branch")), year_id: String(data.get("year"))});
            await refresh(); setAcademic(await api.academicSetup());
          }, true)}>
            <label>Class name<input name="name" maxLength={160} required /></label>
            <label>Branch<select name="branch" required>{context.branches.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
            <label>Academic year<select name="year" required>{context.years.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
            <button className="primary" disabled={busy}>Add class</button>
          </form> : <p className="muted">Add a branch and academic year to create a class.</p>}
        {academic.classes.length > 0 && <ul>{academic.classes.map(item => <li key={item.id}>
          {item.name} · {context.branches.find(branch => branch.id === item.branch_id)?.name} · {context.years.find(year => year.id === item.year_id)?.name}
        </li>)}</ul>}
      </section><section className="card"><h2>Sections</h2>
        {academic.classes.length > 0 ? <form onSubmit={event => submit(event, async data => {
          await api.addSection(String(data.get("name")), String(data.get("class")));
          await refresh(); setAcademic(await api.academicSetup());
        }, true)}>
          <label>Section name<input name="name" maxLength={160} required /></label>
          <label>Class<select name="class" required>{academic.classes.map(item => <option key={item.id} value={item.id}>
            {item.name} · {context.branches.find(branch => branch.id === item.branch_id)?.name} · {context.years.find(year => year.id === item.year_id)?.name}
          </option>)}</select></label>
          <button className="primary" disabled={busy}>Add section</button>
        </form> : <p className="muted">Add a class to create its sections.</p>}
        {academic.sections.length > 0 && <ul>{academic.sections.map(item => <li key={item.id}>
          {academic.classes.find(classroom => classroom.id === item.class_id)?.name} · {item.name}
        </li>)}</ul>}
      </section></>}
    </div>}
    {section === "Students" && admin && <StudentsDirectory key={context.institution.id} api={api} context={context} academic={academic} refresh={refresh} openSetup={() => setSection("School setup")}/>}
  </main></div>;
}
