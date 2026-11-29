import { getEngineHealth } from "@/lib/engine/server";
import { AppShell } from "@/components/layout/app-shell";

export const dynamic = "force-dynamic";

export default async function AppLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const health = await getEngineHealth();

  return (
    <AppShell
      health={health.ok ? health.data : null}
      engineError={health.ok ? null : health.message}
    >
      {children}
    </AppShell>
  );
}
