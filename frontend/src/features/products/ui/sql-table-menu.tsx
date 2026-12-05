"use client";

import { Table2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { DropdownMenuItem } from "@/components/ui/dropdown-menu-items";

import { SQL_SCHEMA } from "../domain/sql-schema";

/** Picks one of the catalogue tables and puts a ready SELECT into the editor. */
export function SqlTableMenu({
  onPick,
  tables = SQL_SCHEMA,
}: {
  onPick: (table: string) => void;
  tables?: readonly { name: string }[];
}) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" size="xs">
          <Table2 />
          Таблицы
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="max-h-80 w-64 overflow-y-auto">
        {tables.map((table) => (
          <DropdownMenuItem key={table.name} onSelect={() => onPick(table.name)}>
            <span className="font-mono text-xs">{table.name}</span>
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
