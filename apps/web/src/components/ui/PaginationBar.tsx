import React from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "./Button";

export interface PaginationBarProps {
  page: number;
  pageSize: number;
  itemCount: number;
  total?: number;
  loading?: boolean;
  onPageChange: (nextPage: number) => void;
}

export const PaginationBar: React.FC<PaginationBarProps> = ({
  page,
  pageSize,
  itemCount,
  total,
  loading = false,
  onPageChange,
}) => {
  const totalPages = total !== undefined ? Math.max(1, Math.ceil(total / pageSize)) : undefined;
  const hasPrev = page > 1;
  const hasNext = totalPages !== undefined ? page < totalPages : itemCount === pageSize;

  if (!hasPrev && !hasNext) return null;

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 pt-2 text-xs text-foreground-muted">
      <span>
        Page <strong className="text-foreground">{page}</strong>
        {totalPages !== undefined ? ` of ${totalPages}` : ""}
        {total !== undefined ? ` · ${total} total` : ""}
      </span>
      <div className="flex items-center gap-2">
        <Button
          variant="outline"
          size="sm"
          disabled={!hasPrev || loading}
          onClick={() => onPageChange(page - 1)}
          className="gap-1"
        >
          <ChevronLeft className="size-3.5" />
          <span>Previous</span>
        </Button>
        <Button
          variant="outline"
          size="sm"
          disabled={!hasNext || loading}
          onClick={() => onPageChange(page + 1)}
          className="gap-1"
        >
          <span>Next</span>
          <ChevronRight className="size-3.5" />
        </Button>
      </div>
    </div>
  );
};
