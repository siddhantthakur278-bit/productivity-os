import { redirect } from "next/navigation";

import { isAuthenticated } from "../../lib/auth";
import HudClient from "./hud-client";

export const dynamic = "force-dynamic";

export default async function HudPage() {
  if (!(await isAuthenticated())) {
    redirect("/login");
  }
  return <HudClient />;
}
