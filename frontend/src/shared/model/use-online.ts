import { onlineManager } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";

onlineManager.setEventListener((setOnline) => {
  const update = () => setOnline(navigator.onLine);
  update();
  window.addEventListener("online", update);
  window.addEventListener("offline", update);
  return () => {
    window.removeEventListener("online", update);
    window.removeEventListener("offline", update);
  };
});

const subscribe = (notify: () => void) => onlineManager.subscribe(notify);
const getSnapshot = () => onlineManager.isOnline();

export function useOnline() {
  return useSyncExternalStore(subscribe, getSnapshot);
}
