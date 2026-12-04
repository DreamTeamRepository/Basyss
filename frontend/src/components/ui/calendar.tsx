import { ChevronLeft, ChevronRight } from "lucide-react"
import type * as React from "react"
import { DayPicker, getDefaultClassNames } from "react-day-picker"
import { es } from "react-day-picker/locale"

import { buttonVariants } from "@/components/ui/button"
import { cn } from "@/lib/utils"

function Calendar({
  className,
  classNames,
  showOutsideDays = true,
  ...props
}: React.ComponentProps<typeof DayPicker>) {
  const defaults = getDefaultClassNames()
  return (
    <DayPicker
      locale={es}
      showOutsideDays={showOutsideDays}
      className={cn("p-3 [--cell:--spacing(9)]", className)}
      classNames={{
        root: cn("w-fit", defaults.root),
        months: "relative flex flex-col gap-4",
        month: "flex w-full flex-col gap-3",
        nav: "absolute inset-x-0 top-0 flex items-center justify-between",
        button_previous: cn(
          buttonVariants({ variant: "ghost", size: "icon" }),
          "size-(--cell) aria-disabled:opacity-40",
        ),
        button_next: cn(
          buttonVariants({ variant: "ghost", size: "icon" }),
          "size-(--cell) aria-disabled:opacity-40",
        ),
        month_caption:
          "flex h-(--cell) items-center justify-center px-(--cell) text-sm font-semibold capitalize",
        dropdowns: "flex items-center gap-1.5 text-sm font-semibold capitalize",
        dropdown_root:
          "relative rounded-md border border-input shadow-xs has-focus:border-ring has-focus:ring-[3px] has-focus:ring-ring/50",
        dropdown: "absolute inset-0 cursor-pointer opacity-0",
        caption_label: cn(
          "select-none capitalize",
          props.captionLayout?.startsWith("dropdown")
            ? "flex h-8 items-center gap-1 rounded-md pr-1.5 pl-2 [&>svg]:size-3.5 [&>svg]:text-muted-foreground"
            : "",
        ),
        month_grid: "w-full border-collapse",
        weekdays: "flex",
        weekday:
          "w-(--cell) text-[0.8rem] font-medium uppercase text-muted-foreground",
        week: "mt-1 flex w-full",
        day: "relative size-(--cell) p-0 text-center text-sm",
        day_button: cn(
          buttonVariants({ variant: "ghost" }),
          "size-(--cell) p-0 font-normal tabular-nums aria-selected:opacity-100",
        ),
        selected:
          "[&>button]:bg-primary [&>button]:text-primary-foreground [&>button]:hover:bg-primary [&>button]:hover:text-primary-foreground",
        today: "[&>button]:font-bold [&>button]:text-primary",
        outside: "text-muted-foreground/60",
        disabled: "pointer-events-none opacity-40",
        hidden: "invisible",
        ...classNames,
      }}
      components={{
        Chevron: ({ orientation, className: chevronClass }) =>
          orientation === "left" ? (
            <ChevronLeft className={cn("size-4", chevronClass)} />
          ) : orientation === "right" ? (
            <ChevronRight className={cn("size-4", chevronClass)} />
          ) : (
            <ChevronRight className={cn("size-4 rotate-90", chevronClass)} />
          ),
      }}
      {...props}
    />
  )
}

export { Calendar }
