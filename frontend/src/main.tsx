import React from "react";
import ReactDOM from "react-dom/client";
import { registerSW } from "virtual:pwa-register";
import App from "./App";
import "./styles/index.css";

if ("serviceWorker" in navigator) {
  registerSW({
    onNeedRefresh() {
      window.dispatchEvent(new CustomEvent("batterychain:sw-update"));
    },
  });
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
