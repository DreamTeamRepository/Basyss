import {
  type Cell,
  type ColumnDef,
  createPaginatedRowModel,
  flexRender,
  type Row,
  type RowData,
  rowPaginationFeature,
  tableFeatures,
  useTable,
} from "@tanstack/react-table"
import {
  ChevronLeft,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
} from "lucide-react"

import { Button } from "@/components/ui/button"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { useIsMobile } from "@/hooks/useMobile"

const dataTableFeatures = tableFeatures({
  rowPaginationFeature,
  paginatedRowModel: createPaginatedRowModel(),
})

export type DataTableFeatures = typeof dataTableFeatures

interface DataTableProps<TData extends RowData> {
  columns: ColumnDef<DataTableFeatures, TData>[]
  data: TData[]
  /** Filas por página al empezar (10 si no se indica). */
  pageSize?: number
}

type DataCell<TData extends RowData> = Cell<DataTableFeatures, TData, unknown>

/**
 * Una columna con título de texto es un dato; las de título oculto (acciones, avisos) van al costado.
 */
const isDataCell = <TData extends RowData>(cell: DataCell<TData>) =>
  typeof cell.column.columnDef.header === "string"

/**
 * En el celular, cada fila es un ítem apilado (DESIGN.md, administración): el dato principal arriba, los secundarios
 * en una línea muted (con el nombre de su columna) y las acciones a la derecha. Así no hay desplazamiento horizontal.
 */
function StackedRows<TData extends RowData>({
  rows,
}: {
  rows: Row<DataTableFeatures, TData>[]
}) {
  if (!rows.length) {
    return (
      <p className="rounded-lg border bg-card px-3 py-8 text-center text-sm text-muted-foreground">
        No hay resultados.
      </p>
    )
  }

  return (
    <ul className="divide-y rounded-lg border bg-card">
      {rows.map((row) => {
        const cells = row.getAllCells()
        const [main, ...secondary] = cells.filter(isDataCell)
        const side = cells.filter((cell) => !isDataCell(cell))
        return (
          <li key={row.id} className="flex items-start gap-3 px-3 py-3">
            <div className="min-w-0 flex-1">
              {main && (
                <div className="text-sm font-medium">
                  {flexRender(main.column.columnDef.cell, main.getContext())}
                </div>
              )}
              {secondary.length > 0 && (
                <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
                  {secondary.map((cell) => (
                    <span
                      key={cell.id}
                      className="inline-flex items-center gap-1.5"
                    >
                      {/* Sin el encabezado de la tabla, el nombre de la columna dice qué es cada dato. */}
                      <span className="opacity-70">
                        {String(cell.column.columnDef.header)}
                      </span>
                      {flexRender(
                        cell.column.columnDef.cell,
                        cell.getContext(),
                      )}
                    </span>
                  ))}
                </div>
              )}
            </div>
            {side.length > 0 && (
              <div className="flex shrink-0 items-center gap-1">
                {side.map((cell) => (
                  <span key={cell.id}>
                    {flexRender(cell.column.columnDef.cell, cell.getContext())}
                  </span>
                ))}
              </div>
            )}
          </li>
        )
      })}
    </ul>
  )
}

export function DataTable<TData extends RowData>({
  columns,
  data,
  pageSize = 10,
}: DataTableProps<TData>) {
  const isMobile = useIsMobile()
  const table = useTable({
    features: dataTableFeatures,
    data,
    columns,
    initialState: { pagination: { pageIndex: 0, pageSize } },
  })

  return (
    <div className="flex flex-col gap-4">
      {isMobile ? (
        <StackedRows rows={table.getRowModel().rows} />
      ) : (
        <Table>
          <TableHeader>
            {table.getHeaderGroups().map((headerGroup) => (
              <TableRow key={headerGroup.id} className="hover:bg-transparent">
                {headerGroup.headers.map((header) => {
                  return (
                    <TableHead key={header.id}>
                      {header.isPlaceholder
                        ? null
                        : flexRender(
                            header.column.columnDef.header,
                            header.getContext(),
                          )}
                    </TableHead>
                  )
                })}
              </TableRow>
            ))}
          </TableHeader>
          <TableBody>
            {table.getRowModel().rows.length ? (
              table.getRowModel().rows.map((row) => (
                <TableRow key={row.id}>
                  {row.getAllCells().map((cell) => (
                    <TableCell key={cell.id}>
                      {flexRender(
                        cell.column.columnDef.cell,
                        cell.getContext(),
                      )}
                    </TableCell>
                  ))}
                </TableRow>
              ))
            ) : (
              <TableRow className="hover:bg-transparent">
                <TableCell
                  colSpan={columns.length}
                  className="h-32 text-center text-muted-foreground"
                >
                  No hay resultados.
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      )}

      {table.getPageCount() > 1 && (
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 p-4 border-t bg-muted/20">
          <div className="flex flex-col sm:flex-row sm:items-center gap-4">
            <div className="text-sm text-muted-foreground">
              Mostrando{" "}
              {table.state.pagination.pageIndex *
                table.state.pagination.pageSize +
                1}{" "}
              a{" "}
              {Math.min(
                (table.state.pagination.pageIndex + 1) *
                  table.state.pagination.pageSize,
                data.length,
              )}{" "}
              de{" "}
              <span className="font-medium text-foreground">{data.length}</span>{" "}
              registros
            </div>
            <div className="flex items-center gap-x-2">
              <p className="text-sm text-muted-foreground">Filas por página</p>
              <Select
                value={`${table.state.pagination.pageSize}`}
                onValueChange={(value) => {
                  table.setPageSize(Number(value))
                }}
              >
                <SelectTrigger className="h-8 w-[70px]">
                  <SelectValue placeholder={table.state.pagination.pageSize} />
                </SelectTrigger>
                <SelectContent side="top">
                  {[5, 10, 25, 50].map((pageSize) => (
                    <SelectItem key={pageSize} value={`${pageSize}`}>
                      {pageSize}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>

          <div className="flex items-center gap-x-6">
            <div className="flex items-center gap-x-1 text-sm text-muted-foreground">
              <span>Página</span>
              <span className="font-medium text-foreground">
                {table.state.pagination.pageIndex + 1}
              </span>
              <span>de</span>
              <span className="font-medium text-foreground">
                {table.getPageCount()}
              </span>
            </div>

            <div className="flex items-center gap-x-1">
              <Button
                variant="outline"
                size="sm"
                className="h-8 w-8 p-0"
                onClick={() => table.setPageIndex(0)}
                disabled={!table.getCanPreviousPage()}
              >
                <span className="sr-only">Ir a la primera página</span>
                <ChevronsLeft className="h-4 w-4" />
              </Button>
              <Button
                variant="outline"
                size="sm"
                className="h-8 w-8 p-0"
                onClick={() => table.previousPage()}
                disabled={!table.getCanPreviousPage()}
              >
                <span className="sr-only">Ir a la página anterior</span>
                <ChevronLeft className="h-4 w-4" />
              </Button>
              <Button
                variant="outline"
                size="sm"
                className="h-8 w-8 p-0"
                onClick={() => table.nextPage()}
                disabled={!table.getCanNextPage()}
              >
                <span className="sr-only">Ir a la página siguiente</span>
                <ChevronRight className="h-4 w-4" />
              </Button>
              <Button
                variant="outline"
                size="sm"
                className="h-8 w-8 p-0"
                onClick={() => table.setPageIndex(table.getPageCount() - 1)}
                disabled={!table.getCanNextPage()}
              >
                <span className="sr-only">Ir a la última página</span>
                <ChevronsRight className="h-4 w-4" />
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
