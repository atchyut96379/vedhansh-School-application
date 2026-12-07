export function encodeAttachment(file: File, maxMegabytes = 2) {
  if (!file.size || file.size > maxMegabytes * 1024 * 1024) throw new Error("Choose a file up to " + maxMegabytes + " MB.");
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1]);
    reader.onerror = () => reject(new Error("Could not read the file."));
    reader.readAsDataURL(file);
  });
}
