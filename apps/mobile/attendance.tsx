import {useEffect, useMemo, useState} from "react";
import {useAndroidBack} from "./android-back";
import {ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View} from "react-native";
import {
  attendanceLabels, type AttendancePeriod, type AttendanceRow, type AttendanceSection, type AttendanceStatus,
  createClient, lessonTime, localDate, sectionLabel,
} from "@vedhansh/api-client";

type Theme = {ink: string; muted: string; panel: string; border: string};
const failureText = (failure: unknown) => failure instanceof Error ? failure.message : "The request failed.";

export function MobileAttendance({base, token, theme, admin}: {base: string; token: string; theme: Theme; admin: boolean}) {
  const api = useMemo(() => createClient(base, token), [base, token]);
  const [sections, setSections] = useState<AttendanceSection[]>();
  const [selected, setSelected] = useState<AttendanceSection>();
  useAndroidBack(!!selected, () => setSelected(undefined));
  const [day, setDay] = useState(localDate);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api.attendanceSections().then(items => { if (active) setSections(items); })
      .catch(failure => { if (active) setError(failureText(failure)); });
    return () => { active = false; };
  }, [api]);

  function moveDate(days: number) {
    const date = new Date(day + "T00:00:00Z");
    date.setUTCDate(date.getUTCDate() + days);
    setDay(date.toISOString().slice(0, 10));
  }

  return <View style={[styles.card, {backgroundColor: theme.panel, borderColor: theme.border}]}>
    <Text accessibilityRole="header" style={[styles.title, {color: theme.ink}]}>Attendance</Text>
    {!!error && <Text accessibilityRole="alert" style={{color: theme.ink}}>{error}</Text>}
    {!sections && !error && <ActivityIndicator accessibilityLabel="Loading sections"/>}
    {sections?.length === 0 && <Text style={{color: theme.muted}}>No sections available.</Text>}
    {!selected && sections?.map(section => <Action key={section.id} label={sectionLabel(section)} onPress={() => setSelected(section)}/>)}
    {selected && <>
      <Text style={{color: theme.muted}}>{sectionLabel(selected)}</Text>
      <Action label="Change section" onPress={() => setSelected(undefined)}/>
      <View style={styles.dateRow}>
        <Action label="Previous day" onPress={() => moveDate(-1)}/>
        <Text style={{color: theme.ink, fontWeight: "700"}}>{day}</Text>
        <Action label="Next day" onPress={() => moveDate(1)}/>
      </View>
      <AttendanceDay key={selected.id + day} api={api} sectionId={selected.id} day={day} theme={theme} admin={admin}/>
    </>}
  </View>;
}

function Action({label, onPress, disabled, selected}: {
  label: string; onPress: () => void; disabled?: boolean; selected?: boolean;
}) {
  return <Pressable accessibilityRole="button" accessibilityState={{disabled, selected}} disabled={disabled} onPress={onPress}
    style={[styles.action, selected && styles.selected, disabled && {opacity: .55}]}>
    <Text style={styles.actionText}>{label}</Text>
  </Pressable>;
}

type RosterProps = {api: ReturnType<typeof createClient>; sectionId: string; day: string; theme: Theme; admin: boolean};

function AttendanceDay(props: RosterProps) {
  const {api, sectionId, day, theme} = props;
  const [periods, setPeriods] = useState<AttendancePeriod[]>([]);
  const [period, setPeriod] = useState<AttendancePeriod>();
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api.attendancePeriods(sectionId, day).then(items => { if (active) setPeriods(items); })
      .catch(failure => { if (active) setError(failureText(failure)); });
    return () => { active = false; };
  }, [api, sectionId, day]);
  return <>
    {!!error && <Text accessibilityRole="alert" style={{color: theme.ink}}>{error}</Text>}
    {!!periods.length && <View style={styles.choices}>
      <Action label="Daily attendance" selected={!period} onPress={() => setPeriod(undefined)}/>
      {periods.map(item => <Action key={item.id} selected={period?.id === item.id}
        label={item.subject + " · " + lessonTime(item.start_minute) + (item.archived ? " · Archived" : "")}
        onPress={() => setPeriod(item)}/>)}
    </View>}
    <Roster key={period?.id ?? "daily"} {...props} period={period}/>
  </>;
}

function Roster({api, sectionId, day, theme, admin, period}: RosterProps & {period?: AttendancePeriod}) {
  const [rows, setRows] = useState<AttendanceRow[]>();
  const [changes, setChanges] = useState<Record<string, AttendanceStatus>>({});
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState("");
  const [correcting, setCorrecting] = useState("");
  useAndroidBack(!!correcting, () => { setCorrecting(""); setProposed(undefined); setReason(""); });
  const [proposed, setProposed] = useState<AttendanceStatus>();
  const [reason, setReason] = useState("");

  useEffect(() => {
    let active = true;
    api.attendance(sectionId, day, period?.id).then(items => { if (active) setRows(items); })
      .catch(failure => { if (active) setFeedback(failureText(failure)); });
    return () => { active = false; };
  }, [api, sectionId, day, period?.id]);

  async function save() {
    setBusy(true);
    setFeedback("");
    try {
      await api.markAttendance(sectionId, day, changes, period?.id);
      setRows(items => items?.map(row => ({...row, status: changes[row.id] ?? row.status, approved_leave: !changes[row.id] && row.approved_leave})));
      setChanges({});
      setFeedback("Attendance saved.");
    } catch (failure) {
      setFeedback(failureText(failure));
    } finally { setBusy(false); }
  }

  function openCorrection(id: string) {
    setCorrecting(correcting === id ? "" : id);
    setProposed(undefined);
    setReason("");
  }

  async function requestCorrection(row: AttendanceRow) {
    if (!row.status || !proposed || !reason.trim()) return;
    setBusy(true);
    setFeedback("");
    try {
      await api.requestAttendanceCorrection({section_id: sectionId, student_id: row.id, day, lesson_id: period?.id,
        expected_status: row.status, proposed_status: proposed, reason});
      setCorrecting("");
      setFeedback("Correction sent for approval.");
    } catch (failure) { setFeedback(failureText(failure)); }
    finally { setBusy(false); }
  }

  return <>
    {period?.archived && <Text style={{color: theme.muted}}>Archived attendance is read-only.</Text>}
    {!rows && !feedback && <ActivityIndicator accessibilityLabel="Loading attendance roster"/>}
    {rows?.length === 0 && <Text style={{color: theme.muted}}>No students are enrolled in this section.</Text>}
    {rows?.map(row => <View key={row.id} style={[styles.student, {borderColor: theme.border}]}>
      <Text style={{color: theme.ink, fontWeight: "700"}}>{row.name}</Text>
      <Text style={{color: theme.muted}}>{row.admission_number}</Text>
      {period?.archived || (!admin && row.status && !row.approved_leave) ?
        <Text style={{color: theme.ink}}>{row.status ? attendanceLabels[row.status] : "Unmarked"}</Text> :
        <View style={styles.choices}>{(Object.keys(attendanceLabels) as AttendanceStatus[]).map(status =>
        <Action key={status} label={attendanceLabels[status]} selected={(changes[row.id] ?? row.status) === status}
          disabled={busy} onPress={() => setChanges(previous => {
            const next = {...previous};
            if (row.status === status) delete next[row.id];
            else next[row.id] = status;
            return next;
          })}/>
      )}</View>
      }
      {row.approved_leave && changes[row.id] == null && <Text style={{color: theme.muted}}>Approved leave request</Text>}
      {!admin && !period?.archived && row.status && !row.approved_leave && <Action label={correcting === row.id ? "Close correction" : "Request correction"}
        onPress={() => openCorrection(row.id)} disabled={busy}/>}
      {correcting === row.id && row.status && !row.approved_leave && !admin && !period?.archived && <>
        <View style={styles.choices}>{(Object.keys(attendanceLabels) as AttendanceStatus[]).filter(status => status !== row.status)
          .map(status => <Action key={status} label={attendanceLabels[status]} selected={proposed === status} disabled={busy}
            onPress={() => setProposed(status)}/>)}</View>
        <TextInput value={reason} onChangeText={setReason} maxLength={1000} accessibilityLabel="Correction reason"
          placeholder="Reason for the change" placeholderTextColor={theme.muted} style={[styles.reason, {color: theme.ink, borderColor: theme.border}]}/>
        <Action label="Send for approval" disabled={busy || !proposed || !reason.trim()} onPress={() => void requestCorrection(row)}/>
      </>}
    </View>)}
    {!period?.archived && !!rows?.length && <Action label={busy ? "Saving…" : "Save attendance"} disabled={busy || !Object.keys(changes).length} onPress={() => void save()}/>}
    {!!feedback && <Text accessibilityLiveRegion="polite" style={{color: theme.ink}}>{feedback}</Text>}
  </>;
}

const styles = StyleSheet.create({
  card: {borderRadius: 19, padding: 13, borderWidth: 1, gap: 10},
  title: {fontSize: 22, fontWeight: "800"},
  action: {backgroundColor: "#294fa3", borderRadius: 10, paddingHorizontal: 10, minHeight: 44, justifyContent: "center"},
  selected: {backgroundColor: "#166d62"},
  actionText: {color: "#fff", fontWeight: "700", textAlign: "center"},
  dateRow: {flexDirection: "row", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between", gap: 8},
  choices: {flexDirection: "row", flexWrap: "wrap", gap: 6},
  student: {gap: 6, borderTopWidth: 1, paddingVertical: 8},
  reason: {borderWidth: 1, borderRadius: 10, padding: 10, fontSize: 16},
});
