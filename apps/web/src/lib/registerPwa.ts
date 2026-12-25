export function registerPwa() {
  if (!import.meta.env.PROD || !("serviceWorker" in navigator)) return;

  window.addEventListener("load", () => {
    void navigator.serviceWorker.register("/sw.js").catch((cause: unknown) => {
      console.error("GeoPulse could not register its offline app shell.", cause);
    });
  });
}
