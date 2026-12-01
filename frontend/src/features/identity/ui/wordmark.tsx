import { GorbushaMark } from "@/components/gorbusha-mark";
import { GorbushaName } from "@/components/gorbusha-name";

/** Знак Gorbusha на страницах входа: логотип 32 px и название с заглавными 20 px в одну компактную строку. */
export function Wordmark() {
  return (
    <div className="flex items-center gap-2.5">
      <GorbushaMark className="size-8" />
      <GorbushaName capHeight={20} />
    </div>
  );
}
