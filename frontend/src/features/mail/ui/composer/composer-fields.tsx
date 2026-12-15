"use client";

import { useState } from "react";

import { useTranslations } from "use-intl";

import { Button } from "@/components/ui/button";

import { composer, useComposer } from "../../model/composer-store";
import { RecipientsField } from "./recipients-field";

/** Кому, копия, скрытая копия и тема. */
export function ComposerFields() {
  const t = useTranslations("mailCompose.compose");
  const body = useComposer((state) => state.body);
  const [copies, setCopies] = useState(body.cc.length > 0 || body.bcc.length > 0);

  return (
    <div className="flex flex-col">
      <div className="relative">
        <RecipientsField
          label={t("to")}
          value={body.to}
          onChange={(to) => composer.edit({ to })}
          autoFocus={body.to.length === 0}
        />
        {copies ? null : (
          <Button variant="ghost" size="xs" className="absolute end-2 top-1.5" onClick={() => setCopies(true)}>
            {t("ccBcc")}
          </Button>
        )}
      </div>
      {copies ? (
        <>
          <RecipientsField label={t("cc")} value={body.cc} onChange={(cc) => composer.edit({ cc })} />
          <RecipientsField label={t("bcc")} value={body.bcc} onChange={(bcc) => composer.edit({ bcc })} />
        </>
      ) : null}
      <input
        value={body.subject}
        onChange={(event) => composer.edit({ subject: event.currentTarget.value })}
        placeholder={t("subject")}
        aria-label={t("subject")}
        dir="auto"
        maxLength={1000}
        className="border-b bg-transparent px-3 py-2 text-sm outline-none"
      />
    </div>
  );
}
