import type { StoreSale } from "../domain/sale";

/** Контакты покупателя из Telegram-заявки: имя, телефон, username и адрес. */
export function SaleBuyerContacts({ sale }: { sale: StoreSale }) {
  if (!sale.customerPhone && !sale.customerUsername && !sale.customerAddress) return null;
  const fields = [
    { label: "Имя", value: sale.customer, wide: false },
    { label: "Телефон", value: sale.customerPhone ?? "—", wide: false, numeric: true },
    { label: "Telegram", value: <TelegramLink username={sale.customerUsername} />, wide: false },
    { label: "Адрес", value: sale.customerAddress ?? "—", wide: true },
  ];
  return (
    <section className="flex flex-col gap-2">
      <h3 className="font-medium text-sm">Покупатель</h3>
      <dl className="grid gap-3 rounded-lg border p-3 text-sm sm:grid-cols-2">
        {fields.map((field) => (
          <div key={field.label} className={field.wide ? "min-w-0 sm:col-span-2" : "min-w-0"}>
            <dt className="text-muted-foreground text-xs">{field.label}</dt>
            <dd className={field.numeric ? "tabular-nums" : "break-words"}>{field.value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function TelegramLink({ username }: { username: string | undefined }) {
  if (!username) return <>—</>;
  return (
    <a href={`https://t.me/${username}`} target="_blank" rel="noreferrer" className="text-primary hover:underline">
      @{username}
    </a>
  );
}
