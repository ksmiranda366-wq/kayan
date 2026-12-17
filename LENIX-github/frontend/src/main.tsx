import { createRoot } from "react-dom/client";
import "./style.css";
import App from "./App";
createRoot(document.getElementById("root")!).render(<App />);
if ("serviceWorker" in navigator && import.meta.env.PROD && import.meta.env.VITE_ARTIFACT !== "1") addEventListener("load", () => navigator.serviceWorker.register("/sw.js").catch(() => {}));
