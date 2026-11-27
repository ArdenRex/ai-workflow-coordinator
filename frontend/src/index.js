import React from "react";
import { createRoot } from "react-dom/client";
import "./theme.css";
import App from "./App";
import { applyTheme } from "./appearance";

applyTheme();

createRoot(document.getElementById("root")).render(<App />);
