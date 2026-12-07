import * as SecureStore from "expo-secure-store";
import { useEffect, useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, TextInput, View, useColorScheme } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { SvgXml } from "react-native-svg";
import { ApiError, type Context, createClient } from "@vedhansh/api-client";
import { campus } from "../campus";
import { MobileAttendance } from "../attendance";
import { MobileTimetable } from "../timetable";
import { MobileFamily, MobileStaffAnnouncements, MobileStudyMaterials } from "../family";

import {MobileEmployeeAttendance, MobileStudentLeave} from "../student-leave";
import {MobileGatePass} from "../gate-pass";
import {MobileCalendar} from "../school-calendar";

const base = process.env.EXPO_PUBLIC_API_URL;
const tokenKey = "vedhansh_session";

export default function Home() {
  const [token, setToken] = useState<string>();
  const [school, setSchool] = useState<Context>();
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [switching, setSwitching] = useState(false);
  const [showAttendance, setShowAttendance] = useState(false);
  const [showTimetable, setShowTimetable] = useState(false);
  const [showAnnouncements, setShowAnnouncements] = useState(false);
  const [showCirculars, setShowCirculars] = useState(false);
  const [showMaterials, setShowMaterials] = useState(false);
  const [showCalendar, setShowCalendar] = useState(false);
  const [showLeave, setShowLeave] = useState(false);
  const [showGate, setShowGate] = useState(false);
  const dark = useColorScheme() === "dark";
  const background = dark ? "#111c32" : "#f2f6fb";
  const panel = dark ? "#1a2b45" : "#ffffff";
  const ink = dark ? "#f2f7ff" : "#17294d";
  const muted = dark ? "#bacbe1" : "#52647b";
  const border = dark ? "#40526d" : "#d9e4ef";
  const guardian = school?.institution.role === "guardian" || school?.institution.role === "demo_student";

  useEffect(() => {
    async function restore() {
      if (!base) throw new Error("The school service URL is missing.");
      const saved = await SecureStore.getItemAsync(tokenKey);
      if (!saved) return;
      setSchool(await createClient(base, saved).context());
      setToken(saved);
    }
    restore().catch(async (failure: unknown) => {
      if (failure instanceof ApiError && failure.status === 401) {
        await SecureStore.deleteItemAsync(tokenKey).catch(() => {});
      } else {
        setError(failure instanceof Error ? failure.message : "Could not restore your session.");
      }
    }).finally(() => setReady(true));
  }, []);

  async function run(task: (origin: string) => Promise<void>) {
    if (!base || busy) return;
    setBusy(true);
    setError("");
    try { await task(base); }
    catch (failure) {
      if (failure instanceof ApiError && failure.status === 401 && token) {
        setToken(undefined);
        setSchool(undefined);
        await SecureStore.deleteItemAsync(tokenKey).catch(() => {});
      }
      setError(failure instanceof Error ? failure.message : "The request failed. Please try again.");
    } finally { setBusy(false); }
  }

  function signIn() {
    void run(async origin => {
      const response = await createClient(origin).login(email.trim(), password);
      if (!response.token) throw new Error("The school service did not return a session.");
      const api = createClient(origin, response.token);
      const context = await api.context();
      await SecureStore.setItemAsync(tokenKey, response.token);
      setToken(response.token);
      setSchool(context);
      setPassword("");
    });
  }

  const button = (label: string, action: () => void, disabled = busy) =>
    <Pressable accessibilityRole="button" disabled={disabled} onPress={action}
      style={[styles.button, disabled && {opacity: .55}]}><Text style={styles.buttonText}>{label}</Text></Pressable>;

  return <SafeAreaView style={{flex: 1, backgroundColor: background}}>
    <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={styles.body}>
      <View style={styles.brand}><View style={styles.badge}><Text style={styles.buttonText}>V</Text></View><View>
        <Text style={[styles.brandName, {color: ink}]}>Vedhansh Schools</Text>
        <Text style={[styles.caption, {color: muted}]}>Educational Institutions</Text></View></View>
      <View style={styles.hero}>
        {school && <Text style={styles.heroCaption}>{school.institution.name}</Text>}
        <Text accessibilityRole="header" style={styles.title}>{school ? "Welcome, " + school.name.split(" ")[0] + "." : "Welcome back."}</Text>
        <View accessibilityElementsHidden importantForAccessibility="no-hide-descendants"><SvgXml xml={campus} width="100%" height={170}/></View>
      </View>
      {!!error && <Text accessibilityRole="alert" style={[styles.error, {color: dark ? "#ffb3ba" : "#8f2431"}]}>{error}</Text>}
      {!ready ? <ActivityIndicator accessibilityLabel="Loading school workspace"/> : school && token ? <>
        {guardian ? (base && <MobileFamily key={school.institution.id} base={base} token={token} theme={{ink, muted, panel, border}} studentLogin={school.institution.role === "demo_student"}/>) : <>
        <Text accessibilityRole="header" style={[styles.heading, {color: ink}]}>School at a glance</Text>
        <View style={styles.metrics}>{[["Students",school.student_count],["Branches",school.branches.length],["Academic years",school.years.length],["Classes",school.class_count],["Sections",school.section_count]].map(([label,count]) =>
          <View key={label} style={[styles.card, styles.metric, {backgroundColor: panel, borderColor: border}]}>
            <Text style={[styles.count, {color: ink}]}>{count}</Text><Text style={{color: muted}}>{label}</Text>
          </View>)}</View>
        </>}
        {school.institutions.length > 1 && button(switching ? "Close school list" : "Switch school", () => setSwitching(!switching))}
        {switching && school.institutions.map(institution => <View key={institution.id}>
          {button(institution.name, () => void run(async origin => {
            const api = createClient(origin, token);
            await api.switchSchool(institution.id);
            setSchool(await api.context());
            setSwitching(false);
            setShowAttendance(false);
            setShowTimetable(false);
            setShowAnnouncements(false);
            setShowCirculars(false);
            setShowMaterials(false);
            setShowCalendar(false);
            setShowLeave(false);
            setShowGate(false);
          }), busy || institution.id === school.institution.id)}</View>)}
        {button("Refresh overview", () => void run(async origin => setSchool(await createClient(origin, token).context())))}
        {!guardian && <>
        {button(showAnnouncements ? "Close announcements" : "Open announcements", () => setShowAnnouncements(!showAnnouncements))}
        {showAnnouncements && base && <MobileStaffAnnouncements key={school.institution.id} base={base} token={token} theme={{ink, muted, panel, border}}/>}
        {school.institution.role === "school_admin" && <>
          {button(showGate ? "Close gate passes" : "Open gate passes", () => setShowGate(!showGate))}
          {showGate && base && <MobileGatePass key={school.institution.id} base={base} token={token} theme={{ink, muted, border}} admin/>}
        </>}
        {button(showLeave ? "Close employee leave" : "Open employee leave", () => setShowLeave(!showLeave))}
        {showLeave && base && <View key={school.institution.id} style={{gap: 12}}>
          <MobileStudentLeave base={base} token={token} theme={{ink, muted, border}} employee/>
          <MobileEmployeeAttendance base={base} token={token} theme={{ink, muted, border}}/>
        </View>}
        {button(showCalendar ? "Close calendar" : "Open calendar", () => setShowCalendar(!showCalendar))}
        {showCalendar && base && <MobileCalendar key={school.institution.id} base={base} token={token} theme={{ink, muted, panel, border}}/>}
        {button(showCirculars ? "Close circulars" : "Open circulars", () => setShowCirculars(!showCirculars))}
        {showCirculars && base && <MobileStaffAnnouncements key={school.institution.id} base={base} token={token} theme={{ink, muted, panel, border}} circulars/>}
        {["school_admin", "teacher"].includes(school.institution.role) && <>
          {button(showMaterials ? "Close study materials" : "Open study materials", () => setShowMaterials(!showMaterials))}
          {showMaterials && base && <MobileStudyMaterials key={school.institution.id} base={base} token={token} theme={{ink, muted, panel, border}}/>}
        </>}
        {button(showAttendance ? "Close attendance" : "Open attendance", () => setShowAttendance(!showAttendance))}
        {showAttendance && base && <MobileAttendance key={school.institution.id} base={base} token={token}
          theme={{ink, muted, panel, border}} admin={school.institution.role === "school_admin"}/>}
        {button(showTimetable ? "Close timetable" : "Open timetable", () => setShowTimetable(!showTimetable))}
        {showTimetable && base && <MobileTimetable key={school.institution.id} base={base} token={token} theme={{ink, muted, panel, border}}/>}
        </>}
        {button("Sign out", () => void run(async origin => {
          await createClient(origin, token).logout();
          await SecureStore.deleteItemAsync(tokenKey);
          setToken(undefined);
          setSchool(undefined);
          setSwitching(false);
          setShowAttendance(false);
          setShowTimetable(false);
          setShowAnnouncements(false);
          setShowCirculars(false);
          setShowMaterials(false);
          setShowCalendar(false);
          setShowLeave(false);
        }))}
      </> : <View style={[styles.card, {backgroundColor: panel, borderColor: border}]}>
        <Text accessibilityRole="header" style={[styles.heading, {color: ink}]}>Sign in</Text>
        <Text style={{color: muted}}>Email or admission number</Text>
        <TextInput accessibilityLabel="Email or admission number" style={[styles.input, {color: ink, borderColor: border}]} value={email} onChangeText={setEmail} autoCapitalize="none" autoComplete="username"/>
        <Text style={{color: muted}}>Password</Text>
        <TextInput accessibilityLabel="Password" style={[styles.input, {color: ink, borderColor: border}]} value={password} onChangeText={setPassword} secureTextEntry autoComplete="current-password" onSubmitEditing={() => { if (email.trim() && password) signIn(); }}/>
        {button(busy ? "Signing in…" : "Sign in", signIn, !base || busy || !email.trim() || !password)}
      </View>}
      <Text style={{color: muted, textAlign: "center"}}>Powered by Vedhansh Solutions</Text>
    </ScrollView>
  </SafeAreaView>;
}

const styles = StyleSheet.create({
  body: {padding: 20, gap: 16, maxWidth: 720, width: "100%", alignSelf: "center"},
  brand: {flexDirection: "row", alignItems: "center", gap: 12},
  badge: {width: 44, height: 44, borderRadius: 14, backgroundColor: "#274da2", alignItems: "center", justifyContent: "center"},
  brandName: {fontSize: 21, fontWeight: "800"},
  caption: {fontSize: 14},
  hero: {backgroundColor: "#1b4d77", borderRadius: 25, padding: 22},
  heroCaption: {color: "#a8edde", fontWeight: "700", marginBottom: 7},
  title: {color: "#fff", fontSize: 33, fontWeight: "800"},
  heading: {fontSize: 22, fontWeight: "800"},
  metrics: {flexDirection: "row", flexWrap: "wrap", gap: 8},
  metric: {flexGrow: 1, flexBasis: "30%", minWidth: 100},
  card: {borderRadius: 19, padding: 13, borderWidth: 1, gap: 9},
  count: {fontSize: 25, fontWeight: "800"},
  input: {borderWidth: 1, borderRadius: 12, padding: 12, fontSize: 16},
  button: {backgroundColor: "#294fa3", borderRadius: 12, padding: 13, alignItems: "center"},
  buttonText: {color: "#fff", fontSize: 16, fontWeight: "700"},
  error: {fontWeight: "600"},
});
