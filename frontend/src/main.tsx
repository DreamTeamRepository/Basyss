import {
  MutationCache,
  QueryCache,
  QueryClient,
  QueryClientProvider,
} from "@tanstack/react-query"
import {
  createRouter,
  RouterProvider,
  stringifySearchWith,
} from "@tanstack/react-router"
import { AxiosError } from "axios"
import { StrictMode } from "react"
import ReactDOM from "react-dom/client"
import { client } from "./client/client.gen"
import { ThemeProvider } from "./components/theme-provider"
import { Toaster } from "./components/ui/sonner"
import "./index.css"
import { routeTree } from "./routeTree.gen"

client.setConfig({
  baseURL: import.meta.env.VITE_API_URL ?? "",
  auth: () => localStorage.getItem("access_token") || "",
})

// Solo una sesión vencida o inválida cierra la sesión. Otros 403 ("No tenés permisos",
// "Ingresá con … para aceptar la invitación") los muestra cada pantalla.
const isInvalidSession = (error: Error) => {
  if (!(error instanceof AxiosError)) return false
  const status = error.response?.status
  const data: unknown = error.response?.data
  const detail =
    typeof data === "object" && data !== null && "detail" in data
      ? data.detail
      : undefined
  return (
    status === 401 ||
    (status === 403 && detail === "Could not validate credentials")
  )
}

const handleApiError = (error: Error) => {
  if (isInvalidSession(error)) {
    localStorage.removeItem("access_token")
    window.location.href = "/login"
  }
}
const queryClient = new QueryClient({
  queryCache: new QueryCache({
    onError: handleApiError,
  }),
  mutationCache: new MutationCache({
    onError: handleApiError,
  }),
})

// Los filtros de la URL son textos: sin comillas alrededor de los que parecen números
// (`?ciudad=14042170`, no `?ciudad=%2214042170%22`), para que los links se lean y se
// compartan bien, y se leen como textos (un DNI buscado no pasa a número). Solo se
// leen como JSON los que empiezan con comillas, corchetes o llaves (los links viejos);
// un texto así se escribe entre comillas, para volver igual.
const parseJsonLooking = (value: string) => {
  if (!/^["[{]/.test(value)) throw new Error("No es JSON")
  return JSON.parse(value)
}
const parseSearch = (searchStr: string) => {
  const query: Record<string, unknown> = {}
  for (const [key, value] of new URLSearchParams(searchStr)) {
    try {
      query[key] = parseJsonLooking(value)
    } catch {
      query[key] = value
    }
  }
  return query
}
const router = createRouter({
  routeTree,
  parseSearch,
  stringifySearch: stringifySearchWith(JSON.stringify, parseJsonLooking),
})
declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router
  }
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ThemeProvider defaultTheme="light" storageKey="vite-ui-theme">
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
        <Toaster richColors closeButton />
      </QueryClientProvider>
    </ThemeProvider>
  </StrictMode>,
)
