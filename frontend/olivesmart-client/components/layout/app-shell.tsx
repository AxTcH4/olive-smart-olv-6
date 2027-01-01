"use client";

import {
  CalendarRange,
  ClipboardList,
  Database,
  Leaf,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Menu,
  Radar,
  ShieldAlert,
  TreeDeciduous,
  UserRound,
  Users,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Suspense, useEffect, useState, type ReactNode } from "react";
import { ErrorAlert, Loading } from "@/components/common";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { ApiRequestError } from "@/lib/api/errors";
import { roleLabel } from "@/lib/labels";
import { cn } from "@/lib/utils";
import { DemoBanner } from "./demo-banner";
import { useSession } from "./session";

const NAV: { href: string; label: string; icon: LucideIcon; admin?: boolean }[] = [
  { href: "/vue-d-ensemble", label: "Vue d’ensemble", icon: LayoutDashboard },
  { href: "/direct", label: "Détection en direct", icon: Radar },
  { href: "/analyses", label: "Analyse temporelle", icon: CalendarRange },
  { href: "/arbres", label: "Suivi des arbres", icon: TreeDeciduous },
  { href: "/risques", label: "Niveau de risque", icon: ShieldAlert },
  { href: "/inspections/candidats", label: "Arbres à inspecter", icon: ListChecks },
  { href: "/inspections/missions", label: "Missions d’inspection", icon: ClipboardList },
  { href: "/donnees-de-reference", label: "Données de référence", icon: Database },
  { href: "/profil", label: "Profil", icon: UserRound },
  { href: "/administration/utilisateurs", label: "Administration des utilisateurs", icon: Users, admin: true },
];

function NavLinks({ isAdmin, onNavigate }: { isAdmin: boolean; onNavigate: () => void }) {
  const pathname = usePathname();
  return NAV.filter((item) => !item.admin || isAdmin).map(({ href, label, icon: Icon }) => {
    const active = pathname === href || pathname.startsWith(`${href}/`);
    return (
      <Link
        key={href}
        href={href}
        onClick={onNavigate}
        aria-current={active ? "page" : undefined}
        className={cn(
          "flex items-center gap-2.5 rounded-md px-3 py-2 text-sm",
          active ? "bg-primary text-primary-foreground" : "text-foreground/80 hover:bg-accent",
        )}
      >
        <Icon className="size-4 shrink-0" />
        {label}
      </Link>
    );
  });
}

export function AppShell({ children }: { children: ReactNode }) {
  const { user, error, loading, isAdmin, refresh } = useSession();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const anonymous = error instanceof ApiRequestError && error.status === 401;

  useEffect(() => {
    if (anonymous) router.replace("/connexion");
  }, [anonymous, router]);

  async function logout() {
    await api.auth.logout();
    refresh();
  }

  if (!user) {
    return (
      <>
        <DemoBanner />
        <main className="mx-auto w-full max-w-xl p-6">
          {error && !anonymous && !loading ? <ErrorAlert error={error} onRetry={refresh} /> : <Loading />}
        </main>
      </>
    );
  }

  return (
    <div className="flex min-h-dvh flex-col">
      <DemoBanner />
      <div className="flex flex-1 flex-col lg:flex-row">
        <aside className="border-b bg-card lg:w-64 lg:shrink-0 lg:border-r lg:border-b-0">
          <div className="flex items-center justify-between p-4">
            <Link href="/direct" className="flex items-center gap-2 text-lg font-semibold">
              <Leaf className="size-5 text-primary" /> OliveSmart
            </Link>
            <Button
              variant="ghost"
              size="icon"
              className="lg:hidden"
              aria-label="Menu"
              aria-expanded={open}
              onClick={() => setOpen(!open)}
            >
              <Menu />
            </Button>
          </div>
          <div className={cn("space-y-4 px-3 pb-4 lg:block", !open && "hidden")}>
            <nav aria-label="Navigation principale" className="space-y-1">
              <Suspense>
                <NavLinks isAdmin={isAdmin} onNavigate={() => setOpen(false)} />
              </Suspense>
            </nav>
            <div className="border-t px-3 pt-3 text-sm">
              <p className="font-medium">
                {user.firstName} {user.lastName}
              </p>
              <p className="text-muted-foreground">{user.roles.map((r) => roleLabel[r]).join(", ")}</p>
              <Button variant="outline" size="sm" className="mt-2" onClick={logout}>
                <LogOut /> Se déconnecter
              </Button>
            </div>
          </div>
        </aside>
        <main className="min-w-0 flex-1 p-4 sm:p-6 lg:p-8">
          <div className="mx-auto max-w-6xl">
            <Suspense fallback={<Loading />}>{children}</Suspense>
          </div>
        </main>
      </div>
    </div>
  );
}
