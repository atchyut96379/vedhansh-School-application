import {useEffect, useMemo, useState} from "react";
import {ActivityIndicator, Linking, Pressable, StyleSheet, Text, TextInput, View} from "react-native";
import {
  type Announcement, type ChildOverview, type ClassPost, type HomeworkRecord, type NamedRecord, type StudyMaterial, announcementPublication, attendanceLabels, createClient, homeworkReminderLabel, homeworkStatus, lessonTime, materialKinds, newStudyMaterials, weekdays,
} from "@vedhansh/api-client";

import {PortalAttachment} from "./portal-attachment";
import {MobileFeedback} from "./school-feedback";
import {MobileStudentLeave} from "./student-leave";
import {MobileGatePass} from "./gate-pass";
import {MobileFees} from "./fees";
import {MobileFamilyModules} from "./school-modules";
import {MobileConcerns} from "./concerns";
import {MobileCalendar} from "./school-calendar";

type Theme = {ink: string; muted: string; panel: string; border: string};
const message = (error: unknown) => error instanceof Error ? error.message : "Please try again.";

export function MobileFamily({base, token, theme, studentLogin}: {base: string; token: string; theme: Theme; studentLogin: boolean}) {
  const api = useMemo(() => createClient(base, token), [base, token]);
  const [children, setChildren] = useState<NamedRecord[]>();
  const [selected, setSelected] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api.family().then(rows => { if (active) { setChildren(rows); setSelected(rows[0]?.id ?? ""); } })
      .catch(error => { if (active) setError(message(error)); });
    return () => { active = false; };
  }, [api]);

  const [screen, setScreen] = useState("");
  const [intro, setIntro] = useState(0);
  const slides = [
    ["Stay connected", "See announcements, messages, and updates from the school in one place."],
    ["Stay informed", "Follow the diary, assignments, events, and examinations for your child."],
    ["Track progress", "Open attendance, report cards, and published exam results."],
    ["Fee and school services", "Pay the fee balance, request a gate pass, and check transport, library, and health records."],
  ];
  if (intro < slides.length) return <View style={[styles.card, {backgroundColor: theme.panel, borderColor: theme.border}]}>
    <Text accessibilityRole="header" style={[styles.title, {color: theme.ink}]}>{slides[intro][0]}</Text>
    <Text style={{color: theme.muted}}>{slides[intro][1]}</Text>
    <View style={{flexDirection: "row", gap: 8}}>
      <Pressable accessibilityRole="button" onPress={() => setIntro(slides.length)} style={[styles.button, {flex: 1, backgroundColor: "#d7e2f2"}]}><Text style={{fontWeight: "700", textAlign: "center", color: theme.ink}}>Skip</Text></Pressable>
      <Pressable accessibilityRole="button" onPress={() => setIntro(intro + 1)} style={[styles.button, {flex: 1}]}><Text style={styles.buttonText}>{intro === slides.length - 1 ? "Start" : "Next"}</Text></Pressable>
    </View>
  </View>;

  return <View style={[styles.card, {backgroundColor: theme.panel, borderColor: theme.border}]}>
    <Text accessibilityRole="header" style={[styles.title, {color: theme.ink}]}>{studentLogin ? "Student portal" : "Family portal"}</Text>
    {!!error && <Text accessibilityRole="alert" style={{color: theme.ink}}>{error}</Text>}
    {!children && !error && <ActivityIndicator accessibilityLabel="Loading linked students"/>}
    {children?.length === 0 && <Text style={{color: theme.muted}}>Ask the school office to link your student account.</Text>}
    {!selected && children?.map(child => <Pressable key={child.id} accessibilityRole="button" onPress={() => setSelected(child.id)} style={styles.button}>
      <Text style={styles.buttonText}>{child.name}</Text>
    </Pressable>)}
    {!!selected && <>
      <Pressable accessibilityRole="button" onPress={() => screen ? setScreen("") : setSelected("")} style={[styles.button, {backgroundColor: "#d7e2f2"}]}>
        <Text style={{color: theme.ink, fontWeight: "700", textAlign: "center"}}>{screen ? "Home" : "Change student"}</Text>
      </Pressable>
      {!screen && <ParentHome theme={theme} open={setScreen}/>}
      {!!screen && <ChildView key={selected + screen} api={api} id={selected} theme={theme} studentLogin={studentLogin} base={base} token={token} screen={screen}/>}
    </>}
  </View>;
}

const tileMarks: Record<string, {glyph: string; color: string; wash: string}> = {
  almanac: {glyph: "Ab", color: "#1d4e89", wash: "#dbeafe"},
  calendar: {glyph: "Ev", color: "#2451a6", wash: "#e4ecff"},
  wall: {glyph: "Wa", color: "#6d28d9", wash: "#ede9fe"},
  circulars: {glyph: "Ci", color: "#b45309", wash: "#ffedd5"},
  announcements: {glyph: "An", color: "#c2410c", wash: "#ffedd5"},
  assignments: {glyph: "As", color: "#6b3fa0", wash: "#f3e8ff"},
  diary: {glyph: "Di", color: "#1d6b8a", wash: "#d9f3fb"},
  gate: {glyph: "Gp", color: "#155e75", wash: "#cffafe"},
  attendance: {glyph: "At", color: "#1f7a4d", wash: "#def8ea"},
  health: {glyph: "He", color: "#be123c", wash: "#ffe4e6"},
  timetable: {glyph: "Tt", color: "#1e40af", wash: "#dbeafe"},
  other: {glyph: "Op", color: "#0f766e", wash: "#ccfbf1"},
  fees: {glyph: "Fe", color: "#166534", wash: "#dcfce7"},
  exams: {glyph: "Ex", color: "#6d28d9", wash: "#ede9fe"},
  reports: {glyph: "Rc", color: "#a16207", wash: "#fef3c7"},
  transport: {glyph: "Tr", color: "#1e40af", wash: "#dbeafe"},
  library: {glyph: "Li", color: "#7c3aed", wash: "#ede9fe"},
  concerns: {glyph: "Co", color: "#9f1239", wash: "#ffe4e6"},
  feedback: {glyph: "Fb", color: "#0f766e", wash: "#ccfbf1"},
};

const mobileGroups: {title: string; tiles: [string, string][]}[] = [
  {title: "Communication", tiles: [["Almanac", "almanac"], ["Event calendar", "calendar"], ["Student wall", "wall"], ["Circular", "circulars"], ["Announcements", "announcements"], ["Assignments", "assignments"], ["Class diary", "diary"]]},
  {title: "School services", tiles: [["Gate pass", "gate"], ["Attendance", "attendance"], ["Health", "health"], ["Timetable", "timetable"]]},
  {title: "Finance", tiles: [["Other payments", "other"], ["Fee details", "fees"]]},
  {title: "Exams and reports", tiles: [["Exam results", "exams"], ["Report card", "reports"]]},
  {title: "Transport and library", tiles: [["Transport info", "transport"], ["Library", "library"]]},
  {title: "Help", tiles: [["Raise a concern", "concerns"], ["Help us improve", "feedback"]]},
];

function ParentHome({theme, open}: {theme: Theme; open: (screen: string) => void}) {
  return <>
    {mobileGroups.map(group => <View key={group.title} style={{gap: 8}}>
      <Text accessibilityRole="header" style={[styles.heading, {color: "#294fa3"}]}>{group.title}</Text>
      <View style={{flexDirection: "row", flexWrap: "wrap", gap: 8}}>
        {group.tiles.map(([label, id]) => {
          const mark = tileMarks[id] ?? {glyph: label.slice(0, 1), color: "#1d4e89", wash: "#dbeafe"};
          return <Pressable key={id} accessibilityRole="button" onPress={() => open(id)} style={{width: "31%", minHeight: 96, borderWidth: 1, borderColor: theme.border, borderRadius: 14, padding: 8, justifyContent: "center", alignItems: "center", gap: 6}}>
            <View style={{width: 36, height: 36, borderRadius: 12, backgroundColor: mark.wash, alignItems: "center", justifyContent: "center"}}>
              <Text style={{color: mark.color, fontWeight: "800"}}>{mark.glyph}</Text>
            </View>
            <Text style={{color: theme.ink, fontWeight: "700", textAlign: "center", fontSize: 12}}>{label}</Text>
          </Pressable>;
        })}
      </View>
    </View>)}
  </>;
}

function ChildView({api, id, theme, studentLogin, base, token, screen}: {
  api: ReturnType<typeof createClient>; id: string; theme: Theme; studentLogin: boolean; base: string; token: string; screen: string;
}) {
  const [child, setChild] = useState<ChildOverview>();
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api.child(id).then(item => { if (active) setChild(item); })
      .catch(error => { if (active) setError(message(error)); });
    return () => { active = false; };
  }, [api, id]);

  if (error) return <Text accessibilityRole="alert" style={{color: theme.ink}}>{error}</Text>;
  if (!child) return <ActivityIndicator accessibilityLabel="Loading student information"/>;

  const posts = child.class_posts.filter(post => screen === "diary" ? post.kind === "diary" : screen === "assignments" ? post.kind === "homework" : false);
  return <>
    {screen === "assignments" && child.homework_reminders.map(item => <View key={item.post_id}>
      <Text style={{color: theme.ink, fontWeight: "700"}}>{item.title} · {item.subject}</Text>
      <Text style={{color: theme.muted}}>{homeworkReminderLabel(item.days_remaining)} · {item.due_on}</Text>
    </View>)}
    {screen === "attendance" && <>
      {child.attendance.length === 0 && <Text style={{color: theme.muted}}>No attendance recorded yet.</Text>}
      {child.attendance.map((record, index) => <Text key={record.day + index} style={{color: theme.ink}}>{record.day} · {attendanceLabels[record.status]}</Text>)}
      {child.period_attendance.map(mark => <Text key={mark.day + mark.lesson_id} style={{color: theme.ink}}>{mark.day} · {mark.subject} · {lessonTime(mark.start_minute)} · {attendanceLabels[mark.status]}</Text>)}
    </>}
    {screen === "timetable" && <>
      {child.timetable.length === 0 && <Text style={{color: theme.muted}}>No timetable found.</Text>}
      {child.timetable.map(item => <View key={item.id}>
        <Text style={{color: theme.ink, fontWeight: "700"}}>{item.subject}</Text>
        <Text style={{color: theme.muted}}>{weekdays[item.weekday - 1]} · {lessonTime(item.start_minute)}–{lessonTime(item.end_minute)} · {item.room} · {item.teacher_name}</Text>
      </View>)}
    </>}
    {(screen === "diary" || screen === "assignments") && <>
      {posts.length === 0 && <Text style={{color: theme.muted}}>{screen === "diary" ? "No class diary for this day." : "No assignments or homework for now."}</Text>}
      {posts.map(post => <View key={post.id}>
        <Text style={{color: theme.ink, fontWeight: "700"}}>{post.title}</Text>
        <Text style={{color: theme.muted}}>{post.subject}{post.due_on ? " · Due " + post.due_on : ""}</Text>
        <Text style={{color: theme.ink}}>{post.details}</Text>
        {post.attachment_name && <PortalAttachment name={post.attachment_name} id={post.id} path={"/class-post-attachment?" + new URLSearchParams({post_id: post.id})} base={base} token={token} theme={theme}/>}
        {post.submission_mode !== "none" && <MobileHomework post={post} theme={theme}
          submission={child.homework_submissions.find(item => item.post_id === post.id)}
          submit={studentLogin && post.submission_mode === "online" ? async response => {
            await api.submitHomework({post_id: post.id, student_id: id, response});
            setChild(await api.child(id));
          } : undefined}/>}
      </View>)}
    </>}
    {(screen === "announcements" || screen === "circulars") && <MobileNoticeList items={child[screen]} circulars={screen === "circulars"} theme={theme} base={base} token={token}
      acknowledge={async noticeId => {
        await api.acknowledgeAnnouncement(noticeId);
        setChild(current => current && {...current, [screen]: current[screen].map(notice => notice.id === noticeId ? {...notice, is_read: true} : notice)});
      }}/>}
    {screen === "gate" && <>
      <MobileStudentLeave base={base} token={token} theme={theme} student={id} guardian={!studentLogin}/>
      {!studentLogin && <MobileGatePass base={base} token={token} theme={theme} student={id}/>}
    </>}
    {screen === "fees" && !studentLogin && <MobileFees base={base} token={token} theme={theme} student={id}/>}
    {(screen === "other" || screen === "transport" || screen === "library" || screen === "health" || screen === "wall") && <MobileFamilyModules base={base} token={token} theme={theme} student={id} focus={screen}/>}
    {(screen === "calendar" || screen === "events") && <MobileCalendar base={base} token={token} theme={theme} student={id}/>}
    {screen === "almanac" && <MobileStudyMaterials base={base} token={token} theme={theme} student={id}/>}
    {screen === "exams" && <>
      {child.exam_results.length === 0 && <Text style={{color: theme.muted}}>No exam results have been published.</Text>}
      {child.exam_results.map(item => <Text key={item.id} style={{color: theme.ink}}>{item.title} · {item.subject} · {item.marks} / {item.max_marks}</Text>)}
    </>}
    {screen === "reports" && <>
      {child.report_cards.length === 0 && <Text style={{color: theme.muted}}>A report card has not been published for this student.</Text>}
      {child.report_cards.map(card => <View key={card.id}>
        <Text style={{color: theme.ink, fontWeight: "700"}}>{card.term} · {card.snapshot.academic_year}</Text>
        <Text style={{color: theme.muted}}>{card.snapshot.classroom} · {card.snapshot.marks} / {card.snapshot.maximum} ({card.snapshot.percentage}%)</Text>
      </View>)}
    </>}
    {screen === "concerns" && <MobileConcerns base={base} token={token} theme={theme}/>}
    {screen === "feedback" && <MobileFeedback base={base} token={token} theme={theme}/>}
  </>;
}

export function MobileStudyMaterials({base, token, theme, student}: {
  base: string; token: string; theme: Theme; student?: string;
}) {
  const api = useMemo(() => createClient(base, token), [base, token]);
  const [items, setItems] = useState<StudyMaterial[]>();
  const [search, setSearch] = useState("");
  const [subject, setSubject] = useState("");
  const [chapter, setChapter] = useState("");
  const [marking, setMarking] = useState("");
  const [showNew, setShowNew] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api.studyMaterials(student).then(data => { if (active) setItems(data); })
      .catch(error => { if (active) setError(message(error)); });
    return () => { active = false; };
  }, [api, student]);
  const unread = newStudyMaterials(items ?? []);
  const subjects = Array.from(new Set(items?.map(item => item.subject))).sort().map(value => ({label: value, value}));
  const chapters = Array.from(new Set(items?.filter(item => !subject || item.subject === subject).map(item => item.chapter)))
    .sort().map(value => ({label: value, value}));
  const term = search.trim().toLowerCase();
  const matches = (showNew ? unread : items)?.filter(item => (!subject || item.subject === subject) && (!chapter || item.chapter === chapter)
    && [item.title, item.subject, item.chapter, item.description].some(value => value.toLowerCase().includes(term)));
  async function markRead(id: string) {
    setError("");
    setMarking(id);
    try {
      await api.markStudyMaterialRead(id, student);
      setItems(current => current?.map(item => item.id === id ? {...item, is_new: false} : item));
    } catch (error) { setError(message(error)); }
    finally { setMarking(""); }
  }
  return <View style={[styles.card, {backgroundColor: theme.panel, borderColor: theme.border}]}>
    <Text accessibilityRole="header" style={[styles.heading, {color: theme.ink}]}>Study materials</Text>
    {!!error && <Text accessibilityRole="alert" style={{color: theme.ink}}>{error}</Text>}
    {!items && !error && <ActivityIndicator accessibilityLabel="Loading study materials"/>}
    {!!unread.length && <Text accessibilityLiveRegion="polite" style={{color: theme.ink}}>
      {unread.length} new {unread.length === 1 ? "study material" : "study materials"}
    </Text>}
    {(!!unread.length || showNew) && <Pressable accessibilityRole="button" accessibilityState={{selected: showNew}}
      onPress={() => { setShowNew(!showNew); setSearch(""); setSubject(""); setChapter(""); }} style={styles.button}>
      <Text style={styles.buttonText}>{showNew ? "Show all materials" : "Show new materials"}</Text>
    </Pressable>}
    {!!items?.length && <>
      <TextInput accessibilityLabel="Search study materials" placeholder="Search materials" placeholderTextColor={theme.muted}
        value={search} onChangeText={setSearch} style={[styles.noticeFilter, {color: theme.ink, borderColor: theme.border}]}/>
      <NoticeFilter label="Subject" options={subjects} value={subject} change={value => { setSubject(value); setChapter(""); }} theme={theme}/>
      <NoticeFilter label="Chapter" options={chapters} value={chapter} change={setChapter} theme={theme}/>
    </>}
    {matches?.length === 0 && <Text style={{color: theme.muted}}>{showNew && !unread.length ? "You’re caught up." : items?.length ? "No materials match your filters." : "No study materials yet."}</Text>}
    {matches?.map(item => <View key={item.id} style={{gap: 5}}>
      <Text style={{color: theme.ink, fontWeight: "700"}}>{item.title}</Text>
      <Text style={{color: theme.muted}}>{item.subject} · {item.chapter} · {materialKinds[item.kind]}{item.is_new ? " · New" : !item.published ? " · Draft" : ""}</Text>
      {!!item.description && <Text style={{color: theme.ink}}>{item.description}</Text>}
      {!!item.attachment_name && <PortalAttachment name={item.attachment_name} id={item.id} base={base} token={token} theme={theme}
        path={async () => (await api.studyMaterialDownload(item.id)).path}/>}
      {item.is_new && <Pressable accessibilityRole="button" disabled={!!marking} onPress={() => void markRead(item.id)} style={styles.button}>
        <Text style={styles.buttonText}>{marking === item.id ? "Saving…" : "Mark as read"}</Text>
      </Pressable>}
      {item.url && <Pressable accessibilityRole="link" style={styles.button} onPress={() => {
        const link = item.url;
        if (link) void Linking.openURL(link).catch(error => setError(message(error)));
      }}><Text style={styles.buttonText}>Open learning link</Text></Pressable>}
    </View>)}
  </View>;
}

export function MobileStaffAnnouncements({base, token, theme, circulars = false}: {
  base: string; token: string; theme: Theme; circulars?: boolean;
}) {
  const api = useMemo(() => createClient(base, token), [base, token]);
  const [items, setItems] = useState<Announcement[]>();
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api.announcements(circulars).then(result => { if (active) setItems(result); })
      .catch(error => { if (active) setError(message(error)); });
    return () => { active = false; };
  }, [api, circulars]);
  return <View style={[styles.card, {backgroundColor: theme.panel, borderColor: theme.border}]}>
    <Text accessibilityRole="header" style={[styles.title, {color: theme.ink}]}>{circulars ? "Circulars" : "Announcements"}</Text>
    {!!error && <Text accessibilityRole="alert" style={{color: theme.ink}}>{error}</Text>}
    {!items && !error && <ActivityIndicator accessibilityLabel={circulars ? "Loading circulars" : "Loading announcements"}/>}
    {items && <MobileNoticeList items={items} circulars={circulars} theme={theme} base={base} token={token}
      acknowledge={async id => {
        await api.acknowledgeAnnouncement(id);
        setItems(current => current?.map(notice => notice.id === id ? {...notice, is_read: true} : notice));
      }}/>}
  </View>;
}

const publicationMonths = [
  "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December",
];
const monthOptions = publicationMonths.map((label, index) => ({label, value: String(index + 1).padStart(2, "0")}));

function MobileNoticeList({items, circulars, base, token, theme, acknowledge}: {
  items: Announcement[]; circulars: boolean; base: string; token: string; theme: Theme; acknowledge: (id: string) => Promise<void>;
}) {
  const [search, setSearch] = useState("");
  const [month, setMonth] = useState("");
  const [year, setYear] = useState("");
  const [showDateFilters, setShowDateFilters] = useState(false);
  const term = search.trim().toLowerCase();
  const years = Array.from(new Set(items.flatMap(item => item.publish_on ? [item.publish_on.slice(0, 4)] : [])))
    .sort().reverse().map(value => ({label: value, value}));
  const matches = circulars ? items.filter(item =>
    (!month || item.publish_on?.slice(5, 7) === month)
    && (!year || item.publish_on?.slice(0, 4) === year)
    && [item.circular_number ?? "", item.title, item.details].some(value => value.toLowerCase().includes(term)),
  ) : items;
  const activeDate = [month && publicationMonths[Number(month) - 1], year].filter(Boolean).join(" ");
  const hasFilters = !!(term || month || year);
  return <View style={{gap: 10}}>
    {circulars && items.length > 0 && <>
      <TextInput accessibilityLabel="Search circulars" placeholder="Search by number, title or text" placeholderTextColor={theme.muted}
        value={search} onChangeText={setSearch} returnKeyType="search"
        style={[styles.noticeFilter, {color: theme.ink, borderColor: theme.border}]}/>
      <Pressable accessibilityRole="button" accessibilityState={{expanded: showDateFilters}}
        onPress={() => setShowDateFilters(value => !value)} style={[styles.noticeFilter, {borderColor: theme.border}]}>
        <Text style={{color: theme.ink}}>{activeDate ? "Publication date · " + activeDate : "Filter by publication date"}</Text>
      </Pressable>
      {showDateFilters && <>
        <NoticeFilter label="Month" options={monthOptions} value={month} change={setMonth} theme={theme}/>
        <NoticeFilter label="Year" options={years} value={year} change={setYear} theme={theme}/>
      </>}
      {hasFilters && <Pressable accessibilityRole="button" onPress={() => { setSearch(""); setMonth(""); setYear(""); }}
        style={[styles.noticeFilter, {borderColor: theme.border}]}>
        <Text style={{color: theme.ink}}>Clear filters</Text>
      </Pressable>}
    </>}
    {matches.length === 0 && <Text accessibilityLiveRegion="polite" style={{color: theme.muted}}>
      {circulars ? (hasFilters ? "No circulars match your filters." : "No circulars yet.") : "No announcements yet."}
    </Text>}
    {matches.map(item => <MobileAnnouncement key={item.id} item={item} theme={theme} base={base} token={token}
      acknowledge={() => acknowledge(item.id)}/>)}
  </View>;
}

function NoticeFilter({label, options, value, change, theme}: {
  label: string; options: {label: string; value: string}[]; value: string; change: (value: string) => void; theme: Theme;
}) {
  return <View style={{gap: 6}}>
    <Text style={{color: theme.ink, fontWeight: "700"}}>{label}</Text>
    <View style={styles.noticeChoices}>
      {[{label: "All", value: ""}, ...options].map(option => {
        const selected = option.value === value;
        return <Pressable key={option.value} accessibilityLabel={option.value ? option.label : "All " + label.toLowerCase() + "s"}
          accessibilityRole="button" accessibilityState={{selected}} onPress={() => change(option.value)}
          style={[styles.noticeFilter, {borderColor: theme.border}, selected && styles.selected]}>
          <Text style={{color: selected ? "#fff" : theme.ink}}>{option.label}</Text>
        </Pressable>;
      })}
    </View>
  </View>;
}

function MobileAnnouncement({item, theme, base, token, acknowledge}: {
  item: Announcement; theme: Theme; base: string; token: string; acknowledge: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function markRead() {
    setBusy(true);
    setError("");
    try { await acknowledge(); }
    catch (error) { setError(message(error)); }
    finally { setBusy(false); }
  }
  return <View style={{gap: 6}}>
    <Text style={{color: theme.ink, fontWeight: "700"}}>{item.circular_number ? item.circular_number + " · " : ""}{item.title}</Text>
    <Text style={{color: theme.muted}}>{item.category} · {item.priority} · {announcementPublication(item)} · {item.is_read ? "Read" : "Unread"}</Text>
    <Text style={{color: theme.ink}}>{item.details}</Text>
    {!!item.publisher_name && <Text style={{color: theme.muted}}>Published by {item.publisher_name}</Text>}
    {item.attachment_name && <PortalAttachment name={item.attachment_name} id={item.id}
      path={"/announcement-attachment?" + new URLSearchParams({announcement_id: item.id})} base={base} token={token} theme={theme}/>}
    {!!error && <Text accessibilityRole="alert" style={{color: theme.ink}}>{error}</Text>}
    {!item.is_read && <Pressable accessibilityRole="button" disabled={busy} onPress={() => void markRead()} style={styles.button}>
      <Text style={styles.buttonText}>{busy ? "Saving…" : "Mark as read"}</Text>
    </Pressable>}
  </View>;
}

function MobileHomework({post, submission, theme, submit}: {
  post: ClassPost; submission?: HomeworkRecord; theme: Theme; submit?: (response: string) => Promise<void>;
}) {
  const [editing, setEditing] = useState(false);
  const [response, setResponse] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function save() {
    if (!submit || !response.trim()) return;
    setBusy(true);
    setError("");
    try {
      await submit(response.trim());
      setEditing(false);
    } catch (error) { setError(message(error)); }
    finally { setBusy(false); }
  }

  return <View style={{gap: 6, marginVertical: 8}}>
    <Text style={{color: theme.muted}}>{post.submission_mode === "offline" ? "In class" : "Online"} · {homeworkStatus(submission)}</Text>
    {submission?.marks != null && <Text style={{color: theme.ink}}>{submission.marks} / {post.maximum_marks}</Text>}
    {!!submission?.grade && <Text style={{color: theme.ink}}>Grade {submission.grade}</Text>}
    {!!submission?.feedback && <Text style={{color: theme.ink}}>{submission.feedback}</Text>}
    {!!submission?.file_name && <Text style={{color: theme.muted}}>Attachment uploaded · {submission.file_name}</Text>}
    {!!submit && !submission?.reviewed_at && (editing ? <>
      {!!error && <Text accessibilityRole="alert" style={{color: theme.ink}}>{error}</Text>}
      <TextInput accessibilityLabel="Homework response" multiline maxLength={5000} value={response} onChangeText={setResponse}
        placeholder="Enter your response" placeholderTextColor={theme.muted} editable={!busy}
        style={{color: theme.ink, borderColor: theme.border, borderWidth: 1, padding: 10, minHeight: 72, borderRadius: 10}}/>
      <Pressable accessibilityRole="button" disabled={busy || !response.trim()} onPress={() => void save()}
        style={[styles.button, {opacity: busy || !response.trim() ? 0.55 : 1}]}>
        <Text style={styles.buttonText}>{busy ? "Saving…" : "Save submission"}</Text>
      </Pressable>
      <Pressable accessibilityRole="button" disabled={busy} onPress={() => setEditing(false)} style={styles.button}>
        <Text style={styles.buttonText}>Cancel</Text>
      </Pressable>
    </> : <Pressable accessibilityRole="button" onPress={() => { setResponse(submission?.response ?? ""); setError(""); setEditing(true); }}
      style={styles.button}><Text style={styles.buttonText}>{submission ? "Update response" : "Submit response"}</Text></Pressable>)}
  </View>;
}

const styles = StyleSheet.create({
  noticeFilter: {minHeight: 44, borderWidth: 1, borderRadius: 10, paddingHorizontal: 10, paddingVertical: 8, justifyContent: "center"},
  noticeChoices: {flexDirection: "row", flexWrap: "wrap", gap: 6},
  card: {borderWidth: 1, borderRadius: 19, padding: 13, gap: 10},
  title: {fontSize: 22, fontWeight: "800"},
  heading: {marginTop: 8, fontSize: 16, fontWeight: "800"},
  button: {minHeight: 44, backgroundColor: "#294fa3", borderRadius: 10, padding: 10, justifyContent: "center"},
  selected: {backgroundColor: "#166d62"},
  buttonText: {color: "#fff", fontWeight: "700", textAlign: "center"},
});
