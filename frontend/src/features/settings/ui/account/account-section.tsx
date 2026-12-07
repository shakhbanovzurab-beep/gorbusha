"use client";

import type { Me } from "@/features/identity/domain/session";

import { AvatarEditor } from "./avatar-editor";
import { DeleteAccount } from "./delete-account";
import { Devices } from "./devices";

/** Settings › Account: фото, устройства и удаление — всё из identity (`/v1/me*`). */
export function AccountSection({ me }: { me: Me }) {
  return (
    <div className="flex flex-col gap-6">
      <AvatarEditor me={me} />
      <Devices />
      <DeleteAccount email={me.email} />
    </div>
  );
}
