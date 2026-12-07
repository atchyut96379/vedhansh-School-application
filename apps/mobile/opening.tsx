import {Image, StyleSheet, Text, View} from "react-native";

export function SchoolMark({name}: {name: string}) {
  return <View style={styles.mark}>
    <Image accessibilityIgnoresInvertColors source={require("./icon.png")} style={styles.logo}/>
    <Text accessibilityRole="header" style={styles.name}>{name}</Text>
    <Text style={styles.tagline}>The school day, all in one place.</Text>
  </View>;
}

export function OpeningSplash({name}: {name: string}) {
  return <View style={styles.splash}>
    <View style={styles.washTop}/>
    <View style={styles.washMiddle}/>
    <View style={styles.washBottom}/>
    <View style={styles.center}><SchoolMark name={name}/></View>
    <View style={styles.powered}>
      <Text style={styles.poweredLabel}>Powered by</Text>
      <Text style={styles.poweredName}>Vedhansh Solutions</Text>
    </View>
  </View>;
}

const styles = StyleSheet.create({
  mark: {alignItems: "center", gap: 6, paddingHorizontal: 24},
  logo: {width: 96, height: 96, borderRadius: 48, marginBottom: 8},
  name: {color: "#243e86", fontSize: 30, fontWeight: "700", textAlign: "center"},
  tagline: {color: "#5c6b86", fontSize: 16, fontStyle: "italic", textAlign: "center"},
  splash: {flex: 1, backgroundColor: "#e7eef8", justifyContent: "space-between"},
  washTop: {position: "absolute", top: 0, left: 0, right: 0, height: "42%", backgroundColor: "#f7f9fc"},
  washMiddle: {position: "absolute", top: "28%", left: 0, right: 0, bottom: 0, backgroundColor: "#c5d2ea"},
  washBottom: {position: "absolute", top: "58%", left: 0, right: 0, bottom: 0, backgroundColor: "#8ea2c9"},
  center: {flex: 1, justifyContent: "center"},
  powered: {alignItems: "center", paddingBottom: 36, gap: 2},
  poweredLabel: {color: "#243e86", fontSize: 13},
  poweredName: {color: "#243e86", fontSize: 16, fontWeight: "800"},
});
