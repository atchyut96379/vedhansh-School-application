import {useEffect, useMemo, useState} from "react";
import {ActivityIndicator, Pressable, StyleSheet, Text, View} from "react-native";
import {type EventReminder, type EventResponse, type SchoolEvent, calendarMonth, createClient, eventIsHoliday, eventWhen, eventReminderLabel, lessonTime} from "@vedhansh/api-client";

import {PortalAttachment} from "./portal-attachment";

type Theme = {ink: string; muted: string; panel: string; border: string};

export function MobileCalendar({base, token, theme, student}: {
  base: string; token: string; theme: Theme; student?: string;
}) {
  const api = useMemo(() => createClient(base, token), [base, token]);
  const [month, setMonth] = useState(() => calendarMonth(new Date()));
  const [items, setItems] = useState<SchoolEvent[]>();
  const [reminders, setReminders] = useState<EventReminder[]>([]);
  const [holidays, setHolidays] = useState(false);
  const [responding, setResponding] = useState("");
  const [error, setError] = useState("");
  const year = month.getFullYear();
  const number = month.getMonth() + 1;
  useEffect(() => {
    let active = true;
    Promise.all([api.schoolEvents(year, number, student), api.schoolEventReminders(student)])
      .then(([data, upcoming]) => { if (active) { setItems(data); setReminders(upcoming); } })
      .catch(error => {
        if (active) setError(error instanceof Error ? error.message : "Could not load the calendar.");
      });
    return () => { active = false; };
  }, [api, year, number, student]);

  function move(offset: number) {
    const next = calendarMonth(month, offset);
    if (next.getFullYear() < 1900 || next.getFullYear() > 9998) return;
    setItems(undefined);
    setError("");
    setMonth(next);
  }

  async function respond(event: SchoolEvent, action: Pick<EventResponse, "attendance" | "acknowledge">) {
    if (!student) return;
    setResponding(event.id);
    setError("");
    try {
      await api.respondToSchoolEvent({event_id: event.id, student_id: student, revision: event.revision, ...action});
      setItems(await api.schoolEvents(year, number, student));
    } catch (error) { setError(error instanceof Error ? error.message : "Could not save your event response."); }
    finally { setResponding(""); }
  }

  const visible = items?.filter(item => eventIsHoliday(item) === holidays);
  return <View style={[styles.card, {backgroundColor: theme.panel, borderColor: theme.border}]}>
    <Text accessibilityRole="header" style={[styles.title, {color: theme.ink}]}>School calendar</Text>
    {!!reminders.length && <View style={{gap: 7}}>
      <Text accessibilityRole="header" style={[styles.title, {color: theme.ink}]}>Upcoming events</Text>
      {reminders.map(item => <View key={item.id}>
        <Text style={{color: theme.ink, fontWeight: "700"}}>{item.title}</Text>
        <Text style={{color: theme.muted}}>
          {eventReminderLabel(item.days_remaining)} · {item.start_on}{item.start_minute == null ? "" : " " + lessonTime(item.start_minute)}
          {item.location ? " · " + item.location : ""}
        </Text>
      </View>)}
    </View>}
    <View style={styles.row}>
      <Pressable accessibilityRole="button" accessibilityState={{selected: !holidays}}
        style={[styles.button, !holidays && styles.selected]} onPress={() => setHolidays(false)}>
        <Text style={styles.label}>Events</Text>
      </Pressable>
      <Pressable accessibilityRole="button" accessibilityState={{selected: holidays}}
        style={[styles.button, holidays && styles.selected]} onPress={() => setHolidays(true)}>
        <Text style={styles.label}>Holidays</Text>
      </Pressable>
    </View>
    <Text accessibilityLiveRegion="polite" style={[styles.title, {color: theme.ink}]}>
      {month.toLocaleDateString(undefined, {month: "long", year: "numeric"})}
    </Text>
    <View style={styles.row}>
      <Pressable accessibilityRole="button" style={styles.button} disabled={!!responding} onPress={() => move(-1)}>
        <Text style={styles.label}>Previous month</Text>
      </Pressable>
      <Pressable accessibilityRole="button" style={styles.button} disabled={!!responding} onPress={() => move(1)}>
        <Text style={styles.label}>Next month</Text>
      </Pressable>
    </View>
    {!!error && <Text accessibilityRole="alert" style={{color: theme.ink}}>{error}</Text>}
    {!items && !error && <ActivityIndicator accessibilityLabel="Loading the school calendar"/>}
    {visible?.length === 0 && <Text style={{color: theme.muted}}>{holidays ? "No holidays this month." : "No events this month."}</Text>}
    {visible?.map(event => <View key={event.id} style={[styles.event, {borderColor: theme.border}]}>
      <Text style={[styles.title, {color: theme.ink}]}>{event.title}</Text>
      <Text style={{color: theme.muted}}>{event.category} · {eventWhen(event)}</Text>
      {!!event.location && <Text style={{color: theme.ink}}>{event.location}</Text>}
      {!!event.description && <Text style={{color: theme.ink}}>{event.description}</Text>}
      {event.attachment_name && <PortalAttachment name={event.attachment_name} id={event.id} base={base} token={token} theme={theme}
        path={"/school-event-attachment?" + new URLSearchParams({event_id: event.id})}/>}
      {!!student && event.allow_rsvp && <Text style={{color: theme.muted}}>
        RSVP · {event.attendance === "attending" ? "Attending" : event.attendance === "declined" ? "Declined" : "Pending"}
      </Text>}
      {!!student && event.requires_acknowledgement && <Text style={{color: theme.muted}}>
        Parent acknowledgement · {event.acknowledged ? "Received" : "Pending"}
      </Text>}
      {event.can_respond && <View style={styles.row}>
        {event.allow_rsvp && <>
          <Pressable accessibilityRole="button" accessibilityState={{selected: event.attendance === "attending"}}
            disabled={!!responding} style={[styles.button, event.attendance === "attending" && styles.selected]}
            onPress={() => void respond(event, {attendance: "attending"})}><Text style={styles.label}>Attending</Text></Pressable>
          <Pressable accessibilityRole="button" accessibilityState={{selected: event.attendance === "declined"}}
            disabled={!!responding} style={[styles.button, event.attendance === "declined" && styles.selected]}
            onPress={() => void respond(event, {attendance: "declined"})}><Text style={styles.label}>Decline</Text></Pressable>
        </>}
        {event.requires_acknowledgement && !event.acknowledged && <Pressable accessibilityRole="button"
          disabled={!!responding} style={styles.button}
          onPress={() => void respond(event, {acknowledge: true})}><Text style={styles.label}>Acknowledge</Text></Pressable>}
      </View>}
    </View>)}
  </View>;
}

const styles = StyleSheet.create({
  card: {borderWidth: 1, borderRadius: 19, padding: 13, gap: 10},
  title: {fontWeight: "800", fontSize: 16},
  row: {flexDirection: "row", flexWrap: "wrap", gap: 8},
  button: {minHeight: 44, padding: 10, justifyContent: "center", backgroundColor: "#294fa3", borderRadius: 10},
  selected: {backgroundColor: "#166d62"},
  label: {color: "#fff", fontWeight: "700"},
  event: {borderTopWidth: 1, paddingTop: 10, gap: 5},
});
