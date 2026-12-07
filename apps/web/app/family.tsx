"use client";

import {type FormEvent, useEffect, useState} from "react";
import { Award, Bell, BookMarked, BookOpen, Bus, CalendarDays, CalendarRange, ClipboardCheck, Clock, DoorOpen, HeartPulse, Images, Library, Megaphone, MessageCircleWarning, MessagesSquare, NotebookPen, Receipt, ThumbsUp, Wallet, type LucideIcon } from "lucide-react";
import {
  type ChildOverview, type FamilyStudent, type GuardianSetup, type createClient, attendanceLabels, homeworkReminderLabel, lessonTime, weekdays,
} from "@vedhansh/api-client";
import {FamilyHomework} from "./homework";
import { ClassPostList } from "./classwork";
import {LeavePanel} from "./student-leave";
import {GatePassPanel} from "./gate-pass";
import {FeesPanel} from "./fees";
import {GalleryPanel, HealthPanel, LibraryPanel, OtherPaymentsPanel, TransportPanel, WallPanel} from "./school-modules";
import {FeedbackPanel} from "./school-feedback";
import {ConcernsPanel} from "./concerns";
import {SchoolCalendar} from "./school-calendar";
import {StudyMaterialsPanel} from "./study-materials";
import { AnnouncementsTable } from "./announcements";
import { ExamResults } from "./exams";
import { ReportCardsTable } from "./report-cards";

type Client = ReturnType<typeof createClient>;
const message = (error: unknown) => error instanceof Error ? error.message : "Please try again.";

export function GuardiansPanel({api}: {api: Client}) {
  const [setup, setSetup] = useState<GuardianSetup>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let active = true;
    api.guardianSetup().then(data => { if (active) setSetup(data); })
      .catch(error => { if (active) setError(message(error)); });
    return () => { active = false; };
  }, [api]);

  async function update(action: () => Promise<unknown>, success: string) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
      setSetup(await api.guardianSetup());
      setNotice(success);
    } catch (error) { setError(message(error)); }
    finally { setBusy(false); }
  }

  function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    void update(async () => {
      await api.addGuardian({name: String(data.get("name")), email: String(data.get("email")), password: String(data.get("password"))});
      form.reset();
    }, "Guardian account created.");
  }

  return <div className="attendance-workspace">
    {error && <p className="error" role="alert">{error}</p>}
    {notice && <p className="save-feedback" role="status">{notice}</p>}
    {!setup && !error && <p role="status">Loading guardians…</p>}
    {setup && <div className="directory">
      <section className="card"><h2>Add a guardian</h2><form onSubmit={create}>
        <label>Full name<input name="name" maxLength={160} required/></label>
        <label>Email address<input type="email" name="email" maxLength={254} required/></label>
        <label>Initial password<input type="password" name="password" minLength={12} maxLength={256} autoComplete="new-password" required/></label>
        <button className="primary" disabled={busy}>Add guardian</button>
      </form></section>
      <section className="card"><h2>Linked students</h2>
        {setup.accounts.length > 0 ? <form onSubmit={event => {
          event.preventDefault();
          const values = new FormData(event.currentTarget);
          void update(() => api.linkGuardian({account_id: String(values.get("guardian")),
            admission_number: String(values.get("admission")), linked: true}), "Student linked.");
        }}>
          <label>Guardian<select name="guardian" required>
            {setup.accounts.map(account => <option key={account.id} value={account.id}>{account.name} · {account.email}</option>)}
          </select></label>
          <label>Student admission number<input name="admission" maxLength={40} required/></label>
          <p className="muted">Confirm the guardian’s relationship in school records before granting access.</p>
          <button className="primary" disabled={busy}>Link student</button>
        </form> : <p className="muted">Create a guardian account first.</p>}
        <ul className="student-list">{setup.links.map(link => <li key={link.account_id + link.admission_number}>
          <strong>{setup.accounts.find(account => account.id === link.account_id)?.name}</strong>
          <span>Admission number {link.admission_number}</span>
          <button className="secondary" disabled={busy} onClick={() => void update(() =>
            api.linkGuardian({...link, linked: false}), "Student access removed.")}>Remove access</button>
        </li>)}</ul>
      </section>
    </div>}
  </div>;
}

const introSlides = [
  ["Stay connected", "See announcements, messages, and updates from the school in one place."],
  ["Stay informed", "Follow the diary, assignments, events, and examinations for your child."],
  ["Track progress", "Open attendance, report cards, and published exam results."],
  ["Fee and school services", "Pay the fee balance, request a gate pass, and check transport, library, and health records."],
];

const tileMarks: Record<string, {Icon: LucideIcon; color: string; wash: string}> = {
  almanac: {Icon: BookOpen, color: "#1d4e89", wash: "#dbeafe"},
  calendar: {Icon: CalendarDays, color: "#2451a6", wash: "#e4ecff"},
  wall: {Icon: MessagesSquare, color: "#6d28d9", wash: "#ede9fe"},
  circulars: {Icon: Megaphone, color: "#b45309", wash: "#ffedd5"},
  gallery: {Icon: Images, color: "#be185d", wash: "#fce7f3"},
  events: {Icon: CalendarRange, color: "#0f766e", wash: "#ccfbf1"},
  announcements: {Icon: Bell, color: "#c2410c", wash: "#ffedd5"},
  assignments: {Icon: NotebookPen, color: "#6b3fa0", wash: "#f3e8ff"},
  diary: {Icon: BookMarked, color: "#1d6b8a", wash: "#d9f3fb"},
  gate: {Icon: DoorOpen, color: "#155e75", wash: "#cffafe"},
  attendance: {Icon: ClipboardCheck, color: "#1f7a4d", wash: "#def8ea"},
  health: {Icon: HeartPulse, color: "#be123c", wash: "#ffe4e6"},
  timetable: {Icon: Clock, color: "#1e40af", wash: "#dbeafe"},
  other: {Icon: Wallet, color: "#0f766e", wash: "#ccfbf1"},
  fees: {Icon: Receipt, color: "#166534", wash: "#dcfce7"},
  exams: {Icon: Award, color: "#6d28d9", wash: "#ede9fe"},
  transport: {Icon: Bus, color: "#1e40af", wash: "#dbeafe"},
  library: {Icon: Library, color: "#7c3aed", wash: "#ede9fe"},
  reports: {Icon: Award, color: "#a16207", wash: "#fef3c7"},
  concerns: {Icon: MessageCircleWarning, color: "#9f1239", wash: "#ffe4e6"},
  feedback: {Icon: ThumbsUp, color: "#0f766e", wash: "#ccfbf1"},
};

const parentGroups: {title: string; tiles: [string, string][]}[] = [
  {title: "Communication", tiles: [["Almanac", "almanac"], ["Event calendar", "calendar"], ["Student wall", "wall"], ["Circular", "circulars"], ["Gallery", "gallery"], ["Monthly events", "events"], ["Announcements", "announcements"], ["Assignments", "assignments"], ["Class diary", "diary"]]},
  {title: "School services", tiles: [["Gate pass", "gate"], ["Attendance", "attendance"], ["Health", "health"], ["Timetable", "timetable"]]},
  {title: "Finance", tiles: [["Other payments", "other"], ["Fee details", "fees"]]},
  {title: "Online exams", tiles: [["Exam results", "exams"]]},
  {title: "Transport", tiles: [["Transport info", "transport"]]},
  {title: "Library", tiles: [["Library", "library"]]},
  {title: "Grade book", tiles: [["Report card", "reports"]]},
  {title: "Help", tiles: [["Raise a concern", "concerns"], ["Help us improve", "feedback"]]},
];

function StudentFace({child}: {child: FamilyStudent}) {
  if (!child.has_photo) return <span className="student-face" aria-hidden="true">{child.name.slice(0, 1)}</span>;
  return <img className="student-face" alt="" src={"/api/school/student-photo?" + new URLSearchParams({student_id: child.id})}/>;
}

export function FamilyPanel({api, schoolName, studentLogin, accountId}: {api: Client; schoolName: string; studentLogin: boolean; accountId: string}) {
  const [children, setChildren] = useState<FamilyStudent[]>();
  const [selected, setSelected] = useState("");
  const [screen, setScreen] = useState("");
  const [intro, setIntro] = useState<number | null>(null);
  const [error, setError] = useState("");
  const introKey = "vedhansh-intro:" + accountId;

  useEffect(() => {
    if (!localStorage.getItem(introKey)) setIntro(0);
  }, [introKey]);
  useEffect(() => {
    let active = true;
    api.family().then(rows => { if (active) setChildren(rows); })
      .catch(error => { if (active) setError(message(error)); });
    return () => { active = false; };
  }, [api]);

  function finishIntro() {
    localStorage.setItem(introKey, "1");
    setIntro(null);
  }

  if (intro !== null) return <section className="card intro-slide">
    <img className="login-logo" src="/mark.svg" alt="Vedhansh Schools"/>
    <p className="eyebrow">Vedhansh Schools</p>
    <h2>{introSlides[intro][0]}</h2>
    <p>{introSlides[intro][1]}</p>
    <div className="intro-actions">
      <button className="secondary" type="button" onClick={finishIntro}>Skip</button>
      <button className="primary" type="button" onClick={() => {
        if (intro === introSlides.length - 1) finishIntro();
        else setIntro(intro + 1);
      }}>{intro === introSlides.length - 1 ? "Start" : "Next"}</button>
    </div>
  </section>;
  if (error) return <p className="error" role="alert">{error}</p>;
  if (!children) return <p role="status">Loading linked students…</p>;
  if (!children.length) return <div className="attendance-workspace">
    <p className="card">Ask the school office to link your student account.</p><ConcernsPanel api={api}/><FeedbackPanel api={api}/>
  </div>;
  if (!selected) return <section className="card">
    <p className="eyebrow">{schoolName}</p>
    <div className="child-cards">{children.map(child => <button key={child.id} type="button" onClick={() => setSelected(child.id)}>
      <StudentFace child={child}/>
      <span><strong>{child.name}</strong><small>{[child.grade, child.section_name].filter(Boolean).join(" · ")}</small><small>{child.admission_number}</small></span>
    </button>)}</div>
  </section>;

  const student = children.find(child => child.id === selected);
  const studentName = student?.name ?? "";
  return <div className="attendance-workspace">
    <div className="card" style={{display: "flex", justifyContent: "space-between", gap: 12, alignItems: "center"}}>
      <div className="student-line">{student && <StudentFace child={student}/>}<div><p className="eyebrow">{schoolName}</p><h2>{screen ? parentGroups.flatMap(group => group.tiles).find(([, id]) => id === screen)?.[0] : studentName}</h2></div></div>
      <button className="secondary" type="button" onClick={() => screen ? setScreen("") : setSelected("")}>{screen ? "Modules" : "Students"}</button>
    </div>
    {!screen && <div className="parent-home">{parentGroups.map(group => <section key={group.title} className="parent-group">
      <h2>{group.title}</h2>
      <div className="parent-tiles">{group.tiles.map(([label, id], index) => {
        const mark = tileMarks[id];
        const Icon = mark?.Icon;
        return <button key={id} type="button" style={{animationDelay: `${index * 45}ms`}} onClick={() => setScreen(id)}>
          <span className="tile-mark" aria-hidden="true" style={mark ? {color: mark.color, background: mark.wash} : undefined}>{Icon ? <Icon size={22}/> : label.slice(0, 1)}</span>{label}
        </button>;
      })}</div>
    </section>)}</div>}
    {!!screen && <ChildScreen key={selected + screen} api={api} student={selected} studentName={studentName} schoolName={schoolName} studentLogin={studentLogin} screen={screen}/>}
  </div>;
}

function ChildScreen({api, student, studentName, schoolName, studentLogin, screen}: {
  api: Client; student: string; studentName: string; schoolName: string; studentLogin: boolean; screen: string;
}) {
  const [data, setData] = useState<ChildOverview>();
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api.child(student).then(data => { if (active) setData(data); })
      .catch(error => { if (active) setError(message(error)); });
    return () => { active = false; };
  }, [api, student]);

  if (error) return <p className="error" role="alert">{error}</p>;
  if (!data) return <p role="status">Loading student information…</p>;

  const present = data.attendance.filter(item => item.status === "present" || item.status === "late").length;
  const absent = data.attendance.filter(item => item.status === "absent").length;
  const refreshChild = async () => setData(await api.child(student));
  const markRead = async (feed: "announcements" | "circulars", id: string) => {
    await api.acknowledgeAnnouncement(id);
    setData(current => current && {...current, [feed]: current[feed].map(item => item.id === id ? {...item, is_read: true} : item)});
  };

  if (screen === "attendance") return <section className="card">
    <p>Recorded days {data.attendance.length} · Present {present} · Absent {absent}</p>
    {data.attendance.length ? <ul className="student-list">{data.attendance.map((record, index) =>
      <li key={record.day + index}><strong>{attendanceLabels[record.status]}</strong><span>{record.day}</span></li>
    )}</ul> : <p className="muted">No attendance recorded yet.</p>}
    {!!data.period_attendance.length && <div className="directory-table-wrap"><table className="directory-table">
      <thead><tr><th scope="col">Date</th><th scope="col">Period</th><th scope="col">Status</th></tr></thead>
      <tbody>{data.period_attendance.map(mark => <tr key={mark.day + mark.lesson_id}>
        <td>{mark.day}</td><th scope="row">{mark.subject} · {lessonTime(mark.start_minute)}</th><td>{attendanceLabels[mark.status]}</td>
      </tr>)}</tbody>
    </table></div>}
  </section>;
  if (screen === "timetable") return <section className="card">
    {data.timetable.length ? <ul className="student-list">{data.timetable.map(lesson => <li key={lesson.id}>
      <strong>{lesson.subject}</strong>
      <span>{weekdays[lesson.weekday - 1]} · {lessonTime(lesson.start_minute)}–{lessonTime(lesson.end_minute)} · {lesson.room}</span>
      <span>{lesson.teacher_name}</span>
    </li>)}</ul> : <p className="muted">No timetable found.</p>}
  </section>;
  if (screen === "diary") return <section className="card"><ClassPostList posts={data.class_posts.filter(post => post.kind === "diary")}/></section>;
  if (screen === "assignments") return <div className="attendance-workspace">
    {!!data.homework_reminders.length && <section className="card"><ul className="student-list">{data.homework_reminders.map(item => <li key={item.post_id}>
      <strong>{item.title}</strong><span>{item.subject} · {item.due_on} · {homeworkReminderLabel(item.days_remaining)}</span>
    </li>)}</ul></section>}
    <ClassPostList posts={data.class_posts.filter(post => post.kind === "homework")}/>
    <FamilyHomework api={api} posts={data.class_posts.filter(post => post.submission_mode !== "none")}
      submissions={data.homework_submissions} student={student} studentLogin={studentLogin} refresh={refreshChild}/>
  </div>;
  if (screen === "announcements") return <section className="card"><AnnouncementsTable items={data.announcements} acknowledge={id => markRead("announcements", id)}/></section>;
  if (screen === "circulars") return <section className="card"><AnnouncementsTable circulars items={data.circulars} acknowledge={id => markRead("circulars", id)}/></section>;
  if (screen === "calendar" || screen === "events") return <SchoolCalendar api={api} student={student}/>;
  if (screen === "almanac") return <StudyMaterialsPanel api={api} student={student}/>;
  if (screen === "reports") return <section className="card">{data.report_cards.length ? <ReportCardsTable cards={data.report_cards}/> : <p className="muted">A report card has not been published for this student.</p>}</section>;
  if (screen === "exams") return <ExamResults results={data.exam_results} studentName={studentName} schoolName={schoolName}/>;
  if (screen === "gate") return <><LeavePanel api={api} student={student} guardian={!studentLogin}/>{!studentLogin && <GatePassPanel api={api} student={student}/>}</>;
  if (screen === "fees") return <FeesPanel api={api} student={student}/>;
  if (screen === "other") return <OtherPaymentsPanel api={api} student={student}/>;
  if (screen === "transport") return <TransportPanel api={api} student={student}/>;
  if (screen === "library") return <LibraryPanel api={api} student={student}/>;
  if (screen === "gallery") return <GalleryPanel api={api} student={student}/>;
  if (screen === "health") return <HealthPanel api={api} student={student}/>;
  if (screen === "wall") return <WallPanel api={api} student={student}/>;
  if (screen === "concerns") return <ConcernsPanel api={api}/>;
  if (screen === "feedback") return <FeedbackPanel api={api}/>;
  return <p className="muted">This screen is not available.</p>;
}
