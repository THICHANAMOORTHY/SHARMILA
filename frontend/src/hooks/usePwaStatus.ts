import { useEffect, useState } from "react";

export function usePwaStatus() {
  const [isOnline, setIsOnline] = useState<boolean>(
    typeof navigator !== "undefined" ? navigator.onLine : true
  );
  const [updateReady, setUpdateReady] = useState(false);

  useEffect(() => {
    const onOnline = () => setIsOnline(true);
    const onOffline = () => setIsOnline(false);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);

    const onSwUpdate = () => setUpdateReady(true);
    window.addEventListener("batterychain:sw-update", onSwUpdate);

    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
      window.removeEventListener("batterychain:sw-update", onSwUpdate);
    };
  }, []);

  return { isOnline, updateReady, dismissUpdate: () => setUpdateReady(false) };
}
