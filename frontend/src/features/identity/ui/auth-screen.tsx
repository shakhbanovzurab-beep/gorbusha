import type { ReactNode } from "react";

import { Card } from "@/components/ui/card";

/**
 * Страницы входа, восстановления и сброса пароля: одна карточка по центру экрана. Ни афиши, ни декоративной
 * колонки — человек сразу видит форму.
 */
export function AuthScreen({ children }: { children: ReactNode }) {
  return (
    <main className="flex min-h-dvh items-center justify-center bg-muted/40 px-5 py-10">
      <section className="w-full max-w-sm">
        <Card className="gap-0 px-6 py-7 shadow-sm sm:px-8">{children}</Card>
      </section>
    </main>
  );
}
