import type { CountryCode } from "../domain/countries";

export const CODE_LENGTH = 6;
export const INN = /^(?:\d{10}|\d{12})$/;
export const TOTAL_STEPS = 5;

export type Kind = "supplier" | "store";
export type Step = "role" | "company" | "details" | "code" | "payment" | "checking";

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
