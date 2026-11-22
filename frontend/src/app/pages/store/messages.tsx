import { PageMeta } from "@/app/root/page-meta";
import { StoreMessengerScreen } from "@/features/store-messenger/ui/screen";

export function Component() {
  return (
    <>
      <PageMeta title="Сообщения" />
      <StoreMessengerScreen />
    </>
  );
}
