import { createFileRoute } from "@tanstack/react-router"

import useAuth from "@/hooks/useAuth"

export const Route = createFileRoute("/_layout/")({
  component: Dashboard,
  head: () => ({
    meta: [
      {
        title: "Inicio · BasquetApp",
      },
    ],
  }),
})

function Dashboard() {
  const { user: currentUser } = useAuth()

  return (
    <div>
      <div>
        <h1 className="text-2xl truncate max-w-sm">
          Qué bueno verte, {currentUser?.full_name || currentUser?.email} 👋
        </h1>
        <p className="text-muted-foreground">¡Hola de nuevo!</p>
      </div>
    </div>
  )
}
