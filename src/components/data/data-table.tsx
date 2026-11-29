"use client";

import * as React from "react";
import { ArrowDown, ArrowUp, ChevronsUpDown } from "lucide-react";

import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "@/lib/utils";

export interface Column<T> {
  key: string;
  header: string;
  align?: "left" | "right" | "center";
  sortable?: boolean;
  sortValue?: (row: T) => string | number;
  render: (row: T) => React.ReactNode;
  className?: string;
  headerClassName?: string;
  hideBelow?: "md" | "lg" | "xl";
}

export interface SortState {
  key: string;
  direction: "asc" | "desc";
}

const HIDE_CLASS: Record<NonNullable<Column<unknown>["hideBelow"]>, string> = {
  md: "hidden md:table-cell",
  lg: "hidden lg:table-cell",
  xl: "hidden xl:table-cell",
};

function alignClass(align: Column<unknown>["align"]): string {
  if (align === "right") return "text-right";
  if (align === "center") return "text-center";
  return "text-left";
}

export function DataTable<T>({
  columns,
  rows,
  getRowKey,
  initialSort,
  empty,
  onRowClick,
  activeRowKey,
  dense = false,
  footer,
}: {
  columns: Column<T>[];
  rows: T[];
  getRowKey: (row: T) => string;
  initialSort?: SortState;
  empty?: React.ReactNode;
  onRowClick?: (row: T) => void;
  activeRowKey?: string;
  dense?: boolean;
  footer?: React.ReactNode;
}) {
  const [sort, setSort] = React.useState<SortState | undefined>(initialSort);

  const sorted = React.useMemo(() => {
    if (!sort) return rows;
    const column = columns.find((item) => item.key === sort.key);
    if (!column?.sortValue) return rows;
    const value = column.sortValue;
    return [...rows].sort((a, b) => {
      const left = value(a);
      const right = value(b);
      if (typeof left === "number" && typeof right === "number") {
        return sort.direction === "asc" ? left - right : right - left;
      }
      const comparison = String(left).localeCompare(String(right));
      return sort.direction === "asc" ? comparison : -comparison;
    });
  }, [rows, sort, columns]);

  function toggleSort(key: string) {
    setSort((current) => {
      if (current?.key === key) {
        return { key, direction: current.direction === "asc" ? "desc" : "asc" };
      }
      return { key, direction: "desc" };
    });
  }

  if (rows.length === 0) {
    return <>{empty}</>;
  }

  return (
    <div className="w-full overflow-x-auto">
      <Table>
        <TableHeader>
          <TableRow className="border-border hover:bg-transparent">
            {columns.map((column) => {
              const isSorted = sort?.key === column.key;
              const ariaSort = isSorted
                ? sort?.direction === "asc"
                  ? "ascending"
                  : "descending"
                : "none";
              return (
                <TableHead
                  key={column.key}
                  aria-sort={ariaSort}
                  className={cn(
                    "h-9 whitespace-nowrap px-3 text-[10px] font-medium uppercase tracking-[0.08em] text-muted-foreground",
                    alignClass(column.align),
                    column.hideBelow ? HIDE_CLASS[column.hideBelow] : "",
                    column.headerClassName,
                  )}
                >
                  {column.sortable ? (
                    <button
                      type="button"
                      onClick={() => toggleSort(column.key)}
                      className={cn(
                        "inline-flex items-center gap-1 rounded-sm transition-colors hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/60 focus-visible:outline-none",
                        column.align === "right" ? "flex-row-reverse" : "",
                        isSorted ? "text-foreground" : "",
                      )}
                    >
                      {column.header}
                      {isSorted ? (
                        sort?.direction === "asc" ? (
                          <ArrowUp className="size-3" aria-hidden />
                        ) : (
                          <ArrowDown className="size-3" aria-hidden />
                        )
                      ) : (
                        <ChevronsUpDown className="size-3 opacity-40" aria-hidden />
                      )}
                    </button>
                  ) : (
                    column.header
                  )}
                </TableHead>
              );
            })}
          </TableRow>
        </TableHeader>
        <TableBody>
          {sorted.map((row) => {
            const key = getRowKey(row);
            const clickable = Boolean(onRowClick);
            return (
              <TableRow
                key={key}
                data-state={activeRowKey === key ? "selected" : undefined}
                onClick={onRowClick ? () => onRowClick(row) : undefined}
                onKeyDown={
                  onRowClick
                    ? (event) => {
                        if (event.key === "Enter" || event.key === " ") {
                          event.preventDefault();
                          onRowClick(row);
                        }
                      }
                    : undefined
                }
                tabIndex={clickable ? 0 : undefined}
                role={clickable ? "button" : undefined}
                className={cn(
                  "border-border/70 transition-colors hover:bg-white/[0.03]",
                  dense ? "[&>td]:py-1.5" : "[&>td]:py-2.5",
                  clickable ? "cursor-pointer focus-visible:bg-white/[0.04] focus-visible:outline-none" : "",
                  activeRowKey === key ? "bg-white/[0.04]" : "",
                )}
              >
                {columns.map((column) => (
                  <TableCell
                    key={column.key}
                    className={cn(
                      "px-3 text-[13px]",
                      alignClass(column.align),
                      column.hideBelow ? HIDE_CLASS[column.hideBelow] : "",
                      column.className,
                    )}
                  >
                    {column.render(row)}
                  </TableCell>
                ))}
              </TableRow>
            );
          })}
        </TableBody>
        {footer ? (
          <tfoot className="border-t border-border text-xs text-muted-foreground">
            {footer}
          </tfoot>
        ) : null}
      </Table>
    </div>
  );
}
