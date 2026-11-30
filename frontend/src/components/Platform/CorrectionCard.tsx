import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Check, X } from "lucide-react"

import {
  type CorrectionPublic,
  type DocumentType,
  type PersonPublic,
  PlatformService,
} from "@/client"
import PersonAvatar from "@/components/People/PersonAvatar"
import { Badge } from "@/components/ui/badge"
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { LoadingButton } from "@/components/ui/loading-button"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import useCustomToast from "@/hooks/useCustomToast"
import { formatDay } from "@/lib/dates"
import { DOCUMENT_TYPES, formatDocument, fullName } from "@/lib/people"
import { handleError } from "@/utils"
import { correctionsKey, platformPeopleKey } from "./queries"

type Row = { label: string; current: string | null; requested: string }

const text = (value: unknown) => (typeof value === "string" ? value : null)

const documentType = (value: unknown): DocumentType | null =>
  DOCUMENT_TYPES.find((type) => type === value) ?? null

/** Los cambios pedidos, dato por dato, contra lo que tiene hoy la persona. */
const changeRows = (
  changes: CorrectionPublic["changes"],
  person: PersonPublic | undefined,
): Row[] => {
  const rows: Row[] = []
  const firstName = text(changes.first_name)
  if (firstName) {
    rows.push({
      label: "Nombre",
      current: person?.first_name ?? null,
      requested: firstName,
    })
  }
  const lastName = text(changes.last_name)
  if (lastName) {
    rows.push({
      label: "Apellido",
      current: person?.last_name ?? null,
      requested: lastName,
    })
  }
  const birthDate = text(changes.birth_date)
  if (birthDate) {
    rows.push({
      label: "Fecha de nacimiento",
      current: person ? formatDay(person.birth_date) : null,
      requested: formatDay(birthDate),
    })
  }
  const requestedDocument = formatDocument(
    documentType(changes.document_type),
    text(changes.document_number),
  )
  if (requestedDocument) {
    rows.push({
      label: "Documento",
      current: person
        ? formatDocument(person.document_type, person.document_number)
        : null,
      requested: requestedDocument,
    })
  }
  return rows
}

interface CorrectionCardProps {
  correction: CorrectionPublic
  person: PersonPublic | undefined
  organizationName: string | undefined
}

export const CorrectionCard = ({
  correction,
  person,
  organizationName,
}: CorrectionCardProps) => {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const pending = correction.resolved_at === null
  const rows = changeRows(correction.changes, person)
  const name = person ? fullName(person) : "Persona sin datos"
  const titleId = `correction-${correction.id}`

  const mutation = useMutation({
    mutationFn: (approved: boolean) =>
      PlatformService.resolveCorrection({
        path: { correction_id: correction.id },
        body: { approved },
      }),
    onSuccess: (_response, approved) => {
      showSuccessToast(
        approved
          ? `Aprobaste la corrección: los datos de ${name} cambiaron en todas sus organizaciones`
          : "Rechazaste el pedido de corrección",
      )
    },
    // Por ejemplo, el 409 si el documento pedido ya es de otra persona.
    onError: handleError.bind(showErrorToast),
    onSettled: (_response, _error, approved) => {
      queryClient.invalidateQueries({ queryKey: correctionsKey })
      if (approved) {
        queryClient.invalidateQueries({ queryKey: platformPeopleKey })
        queryClient.invalidateQueries({ queryKey: ["organization"] })
      }
    },
  })

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-3">
          {person && <PersonAvatar person={person} />}
          <h2 id={titleId}>{name}</h2>
        </CardTitle>
        <CardDescription>
          Lo pidió {organizationName ?? "una organización"} el{" "}
          {formatDay(correction.created_at)}
        </CardDescription>
        {!pending && (
          <CardAction>
            <Badge variant={correction.approved ? "default" : "outline"}>
              {correction.approved ? "Aprobado" : "Rechazado"} el{" "}
              {formatDay(correction.resolved_at ?? correction.created_at)}
            </Badge>
          </CardAction>
        )}
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead>Dato</TableHead>
              {pending && <TableHead>Hoy</TableHead>}
              <TableHead>{pending ? "Pide cambiarlo por" : "Pedido"}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((row) => (
              <TableRow key={row.label}>
                <TableCell className="text-muted-foreground">
                  {row.label}
                </TableCell>
                {pending && <TableCell>{row.current ?? "—"}</TableCell>}
                <TableCell className="font-medium">{row.requested}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {correction.note && (
          <blockquote className="border-l-2 pl-3 text-sm">
            <span className="text-muted-foreground">Nota: </span>
            {correction.note}
          </blockquote>
        )}
      </CardContent>
      {pending && (
        <CardFooter className="gap-2">
          <LoadingButton
            loading={mutation.isPending && mutation.variables === true}
            disabled={mutation.isPending}
            onClick={() => mutation.mutate(true)}
            aria-label={`Aprobar la corrección de ${name}`}
          >
            <Check aria-hidden />
            Aprobar
          </LoadingButton>
          <LoadingButton
            variant="outline"
            loading={mutation.isPending && mutation.variables === false}
            disabled={mutation.isPending}
            onClick={() => mutation.mutate(false)}
            aria-label={`Rechazar la corrección de ${name}`}
          >
            <X aria-hidden />
            Rechazar
          </LoadingButton>
        </CardFooter>
      )}
    </Card>
  )
}

export default CorrectionCard
