import {useEffect, useMemo, useState} from "react";
import {useAndroidBack} from "./android-back";
import {ActivityIndicator, Pressable, StyleSheet, Text, View} from "react-native";
import {type AttendanceSection, type Lesson, createClient, lessonTime, sectionLabel, weekdays} from "@vedhansh/api-client";

type Theme = {ink: string; muted: string; panel: string; border: string};
const message = (error: unknown) => error instanceof Error ? error.message : "Please try again.";

export function MobileTimetable({base, token, theme}: {base: string; token: string; theme: Theme}) {
  const api = useMemo(() => createClient(base, token), [base, token]);
  const [sections, setSections] = useState<AttendanceSection[]>();
  const [selected, setSelected] = useState<AttendanceSection>();
  const [lessons, setLessons] = useState<Lesson[]>();
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api.attendanceSections().then(items => { if (active) setSections(items); })
      .catch(error => { if (active) setError(message(error)); });
    return () => { active = false; };
  }, [api]);

  useEffect(() => {
    if (!selected) return;
    let active = true;
    api.timetable(selected.id).then(items => { if (active) setLessons(items); })
      .catch(error => { if (active) setError(message(error)); });
    return () => { active = false; };
  }, [api, selected]);

  useAndroidBack(!!selected, () => choose(undefined));
  function choose(section?: AttendanceSection) {
    setSelected(section);
    setLessons(undefined);
    setError("");
  }

  return <View style={[styles.card, {backgroundColor: theme.panel, borderColor: theme.border}]}>
    <Text accessibilityRole="header" style={[styles.heading, {color: theme.ink}]}>Weekly timetable</Text>
    {!!error && <Text accessibilityRole="alert" style={{color: theme.ink}}>{error}</Text>}
    {!sections && !error && <ActivityIndicator accessibilityLabel="Loading sections"/>}
    {sections?.length === 0 && <Text style={{color: theme.muted}}>No sections available.</Text>}
    {!selected && sections?.map(section => <Pressable key={section.id} accessibilityRole="button" style={styles.button} onPress={() => choose(section)}>
      <Text style={styles.buttonText}>{sectionLabel(section)}</Text>
    </Pressable>)}
    {selected && <>
      <Text style={{color: theme.muted}}>{sectionLabel(selected)}</Text>
      <Pressable accessibilityRole="button" style={styles.button} onPress={() => choose()}>
        <Text style={styles.buttonText}>Change section</Text>
      </Pressable>
      {!lessons && !error && <ActivityIndicator accessibilityLabel="Loading timetable"/>}
      {lessons?.length === 0 && <Text style={{color: theme.muted}}>No lessons scheduled for this section.</Text>}
      {weekdays.map((day, index) => {
        const rows = lessons?.filter(lesson => lesson.weekday === index + 1) ?? [];
        return rows.length > 0 && <View key={day} style={[styles.day, {borderColor: theme.border}]}>
          <Text style={[styles.subheading, {color: theme.ink}]}>{day}</Text>
          {rows.map(lesson => <View key={lesson.id}>
            <Text style={{color: theme.ink, fontWeight: "700"}}>{lesson.subject}</Text>
            <Text style={{color: theme.muted}}>{lessonTime(lesson.start_minute)}–{lessonTime(lesson.end_minute)} · {lesson.room} · {lesson.teacher_name}</Text>
          </View>)}
        </View>;
      })}
    </>}
  </View>;
}

const styles = StyleSheet.create({
  card: {borderWidth: 1, borderRadius: 19, padding: 13, gap: 10},
  heading: {fontSize: 22, fontWeight: "800"},
  subheading: {fontSize: 16, fontWeight: "800"},
  day: {borderTopWidth: 1, paddingTop: 8, gap: 6},
  button: {minHeight: 44, backgroundColor: "#294fa3", borderRadius: 10, padding: 10, justifyContent: "center"},
  buttonText: {color: "#fff", fontWeight: "700", textAlign: "center"},
});
