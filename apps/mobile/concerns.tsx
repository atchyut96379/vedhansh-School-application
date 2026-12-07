import {pickSchoolDocument} from "./pick-school-document";
import {useEffect, useMemo, useState} from "react";
import {useAndroidBack} from "./android-back";
import {ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View} from "react-native";
import {type Concern, type ConcernDetail, type ConcernInput, concernCategories, concernNumber, concernPriorities, createClient}
  from "@vedhansh/api-client";

import {PortalAttachment} from "./portal-attachment";

type Theme = {ink: string; muted: string; border: string};
const label = (error: unknown) => error instanceof Error ? error.message : "Please try again.";

export function MobileConcerns({base, token, theme}: {base: string; token: string; theme: Theme}) {
  const api = useMemo(() => createClient(base, token), [base, token]);
  const [tickets, setTickets] = useState<Concern[]>();
  const [selected, setSelected] = useState<ConcernDetail>();
  const [open, setOpen] = useState(false);
  useAndroidBack(!!selected || open, () => {
    if (open) setOpen(false);
    else setSelected(undefined);
  });
  const [subject, setSubject] = useState("");
  const [attachment, setAttachment] = useState<{attachment_name: string; attachment_data: string}>();
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState<ConcernInput["category"]>("General concerns");
  const [priority, setPriority] = useState<ConcernInput["priority"]>("Normal");
  const [reply, setReply] = useState("");
  const [rating, setRating] = useState(0);
  const [ratingComment, setRatingComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api.concerns().then(rows => { if (active) setTickets(rows); })
      .catch(error => { if (active) setError(label(error)); });
    return () => { active = false; };
  }, [api]);

  async function run(task: () => Promise<void>) {
    setBusy(true);
    setError("");
    try { await task(); }
    catch (error) { setError(label(error)); }
    finally { setBusy(false); }
  }

  async function chooseAttachment() {
    const document = await pickSchoolDocument();
    if (document) setAttachment(document);
  }

  async function refresh(id: string) {
    const [rows, detail] = await Promise.all([api.concerns(), api.concern(id)]);
    setTickets(rows);
    setSelected(detail);
    setReply("");
    setRating(0);
    setRatingComment("");
  }

  const input = [styles.input, {color: theme.ink, borderColor: theme.border}];
  return <View style={styles.panel}>
    <Text accessibilityRole="header" style={[styles.heading, {color: theme.ink}]}>Raise a concern</Text>
    {!!error && <Text accessibilityRole="alert" style={{color: theme.ink}}>{error}</Text>}
    <Pressable accessibilityRole="button" disabled={busy} accessibilityState={{expanded: open}}
      onPress={() => setOpen(!open)} style={styles.button}><Text style={styles.buttonText}>{open ? "Close form" : "New concern"}</Text></Pressable>
    {open && <View style={styles.panel}>
      <Text style={{color: theme.ink}}>Subject</Text>
      <TextInput accessibilityLabel="Concern subject" value={subject} onChangeText={setSubject} maxLength={160} style={input}/>
      <Text style={{color: theme.ink}}>Category</Text>
      <View style={styles.options}>{concernCategories.map(item => <Pressable key={item} accessibilityRole="button"
        accessibilityState={{selected: category === item}} onPress={() => setCategory(item)}
        style={[styles.button, category === item && styles.selected]}><Text style={styles.buttonText}>{item}</Text></Pressable>)}</View>
      <Text style={{color: theme.ink}}>Priority</Text>
      <View style={styles.options}>{concernPriorities.map(item => <Pressable key={item} accessibilityRole="button"
        accessibilityState={{selected: priority === item}} onPress={() => setPriority(item)}
        style={[styles.button, priority === item && styles.selected]}><Text style={styles.buttonText}>{item}</Text></Pressable>)}</View>
      <Text style={{color: theme.ink}}>Description</Text>
      <TextInput accessibilityLabel="Concern description" value={description} onChangeText={setDescription} maxLength={5000} multiline style={input}/>
      <Text style={{color: theme.muted}}>{attachment ? attachment.attachment_name : "Optional attachment · PDF, DOCX, PNG or JPEG · up to 2 MB"}</Text>
      <View style={styles.options}>
        <Pressable accessibilityRole="button" disabled={busy} onPress={() => void run(chooseAttachment)} style={styles.button}>
          <Text style={styles.buttonText}>{attachment ? "Replace attachment" : "Add attachment"}</Text></Pressable>
        {attachment && <Pressable accessibilityRole="button" disabled={busy} onPress={() => setAttachment(undefined)} style={styles.button}>
          <Text style={styles.buttonText}>Remove attachment</Text></Pressable>}
      </View>
      <Pressable accessibilityRole="button" disabled={busy || !subject.trim() || !description.trim()}
        onPress={() => void run(async () => {
          const ticket = await api.createConcern({subject: subject.trim(), description: description.trim(), category, priority, ...attachment});
          setOpen(false);
          setSubject("");
          setDescription("");
          setAttachment(undefined);
          setCategory("General concerns");
          setPriority("Normal");
          await refresh(ticket.id);
        })} style={styles.button}><Text style={styles.buttonText}>Submit concern</Text></Pressable>
    </View>}
    {!tickets && !error && <ActivityIndicator accessibilityLabel="Loading concerns"/>}
    {tickets?.length === 0 && <Text style={{color: theme.muted}}>No concerns yet.</Text>}
    {tickets?.map(ticket => <Pressable key={ticket.id} accessibilityRole="button" disabled={busy}
      accessibilityState={{selected: selected?.id === ticket.id}}
      onPress={() => void run(async () => { setSelected(await api.concern(ticket.id)); setReply(""); setRating(0); setRatingComment(""); })}
      style={[styles.input, {borderColor: theme.border}]}>
      <Text style={{color: theme.ink, fontWeight: "700"}}>{concernNumber(ticket)} · {ticket.subject}</Text>
      <Text style={{color: theme.muted}}>{ticket.status} · {ticket.priority}{ticket.escalation_level > 0 ? " · Escalated" : ""}{ticket.department ? " · " + ticket.department : ""}</Text>
    </Pressable>)}
    {selected && <View style={styles.panel}>
      <Text accessibilityRole="header" style={[styles.heading, {color: theme.ink}]}>{concernNumber(selected)} · {selected.subject}</Text>
      <Text style={{color: theme.ink}}>{selected.description}</Text>
      {selected.attachment_name && <PortalAttachment name={selected.attachment_name} id={selected.id} base={base} token={token} theme={theme}
        path={"/concern-attachment?" + new URLSearchParams({ticket_id: selected.id})}/>}
      <Text accessibilityRole="header" style={[styles.heading, {color: theme.ink}]}>Ticket history</Text>
      {selected.history.length === 0 && <Text style={{color: theme.muted}}>No updates yet.</Text>}
      {selected.history.map(entry => <View key={entry.id} style={styles.panel}>
        <Text style={{color: theme.muted}}>{entry.rating == null
          ? [entry.escalated ? "Escalated" : entry.actor, entry.status, entry.department].filter(Boolean).join(" · ")
          : "Resolution rated " + entry.rating + " out of 5"}</Text>
        {!!entry.message && <Text style={{color: theme.ink}}>{entry.message}</Text>}
      </View>)}
      {selected.resolution_rating != null && <Text style={{color: theme.ink}}>
        Resolution rating · {selected.resolution_rating} out of 5
      </Text>}
      {selected.resolution_rating == null && (selected.status === "Resolved" || selected.status === "Closed")
        && <View style={styles.panel}>
          <Text accessibilityRole="header" style={[styles.heading, {color: theme.ink}]}>Rate the resolution</Text>
          <View style={styles.options}>{[1, 2, 3, 4, 5].map(value => <Pressable key={value} accessibilityRole="button"
            accessibilityLabel={value + " out of 5"} accessibilityState={{selected: rating === value}} disabled={busy}
            onPress={() => setRating(value)} style={[styles.button, rating === value && styles.selected]}>
            <Text style={styles.buttonText}>{value}</Text></Pressable>)}</View>
          <TextInput accessibilityLabel="Rating comment" placeholder="Comment (optional)" placeholderTextColor={theme.muted}
            value={ratingComment} onChangeText={setRatingComment} maxLength={1000} multiline style={input}/>
          <Pressable accessibilityRole="button" disabled={busy || !rating} style={styles.button} onPress={() => void run(async () => {
            await api.rateConcern(selected.id, rating, ratingComment.trim());
            await refresh(selected.id);
          })}><Text style={styles.buttonText}>Submit rating</Text></Pressable>
        </View>}
      <TextInput accessibilityLabel="Your reply" placeholder="Your reply" placeholderTextColor={theme.muted}
        value={reply} onChangeText={setReply} maxLength={5000} multiline style={input}/>
      <Pressable accessibilityRole="button" disabled={busy || !reply.trim()} style={styles.button}
        onPress={() => void run(async () => {
          await api.updateConcern({ticket_id: selected.id, message: reply.trim(),
            reopen: selected.status === "Resolved" || selected.status === "Closed"});
          await refresh(selected.id);
        })}><Text style={styles.buttonText}>{selected.status === "Resolved" || selected.status === "Closed"
          ? "Send reply and reopen" : "Send reply"}</Text></Pressable>
      <Pressable accessibilityRole="button" disabled={busy} onPress={() => setSelected(undefined)} style={styles.button}>
        <Text style={styles.buttonText}>Close details</Text></Pressable>
    </View>}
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
