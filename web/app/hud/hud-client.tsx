"use client";

import { useEffect, useRef } from "react";
import * as actions from "./actions";
import "./engine/hud.css";
import { mount } from "./engine/hud.js";

export default function HudClient() {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => mount(ref.current!, actions), []);
  return <div ref={ref} style={{ position: "fixed", inset: 0, overflowY: "auto" }} />;
}
