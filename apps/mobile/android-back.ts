import {useEffect, useRef} from "react";
import {BackHandler} from "react-native";

/** Android system Back. The latest active handler runs first and stays inside the app. */
export function useAndroidBack(enabled: boolean, onBack: () => void) {
  const onBackRef = useRef(onBack);
  onBackRef.current = onBack;
  useEffect(() => {
    if (!enabled) return;
    const subscription = BackHandler.addEventListener("hardwareBackPress", () => {
      onBackRef.current();
      return true;
    });
    return () => subscription.remove();
  }, [enabled]);
}
