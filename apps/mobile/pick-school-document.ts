import {getDocumentAsync} from "expo-document-picker";
import {File} from "expo-file-system";

export async function pickSchoolDocument() {
  const result = await getDocumentAsync({
    type: ["application/pdf", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "image/png", "image/jpeg"],
    copyToCacheDirectory: true,
  });
  if (result.canceled) return;
  const asset = result.assets[0];
  const file = new File(asset.uri);
  try {
    const size = asset.size ?? file.size;
    if (!size || size > 2 * 1024 * 1024) throw new Error("Choose a file up to 2 MB.");
    if (asset.name.length > 160) throw new Error("Choose a filename with 160 characters or fewer.");
    return {attachment_name: asset.name, attachment_data: await file.base64()};
  } finally {
    if (file.exists) file.delete();
  }
}

