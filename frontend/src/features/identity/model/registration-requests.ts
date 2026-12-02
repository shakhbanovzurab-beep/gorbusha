import type {
  CompanyLookupAnswer as ApiCompanyLookupAnswer,
  PendingRegistration as ApiPendingRegistration,
  RegistrationCheckout as ApiRegistrationCheckout,
  RegistrationPayment as ApiRegistrationPayment,
  RegistrationRequest as ApiRegistrationRequest,
  RegistrationStarted as ApiRegistrationStarted,
  RegistrationVerified as ApiRegistrationVerified,
} from "../api/registration-api";
import * as registrationApi from "../api/registration-api";

export type CompanyLookupAnswer = ApiCompanyLookupAnswer;
export type PendingRegistration = ApiPendingRegistration;
export type RegistrationCheckout = ApiRegistrationCheckout;
export type RegistrationPayment = ApiRegistrationPayment;
export type RegistrationRequest = ApiRegistrationRequest;
export type RegistrationStarted = ApiRegistrationStarted;
export type RegistrationVerified = ApiRegistrationVerified;

/**
 * The registration wizard's server calls. The UI reaches them through the model layer, so screens
 * never talk to the transport directly.
 */
export const lookupCompany = (inn: string) => registrationApi.lookupCompany(inn);
export const startRegistration = (body: RegistrationRequest) => registrationApi.startRegistration(body);
export const verifyRegistration = (registrationId: string, code: string) =>
  registrationApi.verifyRegistration(registrationId, code);
export const resendRegistration = (registrationId: string) => registrationApi.resendRegistration(registrationId);
export const pendingRegistration = () => registrationApi.pendingRegistration();
export const startRegistrationPayment = (accountId: string) => registrationApi.startRegistrationPayment(accountId);
export const registrationPayment = (accountId: string) => registrationApi.registrationPayment(accountId);
