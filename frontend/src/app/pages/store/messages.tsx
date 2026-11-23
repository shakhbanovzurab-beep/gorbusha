import { PageMeta } from "@/app/root/page-meta";
import { MessengerScreen } from "@/features/messenger/ui/messenger-screen";

/** The store's messages are the same account conversations as the supplier's. */
export function Component() {
  return (
    <>
      <PageMeta title="Сообщения" />
      <MessengerScreen />
    </>
  );
}
