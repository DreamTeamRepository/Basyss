import { createFileRoute, Outlet, redirect } from "@tanstack/react-router"

import { SearchCommand } from "@/components/Home/SearchCommand"
import AppSidebar from "@/components/Sidebar/AppSidebar"
import {
  SidebarInset,
  SidebarProvider,
  SidebarTrigger,
} from "@/components/ui/sidebar"
import { isLoggedIn } from "@/hooks/useAuth"

export const Route = createFileRoute("/_layout")({
  component: Layout,
  beforeLoad: async ({ location }) => {
    if (!isLoggedIn()) {
      throw redirect({
        to: "/login",
        // Para volver acá después de ingresar (por ejemplo, desde un link a una organización).
        search: location.href === "/inicio" ? {} : { redirect: location.href },
      })
    }
  },
})

function Layout() {
  return (
    <SidebarProvider>
      <AppSidebar />
      <SidebarInset className="min-w-0 bg-card">
        <header className="sticky top-0 z-10 flex h-12 shrink-0 items-center gap-2 border-b bg-card/90 px-3 backdrop-blur-sm supports-[backdrop-filter]:bg-card/75">
          <SidebarTrigger className="text-muted-foreground" />
          <SearchCommand />
        </header>
        <main className="flex-1 px-4 py-6 md:px-8 md:py-8">
          <div className="mx-auto max-w-6xl">
            <Outlet />
          </div>
        </main>
      </SidebarInset>
    </SidebarProvider>
  )
}
