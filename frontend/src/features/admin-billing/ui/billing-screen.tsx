import { Suspense } from "react";

import { BillingOverview } from "./billing-overview";
import { TransactionsCard, TransactionsCardSkeleton } from "./transactions-card";

export function BillingScreen() {
  return (
    <div className="flex flex-col gap-4">
      <h1 className="sr-only">Финансы и биллинг</h1>
      <BillingOverview />
      {/* The table reads its filters from the URL, which is only known in the browser. */}
      <Suspense fallback={<TransactionsCardSkeleton />}>
        <TransactionsCard />
      </Suspense>
    </div>
  );
}
