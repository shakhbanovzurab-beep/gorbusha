import type { MailAccount, Recipient } from "../domain/mail";
import { STORE_MAILBOX } from "./scope";

export const arhamKhan: Recipient = {
  name: "Arham Khan",
  email: "arham@lumen.so",
};

export const weblabsStudio: Recipient = {
  name: "Weblabs Studio",
  email: "contact@weblabs.studio",
};

const appAccounts: MailAccount[] = [
  {
    id: 1,
    name: "Arham Khan",
    email: "arham@lumen.so",
  },
  {
    id: 2,
    name: "Weblabs Studio",
    email: "contact@weblabs.studio",
  },
];

const storeAccounts: MailAccount[] = [
  {
    id: 1,
    name: "ТехноМир",
    email: "hello@technomir.ru",
  },
];

/** The mailbox owner of the panel this page opened in. */
export const accounts = STORE_MAILBOX ? storeAccounts : appAccounts;
