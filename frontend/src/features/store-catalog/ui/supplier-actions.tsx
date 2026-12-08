"use client";

import { Boxes, MessageSquare } from "lucide-react";

import { Button } from "@/components/ui/button";
import { ComplaintButton } from "@/features/complaints/ui/complaint-button";
import { Link } from "@/lib/navigation";

/** The two ways to move from the partner card to work with them. */
export function SupplierActions({ supplierId, supplierName }: { supplierId: string; supplierName: string }) {
  return (
    <div className="sticky bottom-0 flex flex-col gap-2 border-t bg-background p-4">
      <div className="grid grid-cols-2 gap-2">
        <Button asChild variant="outline" className="w-full">
          <Link href={`/store/messages?chat=${supplierId}`}>
            <MessageSquare />
            Написать
          </Link>
        </Button>
        <ComplaintButton className="w-full" targetType="supplier" targetId={supplierId} targetName={supplierName} />
      </div>
      <Button asChild className="w-full">
        <Link href={`/store/products?supplier=${supplierId}`}>
          <Boxes />
          Смотреть товары
        </Link>
      </Button>
    </div>
  );
}
