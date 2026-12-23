import type { ReactNode } from "react";

import type { StoreSale } from "../domain/sale";

/** Контакты покупателя из Telegram-заявки: имя, телефон, username и адрес. По телефону можно сразу позвонить. */
export function SaleBuyerContacts({ sale }: { sale: StoreSale }) {
  const { customerPhone: phone, customerUsername: username, customerAddress: address } = sale;
  if (!phone && !username && !address) return null;
  return (
    <section className="flex flex-col gap-2">
      <h3 className="font-medium text-sm">Покупатель</h3>
      {/* На телефоне — строки «подпись — значение», на широкой карточке — две колонки. */}
      <dl className="grid divide-y rounded-xl border text-sm sm:grid-cols-2 sm:gap-3 sm:divide-y-0 sm:p-3">
        <Contact label="Имя">{sale.customer}</Contact>
        <Contact label="Телефон">
          {phone ? (
            <a href={`tel:${phone.replace(/[^\d+]/g, "")}`} className={`${LINK} tabular-nums`}>
              {phone}
            </a>
          ) : null}
        </Contact>
        <Contact label="Telegram">
          {username ? (
            <a href={`https://t.me/${username}`} target="_blank" rel="noreferrer" className={LINK}>
              @{username}
            </a>
          ) : null}
        </Contact>
        <Contact label="Адрес">{address}</Contact>
      </dl>
    </section>
  );
}

/** Ссылка занимает всю высоту строки: по ней удобно попасть пальцем. */
const LINK = "font-medium text-primary underline-offset-4 hover:underline max-sm:-my-3 max-sm:block max-sm:py-3";

function Contact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex min-w-0 items-baseline justify-between gap-6 px-3 py-3 sm:block sm:p-0">
      <dt className="shrink-0 text-muted-foreground text-xs">{label}</dt>
      <dd className="min-w-0 break-words text-end sm:text-start">{children || "—"}</dd>
    </div>
  );
}
