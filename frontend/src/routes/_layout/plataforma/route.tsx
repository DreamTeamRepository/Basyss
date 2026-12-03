import { createFileRoute, Outlet, redirect } from "@tanstack/react-router"

import { UsersService } from "@/client"

/** Todo lo de la plataforma es solo para su administrador. */
export const Route = createFileRoute("/_layout/plataforma")({
  component: Outlet,
  beforeLoad: async () => {
    const { data: user } = await UsersService.readUserMe()
    if (!user.is_superuser) {
      throw redirect({
        to: "/inicio",
      })
    }
  },
})
