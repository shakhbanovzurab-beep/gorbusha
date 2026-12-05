import type { CountryCode } from "../domain/countries";

export const CODE_LENGTH = 6;
export const INN = /^(?:\d{10}|\d{12})$/;
export const TOTAL_STEPS = 4;

/** Only a shop registers itself; a supplier account is opened by the operator. */
export type Kind = "store";
export type Step = "company" | "details" | "code" | "payment" | "checking";

export interface Details {
  fullName: string;
  email: string;
  password: string;
  phone: string;
  country: CountryCode;
  consents: { personalData: boolean; crossBorder: boolean; marketing: boolean };
}

export const START: Details = {
  fullName: "",
  email: "",
  password: "",
  phone: "",
  country: "RU",
  consents: { personalData: false, crossBorder: false, marketing: false },
};
