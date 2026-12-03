import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"

import {
  type Body_login_login_access_token as AccessToken,
  LoginService,
  type UserPublic,
  UsersService,
} from "@/client"
import { handleError } from "@/utils"
import useCustomToast from "./useCustomToast"

const isLoggedIn = () => {
  return localStorage.getItem("access_token") !== null
}

type LoginVariables = AccessToken & {
  /** Ruta interna a la que volver después de ingresar. */
  redirectTo?: string
}

const useAuth = () => {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()

  const { data: user } = useQuery<UserPublic | null, Error>({
    queryKey: ["currentUser"],
    queryFn: async () => (await UsersService.readUserMe()).data,
    enabled: isLoggedIn(),
  })

  const login = async ({ redirectTo: _, ...data }: LoginVariables) => {
    const response = await LoginService.loginAccessToken({
      body: data,
    })
    localStorage.setItem("access_token", response.data.access_token)
  }

  const loginMutation = useMutation({
    mutationFn: login,
    onSuccess: (_data, { redirectTo }) => {
      // Que no quede nada cargado de una sesión anterior.
      queryClient.removeQueries()
      navigate({ href: redirectTo ?? "/inicio" })
    },
    onError: handleError.bind(showErrorToast),
  })

  /**
   * Cierra la sesión. Opcionalmente, deja el login listo para volver a `redirect`
   * después de ingresar, con `email` ya completo.
   */
  const logout = (next?: { redirect?: string; email?: string }) => {
    localStorage.removeItem("access_token")
    navigate({ to: "/login", search: next ?? {} })
  }

  return {
    loginMutation,
    logout,
    user,
  }
}

export { isLoggedIn }
export default useAuth
