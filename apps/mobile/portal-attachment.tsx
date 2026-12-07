import {Directory, File, Paths} from "expo-file-system";
import {isAvailableAsync, shareAsync} from "expo-sharing";
import {useState} from "react";
import {Pressable, StyleSheet, Text, View} from "react-native";

type Theme = {ink: string};
const message = (error: unknown) => error instanceof Error ? error.message : "Please try again.";

export function PortalAttachment({name, id, path, base, token, theme}: {
  name: string; id: string; path: string | (() => Promise<string>); base: string; token: string; theme: Theme;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function open() {
    setBusy(true);
    setError("");
    try {
      if (!await isAvailableAsync()) throw new Error("File sharing is unavailable on this device.");
      const resource = typeof path === "string" ? path : await path();
      const response = await fetch(base + resource, {
        headers: {Authorization: "Bearer " + token},
      });
      if (!response.ok) throw new Error("This attachment could not be opened.");
      const mimeType = response.headers.get("content-type") ?? "";
      const extension = mimeType === "application/pdf" ? "pdf" : mimeType === "image/png" ? "png" : mimeType === "image/jpeg" ? "jpg" : mimeType === "video/mp4" ? "mp4" : mimeType.includes("presentationml") ? "pptx" : "docx";
      const folder = new Directory(Paths.cache, "school-file-" + id + "-" + Date.now());
      const title = name.replace(/\.[^.]+$/, "").replace(/[^a-z0-9_-]/gi, "_");
      try {
        folder.create();
        const file = new File(folder, (title || "attachment") + "." + extension);
        file.write(new Uint8Array(await response.arrayBuffer()));
        await shareAsync(file.uri, {mimeType, dialogTitle: "Open attachment"});
      } finally {
        if (folder.exists) folder.delete();
      }
    } catch (error) { setError(message(error)); }
    finally { setBusy(false); }
  }

  return <View style={{gap: 6, marginVertical: 8}}>
    <Pressable accessibilityRole="button" disabled={busy} onPress={() => void open()} style={styles.button}>
      <Text style={styles.buttonText}>{busy ? "Opening…" : "Open " + name}</Text>
    </Pressable>
    {!!error && <Text accessibilityRole="alert" style={{color: theme.ink}}>{error}</Text>}
  </View>;
}

const styles = StyleSheet.create({
  button: {minHeight: 44, backgroundColor: "#294fa3", borderRadius: 10, padding: 10, justifyContent: "center"},
  buttonText: {color: "#fff", fontWeight: "700", textAlign: "center"},
});
