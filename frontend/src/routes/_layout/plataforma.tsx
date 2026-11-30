import { useQuery } from "@tanstack/react-query"
import { createFileRoute, redirect } from "@tanstack/react-router"

import { OrganizationsService, UsersService } from "@/client"
import { DataTable } from "@/components/Common/DataTable"
import AddOrganization from "@/components/Platform/AddOrganization"
import { columns } from "@/components/Platform/columns"
import { Skeleton } from "@/components/ui/skeleton"

export const Route = createFileRoute("/_layout/plataforma")({
  component: Platform,
  beforeLoad: async () => {
    const { data: user } = await UsersService.readUserMe()
    if (!user.is_superuser) {
      throw redirect({
        to: "/",
      })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Organizaciones · BasquetApp",
      },
    ],
  }),
})

function OrganizationsTable() {
  const { data, isPending } = useQuery({
    queryKey: ["organizations"],
    queryFn: async () =>
      (
        await OrganizationsService.readOrganizations({
          query: { skip: 0, limit: 100 },
        })
      ).data,
  })

  if (isPending) {
    return (
      <div className="flex flex-col gap-3" aria-busy="true">
        {Array.from({ length: 4 }).map((_, index) => (
          <Skeleton key={index} className="h-8 w-full" />
        ))}
      </div>
    )
  }

  return <DataTable columns={columns} data={data?.data ?? []} />
}

function Platform() {
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Organizaciones</h1>
          <p className="text-muted-foreground">
            Las ligas, asociaciones y clubes que usan BasquetApp
          </p>
        </div>
        <AddOrganization />
      </div>
      <OrganizationsTable />
    </div>
  )
}
