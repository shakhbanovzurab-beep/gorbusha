import { mails } from "./mails";
import { STORE_MAILBOX } from "./scope";
import { storeMails } from "./store-mails";

/** The sample mailbox of the panel this page opened in: the supplier cabinet or the shop platform. */
export const initialMails = STORE_MAILBOX ? storeMails : mails;
