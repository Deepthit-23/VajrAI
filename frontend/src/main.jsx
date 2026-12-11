import React from "react";
import ReactDOM from "react-dom/client";
// Fonts are bundled, so the dashboard looks right without internet.
import "@fontsource-variable/anek-latin/wdth.css";
import "@fontsource-variable/anek-devanagari";
import App from "./App.jsx";
import "./index.css";

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
