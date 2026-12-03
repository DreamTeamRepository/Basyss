import { createFileRoute, redirect } from "@tanstack/react-router"

import { Landing } from "@/components/Landing/Landing"
import { isLoggedIn } from "@/hooks/useAuth"

const descripcion =
  "Resultados, planilla FIBA, tabla y líderes de tu liga de básquet, cargados desde la mesa y en un link para WhatsApp."

/** La portada pública: para quien organiza una liga. Con la sesión iniciada se va directo al panel. */
export const Route = createFileRoute("/")({
  component: Landing,
  beforeLoad: () => {
    if (isLoggedIn()) throw redirect({ to: "/inicio" })
  },
  head: () => ({
    meta: [
      { title: "Basyss · Tu liga de básquet, en vivo" },
      { name: "description", content: descripcion },
      { property: "og:title", content: "Tu liga de básquet, en vivo" },
      { property: "og:description", content: descripcion },
      { property: "og:type", content: "website" },
    ],
  }),
})
