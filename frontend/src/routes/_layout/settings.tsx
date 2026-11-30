import { useQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"

import ChangePassword from "@/components/UserSettings/ChangePassword"
import DeleteAccount from "@/components/UserSettings/DeleteAccount"
import MyPerson, {
  myPersonQueryOptions,
} from "@/components/UserSettings/MyPerson"
import UserInformation from "@/components/UserSettings/UserInformation"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import useAuth from "@/hooks/useAuth"

const tabsConfig = [
  { value: "my-profile", title: "Mi perfil", component: UserInformation },
  { value: "password", title: "Contraseña", component: ChangePassword },
  { value: "danger-zone", title: "Zona de peligro", component: DeleteAccount },
]

export const Route = createFileRoute("/_layout/settings")({
  component: UserSettings,
  head: () => ({
    meta: [
      {
        title: "Ajustes · BasquetApp",
      },
    ],
  }),
})

function UserSettings() {
  const { user: currentUser } = useAuth()
  // La pestaña de la persona aparece solo si la cuenta reclamó una (si no, 404).
  const { data: myPerson } = useQuery(myPersonQueryOptions())
  const baseTabs = currentUser?.is_superuser
    ? tabsConfig.slice(0, 3)
    : tabsConfig
  const finalTabs = myPerson
    ? [
        baseTabs[0],
        {
          value: "my-person",
          title: "Mi perfil de jugador",
          component: MyPerson,
        },
        ...baseTabs.slice(1),
      ]
    : baseTabs

  if (!currentUser) {
    return null
  }

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Ajustes</h1>
        <p className="text-muted-foreground">
          Administrá tu cuenta y tus preferencias
        </p>
      </div>

      <Tabs defaultValue="my-profile">
        <TabsList>
          {finalTabs.map((tab) => (
            <TabsTrigger key={tab.value} value={tab.value}>
              {tab.title}
            </TabsTrigger>
          ))}
        </TabsList>
        {finalTabs.map((tab) => (
          <TabsContent key={tab.value} value={tab.value}>
            <tab.component />
          </TabsContent>
        ))}
      </Tabs>
    </div>
  )
}
