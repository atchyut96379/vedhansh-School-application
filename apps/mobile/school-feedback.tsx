import {useEffect, useMemo, useState} from "react";
import {useAndroidBack} from "./android-back";
import {ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View} from "react-native";
import {type SchoolFeedback, type SchoolFeedbackInput, createClient, schoolFeedbackKinds} from "@vedhansh/api-client";

type Theme = {ink: string; muted: string; border: string};
const message = (error: unknown) => error instanceof Error ? error.message : "Please try again.";

export function MobileFeedback({base, token, theme}: {base: string; token: string; theme: Theme}) {
  const api = useMemo(() => createClient(base, token), [base, token]);
  const [items, setItems] = useState<SchoolFeedback[]>();
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState("");
  const [kind, setKind] = useState<SchoolFeedbackInput["kind"]>("Suggestion");
  const [subject, setSubject] = useState("");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  useAndroidBack(open || !!active, () => {
    if (open) setOpen(false);
    else setActive("");
  });
  useEffect(() => {
    let mounted = true;
    api.schoolFeedback().then(rows => { if (mounted) setItems(rows); })
      .catch(error => { if (mounted) setError(message(error)); });
    return () => { mounted = false; };
  }, [api]);

  async function send() {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const item = await api.createSchoolFeedback({kind, subject: subject.trim(), message: text.trim()});
      setItems(current => [item, ...(current ?? [])]);
      setOpen(false);
      setActive(item.id);
      setSubject("");
      setText("");
      setKind("Suggestion");
      setNotice("Your feedback was sent to the school.");
    } catch (error) { setError(message(error)); }
    finally { setBusy(false); }
  }

  const input = [styles.input, {color: theme.ink, borderColor: theme.border}];
  return <View style={styles.panel}>
    <Text accessibilityRole="header" style={[styles.heading, {color: theme.ink}]}>Help Us Improve</Text>
    {!!error && <Text accessibilityRole="alert" style={{color: theme.ink}}>{error}</Text>}
    {!!notice && <Text accessibilityLiveRegion="polite" style={{color: theme.ink}}>{notice}</Text>}
    <Pressable accessibilityRole="button" accessibilityState={{expanded: open}} disabled={busy || !items}
      onPress={() => setOpen(!open)} style={styles.button}>
      <Text style={styles.buttonText}>{open ? "Close form" : "Send feedback"}</Text>
    </Pressable>
    {open && <View style={styles.panel}>
      <Text style={{color: theme.ink}}>Type</Text>
      <View style={styles.options}>{schoolFeedbackKinds.map(item => <Pressable key={item} accessibilityRole="button"
        accessibilityState={{selected: item === kind}} onPress={() => setKind(item)}
        style={[styles.button, item === kind && styles.selected]}><Text style={styles.buttonText}>{item}</Text></Pressable>)}</View>
      <Text style={{color: theme.ink}}>Subject</Text>
      <TextInput accessibilityLabel="Feedback subject" value={subject} onChangeText={setSubject} maxLength={160} style={input}/>
      <Text style={{color: theme.ink}}>Your message</Text>
      <TextInput accessibilityLabel="Your feedback message" value={text} onChangeText={setText} maxLength={5000}
        multiline style={input}/>
      <Pressable accessibilityRole="button" disabled={busy || !subject.trim() || !text.trim()} onPress={() => void send()}
        style={styles.button}><Text style={styles.buttonText}>{busy ? "Sending…" : "Submit feedback"}</Text></Pressable>
    </View>}
    {!items && !error && <ActivityIndicator accessibilityLabel="Loading feedback"/>}
    {items?.length === 0 && <Text style={{color: theme.muted}}>No feedback submitted yet.</Text>}
    {items?.map(item => <View key={item.id} style={[styles.input, {borderColor: theme.border}]}>
      <Pressable accessibilityRole="button" accessibilityState={{expanded: active === item.id}}
        onPress={() => setActive(active === item.id ? "" : item.id)}>
        <Text style={{color: theme.ink, fontWeight: "700"}}>{item.subject}</Text>
        <Text style={{color: theme.muted}}>{item.kind} · {item.reviewed_at ? "Reviewed" : "Awaiting review"}</Text>
      </Pressable>
      {active === item.id && <Text style={{color: theme.ink}}>{item.message}</Text>}
    </View>)}
  </View>;
}

const styles = StyleSheet.create({
  panel: {gap: 8},
  heading: {fontSize: 16, fontWeight: "800"},
  options: {flexDirection: "row", flexWrap: "wrap", gap: 6},
  input: {borderWidth: 1, borderRadius: 10, padding: 10, minHeight: 44},
  button: {backgroundColor: "#294fa3", borderRadius: 10, padding: 10, minHeight: 44, justifyContent: "center"},
  selected: {backgroundColor: "#166d62"},
  buttonText: {color: "#fff", fontWeight: "700", textAlign: "center"},
});
