import {useEffect, useMemo, useState} from "react";
import {Pressable, StyleSheet, Text, TextInput, View} from "react-native";
import {createClient, gateTime} from "@vedhansh/api-client";

type Theme = {ink: string; muted: string; border: string};

export function MobileFamilyModules({base, token, theme, student, focus}: {base: string; token: string; theme: Theme; student: string; focus?: "other" | "transport" | "library" | "health" | "wall"}) {
  const api = useMemo(() => createClient(base, token), [base, token]);
  const [transport, setTransport] = useState<Awaited<ReturnType<typeof api.studentTransport>>>();
  const [library, setLibrary] = useState<Awaited<ReturnType<typeof api.library>>>();
  const [health, setHealth] = useState<Awaited<ReturnType<typeof api.health>>>();
  const [payments, setPayments] = useState<Awaited<ReturnType<typeof api.otherPayments>>>();
  const [notices, setNotices] = useState<Awaited<ReturnType<typeof api.notifications>>>();
  const [contacts, setContacts] = useState<Awaited<ReturnType<typeof api.wallContacts>>>();
  const [teacher, setTeacher] = useState("");
  const [messages, setMessages] = useState<Awaited<ReturnType<typeof api.wallMessages>>>([]);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    Promise.all([api.studentTransport(student), api.library(student), api.health(student), api.otherPayments(student), api.notifications(), api.wallContacts(student)])
      .then(([ride, shelf, record, payable, inbox, people]) => {
        if (!active) return;
        setTransport(ride); setLibrary(shelf); setHealth(record); setPayments(payable); setNotices(inbox); setContacts(people);
        setTeacher(people[0]?.id ?? "");
      }).catch(failure => { if (active) setError(failure instanceof Error ? failure.message : "Could not load school services."); });
    return () => { active = false; };
  }, [api, student]);

  useEffect(() => {
    if (!teacher) return;
    let active = true;
    api.wallMessages(student, teacher).then(rows => { if (active) setMessages(rows); }).catch(() => {});
    return () => { active = false; };
  }, [api, student, teacher]);

  const show = (name: NonNullable<typeof focus>) => !focus || focus === name;
  return <View style={styles.panel}>
    {!!error && <Text accessibilityRole="alert" style={{color: theme.ink}}>{error}</Text>}
    {show("transport") && <>
    <Text accessibilityRole="header" style={[styles.heading, {color: theme.ink}]}>Transport</Text>
    <Text style={{color: theme.muted}}>{transport?.transport_type ? transport.transport_type + (transport.stop ? " · " + transport.stop.name + " · " + gateTime(transport.stop.pickup_minute) : "") : "No transport assignment yet."}</Text>
    {transport?.vehicle && <Text style={{color: theme.ink}}>Bus {transport.vehicle.number} · {transport.vehicle.driver_name}</Text>}
    {transport?.vehicle?.location && <Text style={{color: theme.ink}}>Last point {transport.vehicle.location.latitude}, {transport.vehicle.location.longitude}</Text>}
    </>}
    {show("library") && <>
    <Text accessibilityRole="header" style={[styles.heading, {color: theme.ink}]}>Library</Text>
    {library?.loans.filter(item => !item.returned_on).map(item => <Text key={item.id} style={{color: theme.ink}}>{item.title} · due {item.due_on}</Text>)}
    {library?.books.slice(0, 5).map(item => <Text key={item.id} style={{color: theme.muted}}>{item.title} · {item.available} available</Text>)}
    {!library?.books.length && !library?.loans.length && <Text style={{color: theme.muted}}>No books in the library yet.</Text>}
    </>}
    {show("health") && <>
    <Text accessibilityRole="header" style={[styles.heading, {color: theme.ink}]}>Health</Text>
    <Text style={{color: theme.ink}}>Allergies: {health?.allergies || "None recorded"}</Text>
    </>}
    {show("other") && <>
    <Text accessibilityRole="header" style={[styles.heading, {color: theme.ink}]}>Other payments</Text>
    {!payments?.length && <Text style={{color: theme.muted}}>No payable items.</Text>}
    {payments?.map(item => <Text key={item.id} style={{color: theme.ink}}>{item.title} · ₹{item.total}{item.receipt_number ? " · " + item.receipt_number : ""}</Text>)}
    </>}
    {!focus && <>
    <Text accessibilityRole="header" style={[styles.heading, {color: theme.ink}]}>Notifications</Text>
    {notices?.map(item => <Text key={item.id} style={{color: item.read ? theme.muted : theme.ink}}>{item.title} · {item.body}</Text>)}
    <Pressable accessibilityRole="button" style={styles.button} onPress={() => void api.readNotifications().then(() => api.notifications()).then(setNotices)}>
      <Text style={styles.buttonText}>Mark all as read</Text>
    </Pressable>
    </>}
    {show("wall") && <>
    <Text accessibilityRole="header" style={[styles.heading, {color: theme.ink}]}>Student wall</Text>
    {contacts?.map(item => <Pressable key={item.id} accessibilityRole="button" onPress={() => setTeacher(item.id)} style={[styles.button, teacher === item.id && styles.selected]}>
      <Text style={styles.buttonText}>{item.name} · {item.subject}</Text>
    </Pressable>)}
    {messages.map(item => <Text key={item.id} style={{color: theme.ink}}>{item.own ? "You" : "School"}: {item.body}</Text>)}
    {teacher && <>
      <TextInput accessibilityLabel="Message" value={draft} onChangeText={setDraft} placeholder="Message the teacher" placeholderTextColor={theme.muted} style={[styles.input, {color: theme.ink, borderColor: theme.border}]}/>
      <Pressable accessibilityRole="button" style={styles.button} disabled={!draft.trim()} onPress={() => void api.sendWallMessage({student_id: student, teacher_id: teacher, body: draft.trim()}).then(async () => { setDraft(""); setMessages(await api.wallMessages(student, teacher)); })}>
        <Text style={styles.buttonText}>Send</Text>
      </Pressable>
    </>}
    </>}
  </View>;
}

const styles = StyleSheet.create({
  panel: {gap: 8},
  heading: {fontSize: 16, fontWeight: "800", marginTop: 8},
  input: {borderWidth: 1, borderRadius: 10, padding: 10, minHeight: 44},
  button: {backgroundColor: "#294fa3", borderRadius: 10, padding: 10, minHeight: 44, justifyContent: "center"},
  selected: {backgroundColor: "#166d62"},
  buttonText: {color: "#fff", fontWeight: "700", textAlign: "center"},
});
