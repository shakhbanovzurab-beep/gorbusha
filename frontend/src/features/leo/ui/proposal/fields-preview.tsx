import { CardContent } from "@/components/ui/card";

/**
 * Что именно сделает действие: поля (кому, тема, когда) и, если есть, текст — как его посчитал сервер. Человек
 * подтверждает то, что прочитал, поэтому ничего не обрезано: длинное переносится, а прокручивает его карточка.
 */
export function FieldsPreview({ fields, body }: { fields: { label: string; value: string }[]; body: string | null }) {
  return (
    <CardContent className="flex flex-col gap-3">
      {fields.length > 0 ? (
        <dl className="divide-y rounded-xl border bg-muted/30 text-sm">
          {fields.map((field) => (
            <div key={field.label} className="grid grid-cols-[minmax(0,2fr)_minmax(0,3fr)] gap-3 px-3 py-2">
              <dt className="wrap-anywhere text-muted-foreground">{field.label}</dt>
              <dd className="wrap-anywhere whitespace-pre-wrap font-medium" dir="auto">
                {field.value}
              </dd>
            </div>
          ))}
        </dl>
      ) : null}
      {body ? (
        <p
          dir="auto"
          className="wrap-anywhere whitespace-pre-wrap rounded-xl border bg-muted/30 px-3 py-2 text-sm leading-relaxed"
        >
          {body}
        </p>
      ) : null}
    </CardContent>
  );
}
