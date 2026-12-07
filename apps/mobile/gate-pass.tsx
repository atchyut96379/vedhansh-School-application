import {useEffect, useMemo, useState} from "react";
import {useAndroidBack} from "./android-back";
import {ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View} from "react-native";
import {type GatePass, type GatePassInput, createClient, gatePassTypes, gateTime} from "@vedhansh/api-client";

type Theme = {ink: string; muted: string; border: string};
const datePattern = /^\d{4}-\d{2}-\d{2}$/;
const groups = {
  approved: (item: GatePass) => item.status === "Approved",
  pending: (item: GatePass) => item.status === "Pending",
  history: (item: GatePass) => !["Pending", "Approved"].includes(item.status),
} as const;

export function MobileGatePass({base, token, theme, student, admin = false}: {
  base: string; token: string; theme: Theme; student?: string; admin?: boolean;
}) {
  const api = useMemo(() => createClient(base, token), [base, token]);
  const [rows, setRows] = useState<GatePass[]>();
  const [tab, setTab] = useState<keyof typeof groups>(admin ? "pending" : "approved");
  const [open, setOpen] = useState(false);
  useAndroidBack(open, () => setOpen(false));
  const [kind, setKind] = useState<GatePassInput["request_type"]>("Pickup");
  const [person, setPerson] = useState("");
  const [relationship, setRelationship] = useState("");
  const [contact, setContact] = useState("");
  const [day, setDay] = useState("");
  const [clock, setClock] = useState("");
  const [reason, setReason] = useState("");
  const [codes, setCodes] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const inputStyle = [styles.input, {color: theme.ink, borderColor: theme.border}];

  useEffect(() => {
    let active = true;
    api.gatePasses(admin ? undefined : student).then(items => { if (active) setRows(items); })
      .catch(failure => { if (active) setError(failure instanceof Error ? failure.message : "Could not load gate passes."); });
    return () => { active = false; };
  }, [api, admin, student]);

  async function run(task: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await task();
      setRows(await api.gatePasses(admin ? undefined : student));
    } catch (failure) { setError(failure instanceof Error ? failure.message : "Could not update the gate pass."); }
    finally { setBusy(false); }
  }

  const visible = rows?.filter(groups[tab]);
  const ready = datePattern.test(day) && /^\d{2}:\d{2}$/.test(clock) && person.trim() && relationship.trim()
    && /^[0-9+ ]{6,32}$/.test(contact) && reason.trim();
  return <View style={styles.panel}>
    <Text accessibilityRole="header" style={[styles.heading, {color: theme.ink}]}>{admin ? "Gate passes" : "Student pickup"}</Text>
    <Text style={{color: theme.muted}}>Staff still confirm the adult’s identity. The code alone does not release a student.</Text>
    {!!error && <Text accessibilityRole="alert" style={{color: theme.ink}}>{error}</Text>}
    {!rows && !error && <ActivityIndicator accessibilityLabel="Loading gate passes"/>}
    {!admin && <Pressable accessibilityRole="button" accessibilityState={{expanded: open}} disabled={busy || !student}
      style={styles.button} onPress={() => setOpen(!open)}>
      <Text style={styles.buttonText}>{open ? "Close form" : "Request pickup"}</Text>
    </Pressable>}
    {open && <View style={styles.panel}>
      <View style={styles.choices}>{gatePassTypes.map(item => <Pressable key={item} accessibilityRole="button"
        accessibilityState={{selected: item === kind}} onPress={() => setKind(item)}
        style={[styles.button, item === kind && styles.selected]}><Text style={styles.buttonText}>{item}</Text></Pressable>)}</View>
      <TextInput accessibilityLabel="Pickup person" placeholder="Pickup person" placeholderTextColor={theme.muted} style={inputStyle} value={person} onChangeText={setPerson} maxLength={160}/>
      <TextInput accessibilityLabel="Relationship" placeholder="Relationship" placeholderTextColor={theme.muted} style={inputStyle} value={relationship} onChangeText={setRelationship} maxLength={80}/>
      <TextInput accessibilityLabel="Contact number" placeholder="Contact number" placeholderTextColor={theme.muted} style={inputStyle} value={contact} onChangeText={setContact} keyboardType="phone-pad" maxLength={32}/>
      <TextInput accessibilityLabel="Pickup date (YYYY-MM-DD)" placeholder="Pickup date (YYYY-MM-DD)" placeholderTextColor={theme.muted} style={inputStyle} value={day} onChangeText={setDay} maxLength={10}/>
      <TextInput accessibilityLabel="Pickup time (HH:MM)" placeholder="Pickup time (HH:MM)" placeholderTextColor={theme.muted} style={inputStyle} value={clock} onChangeText={setClock} maxLength={5}/>
      <TextInput accessibilityLabel="Reason" placeholder="Reason" placeholderTextColor={theme.muted} style={inputStyle} value={reason} onChangeText={setReason} multiline maxLength={2000}/>
      <Pressable accessibilityRole="button" style={styles.button} disabled={busy || !ready || !student} onPress={() => void run(async () => {
        const [hour, minute] = clock.split(":").map(Number);
        await api.requestGatePass({
          student_id: student ?? "", request_type: kind, person_name: person.trim(), relationship: relationship.trim(),
          contact: contact.trim(), pickup_on: day, pickup_minute: hour * 60 + minute, reason: reason.trim(),
        });
        setOpen(false);
        setTab("pending");
      })}><Text style={styles.buttonText}>Submit request</Text></Pressable>
    </View>}
    <View style={styles.choices}>
      {([["approved", "Pre-approved"], ["pending", "Pending"], ["history", "History"]] as const).map(([value, label]) =>
        <Pressable key={value} accessibilityRole="button" accessibilityState={{selected: tab === value}}
          onPress={() => setTab(value)} style={[styles.button, tab === value && styles.selected]}>
          <Text style={styles.buttonText}>{label}</Text>
        </Pressable>)}
    </View>
    {visible?.length === 0 && <Text style={{color: theme.muted}}>Nothing in this list.</Text>}
    {visible?.map(item => <View key={item.id} style={{gap: 4}}>
      <Text style={{color: theme.ink, fontWeight: "700"}}>{item.student_name} · {item.status}</Text>
      <Text style={{color: theme.muted}}>{item.request_type} · {item.person_name} · {item.relationship}</Text>
      <Text style={{color: theme.ink}}>{item.pickup_on} · {gateTime(item.pickup_minute)}</Text>
      {!!item.otp && <Text accessibilityLabel={"Pickup code " + item.otp} style={{color: theme.ink, fontWeight: "800"}}>Pickup code {item.otp}</Text>}
      {!!item.decision_note && <Text style={{color: theme.muted}}>{item.decision_note}</Text>}
      {admin && item.status === "Pending" && <View style={styles.choices}>
        <Pressable accessibilityRole="button" style={styles.button} disabled={busy} onPress={() => void run(() => api.updateGatePass(item.id, "approve"))}>
          <Text style={styles.buttonText}>Approve</Text></Pressable>
        <Pressable accessibilityRole="button" style={styles.button} disabled={busy} onPress={() => void run(() => api.updateGatePass(item.id, "reject", "Not approved"))}>
          <Text style={styles.buttonText}>Reject</Text></Pressable>
      </View>}
      {admin && item.status === "Approved" && <View style={styles.panel}>
        <TextInput accessibilityLabel={"Pickup code for " + item.student_name} placeholder="Six-digit code" placeholderTextColor={theme.muted}
          style={inputStyle} keyboardType="number-pad" maxLength={6} value={codes[item.id] ?? ""}
          onChangeText={value => setCodes(current => ({...current, [item.id]: value.replace(/\D/g, "")}))}/>
        <Pressable accessibilityRole="button" style={styles.button} disabled={busy || (codes[item.id] ?? "").length !== 6}
          onPress={() => void run(() => api.updateGatePass(item.id, "complete", "Student handed over after identity check", codes[item.id]))}>
          <Text style={styles.buttonText}>Confirm handover</Text></Pressable>
      </View>}
      {!admin && ["Pending", "Approved"].includes(item.status) && <Pressable accessibilityRole="button" style={styles.button}
        disabled={busy} onPress={() => void run(() => api.updateGatePass(item.id, "cancel"))}>
        <Text style={styles.buttonText}>Cancel request</Text></Pressable>}
    </View>)}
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
