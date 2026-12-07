import {useEffect, useMemo, useState} from "react";
import {useAndroidBack} from "./android-back";
import {ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View} from "react-native";
import {attendanceLabels, type EmployeeAttendanceRow, type EmployeeLeave, type StudentLeave, type StudentLeaveInput, createClient, leaveDecisionLabels, leaveKinds} from "@vedhansh/api-client";

import {pickSchoolDocument} from "./pick-school-document";
import {PortalAttachment} from "./portal-attachment";

type Theme = {ink: string; muted: string; border: string};
const datePattern = /^\d{4}-\d{2}-\d{2}$/;

export function MobileStudentLeave({base, token, student, guardian = false, employee = false, theme}: {
  base: string; token: string; student?: string; guardian?: boolean; employee?: boolean; theme: Theme;
}) {
  const api = useMemo(() => createClient(base, token), [base, token]);
  const [rows, setRows] = useState<(StudentLeave | EmployeeLeave)[]>();
  const [open, setOpen] = useState(false);
  useAndroidBack(open, () => setOpen(false));
  const [kind, setKind] = useState<StudentLeaveInput["kind"]>("Sick");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [reason, setReason] = useState("");
  const [attachment, setAttachment] = useState<{attachment_name: string; attachment_data: string}>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    (employee ? api.employeeLeave() : api.studentLeave(student)).then(items => { if (active) setRows(items); })
      .catch(error => { if (active) setError(error instanceof Error ? error.message : "Could not load leave requests."); });
    return () => { active = false; };
  }, [api, student, employee]);

  async function run(task: () => Promise<void>, refresh = true) {
    setBusy(true);
    setError("");
    try {
      await task();
      if (refresh) setRows(await (employee ? api.employeeLeave() : api.studentLeave(student)));
    } catch (error) { setError(error instanceof Error ? error.message : "Could not save the leave request."); }
    finally { setBusy(false); }
  }

  const unread = rows?.filter(row => row.unread_decision != null).length ?? 0;
  const inputStyle = [styles.input, {color: theme.ink, borderColor: theme.border}];
  return <View style={styles.panel}>
    <Text accessibilityRole="header" style={[styles.heading, {color: theme.ink}]}>{employee ? "Employee leave" : "Student leave"}</Text>
    {unread > 0 && <Text accessibilityLiveRegion="polite" style={{color: theme.ink}}>
      {unread} new leave {unread === 1 ? "decision" : "decisions"}
    </Text>}
    {!!error && <Text accessibilityRole="alert" style={{color: theme.ink}}>{error}</Text>}
    {!rows && !error && <ActivityIndicator accessibilityLabel="Loading leave requests"/>}
    {(guardian || employee) && <Pressable accessibilityRole="button" accessibilityState={{expanded: open}} disabled={busy}
      style={styles.button} onPress={() => setOpen(!open)}>
      <Text style={styles.buttonText}>{open ? "Close form" : "Request leave"}</Text>
    </Pressable>}
    {open && <View style={styles.panel}>
      <Text style={{color: theme.ink}}>Leave type</Text>
      <View style={styles.choices}>{leaveKinds.map(item => <Pressable key={item} accessibilityRole="button"
        accessibilityState={{selected: item === kind}} onPress={() => setKind(item)}
        style={[styles.button, item === kind && styles.selected]}><Text style={styles.buttonText}>{item}</Text></Pressable>)}</View>
      <TextInput accessibilityLabel="Start date (YYYY-MM-DD)" placeholder="Start date (YYYY-MM-DD)" placeholderTextColor={theme.muted}
        style={inputStyle} value={start} onChangeText={setStart} maxLength={10}/>
      <TextInput accessibilityLabel="End date (YYYY-MM-DD)" placeholder="End date (YYYY-MM-DD)" placeholderTextColor={theme.muted}
        style={inputStyle} value={end} onChangeText={setEnd} maxLength={10}/>
      <TextInput accessibilityLabel="Reason" placeholder="Reason" placeholderTextColor={theme.muted}
        style={inputStyle} value={reason} onChangeText={setReason} multiline maxLength={2000}/>
      <Text style={{color: theme.muted}}>{attachment?.attachment_name ?? "Optional supporting document · up to 2 MB"}</Text>
      <View style={styles.choices}>
        <Pressable accessibilityRole="button" style={styles.button} disabled={busy} onPress={() => void run(async () => {
          const document = await pickSchoolDocument();
          if (document) setAttachment(document);
        }, false)}><Text style={styles.buttonText}>{attachment ? "Replace attachment" : "Add attachment"}</Text></Pressable>
        {attachment && <Pressable accessibilityRole="button" style={styles.button} disabled={busy} onPress={() => setAttachment(undefined)}>
          <Text style={styles.buttonText}>Remove attachment</Text></Pressable>}
      </View>
      <Pressable accessibilityRole="button" style={styles.button}
        disabled={busy || !datePattern.test(start) || !datePattern.test(end) || !reason.trim()}
        onPress={() => void run(async () => {
          const details = {kind, starts_on: start, ends_on: end, reason: reason.trim()};
          if (employee) await api.requestEmployeeLeave({...details, ...attachment});
          else if (student) await api.requestLeave({student_id: student, ...details, ...attachment});
          setOpen(false); setStart(""); setEnd(""); setReason(""); setAttachment(undefined);
        })}><Text style={styles.buttonText}>Submit request</Text></Pressable>
    </View>}
    {rows?.length === 0 && <Text style={{color: theme.muted}}>No leave requests yet.</Text>}
    {rows?.map(item => <View key={item.id} style={styles.panel}>
      <Text style={{color: theme.ink, fontWeight: "700"}}>{"employee_name" in item ? item.employee_name + " · " : ""}{item.kind} · {item.status}</Text>
      <Text style={{color: theme.muted}}>{item.starts_on} – {item.ends_on}</Text>
      <Text style={{color: theme.ink}}>{item.reason}</Text>
      {item.attachment_name && <PortalAttachment name={item.attachment_name} id={item.id} base={base} token={token} theme={theme}
        path={"/" + (employee ? "employee" : "student") + "-leave-attachment?" + new URLSearchParams({leave_id: item.id})}/>}
      {item.unread_decision && <Text style={{color: theme.ink, fontWeight: "700"}}>
        New · {leaveDecisionLabels[item.unread_decision]}
      </Text>}
      {item.unread_decision_version != null && <Pressable accessibilityRole="button" style={styles.button} disabled={busy}
        onPress={() => {
          const version = item.unread_decision_version;
          if (version !== null) void run(() => api.markLeaveDecisionRead(item.id, version, employee));
        }}><Text style={styles.buttonText}>Mark decision as read</Text></Pressable>}
      {!!item.decision_note && <Text style={{color: theme.muted}}>{item.decision_note}</Text>}
      {(guardian || ("own_request" in item && item.own_request)) && ["Pending", "Approved"].includes(item.status) && <Pressable accessibilityRole="button"
        style={styles.button} disabled={busy} onPress={() => void run(() => employee ? api.decideEmployeeLeave(item.id, "cancel") : api.decideLeave(item.id, "cancel"))}>
        <Text style={styles.buttonText}>{item.status === "Approved" ? "Request cancellation" : "Cancel request"}</Text></Pressable>}
    </View>)}
  </View>;
}

export function MobileEmployeeAttendance({base, token, theme}: {base: string; token: string; theme: Theme}) {
  const api = useMemo(() => createClient(base, token), [base, token]);
  const [day, setDay] = useState(() => new Date().toLocaleDateString("sv-SE"));
  const [rows, setRows] = useState<EmployeeAttendanceRow[]>();
  const [error, setError] = useState("");
  useEffect(() => {
    if (!datePattern.test(day)) return;
    let active = true;
    api.employeeAttendance(day).then(items => { if (active) setRows(items); })
      .catch(error => { if (active) setError(error instanceof Error ? error.message : "Could not load attendance."); });
    return () => { active = false; };
  }, [api, day]);
  return <View style={styles.panel}>
    <Text accessibilityRole="header" style={[styles.heading, {color: theme.ink}]}>Employee attendance</Text>
    <TextInput accessibilityLabel="Attendance date (YYYY-MM-DD)" value={day} maxLength={10}
      onChangeText={value => { setDay(value); setRows(undefined); setError(""); }}
      style={[styles.input, {color: theme.ink, borderColor: theme.border}]}/>
    {datePattern.test(day) && !rows && !error && <ActivityIndicator accessibilityLabel="Loading employee attendance"/>}
    {!!error && <Text accessibilityRole="alert" style={{color: theme.ink}}>{error}</Text>}
    {rows?.map(item => <Text key={item.id} style={{color: theme.ink}}>
      {item.name} · {item.status ? attendanceLabels[item.status] : "Unmarked"}{item.approved_leave ? " · Approved leave request" : ""}
    </Text>)}
  </View>;
}

const styles = StyleSheet.create({
  panel: {gap: 8},
  heading: {fontSize: 16, fontWeight: "800"},
  choices: {flexDirection: "row", flexWrap: "wrap", gap: 6},
  input: {borderWidth: 1, borderRadius: 10, padding: 10, minHeight: 44},
  button: {backgroundColor: "#294fa3", borderRadius: 10, padding: 10, minHeight: 44, justifyContent: "center"},
  selected: {backgroundColor: "#166d62"},
  buttonText: {color: "#fff", fontWeight: "700", textAlign: "center"},
});
