import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

export type CompanyLookupAnswer = components["schemas"]["CompanyLookupAnswer"];
export type RegistrationRequest = components["schemas"]["RegistrationRequest"];
export type RegistrationStarted = components["schemas"]["RegistrationStartedResponse"];
export type RegistrationVerified = components["schemas"]["AccountCreatedResponse"];
export type RegistrationCheckout = components["schemas"]["CheckoutResponse"];
export type RegistrationPayment = components["schemas"]["PaymentView"];
export type PendingRegistration = components["schemas"]["PendingView"];

/** The company behind an INN, as DaData returns it; the form shows the facts for confirmation. */
export function lookupCompany(inn: string): Promise<CompanyLookupAnswer> {
  return dataOf(apiClient.GET("/v1/auth/register/company", { params: { query: { inn } } }));
}

/** Mail the six-digit code to the work address. */
export function startRegistration(body: RegistrationRequest): Promise<RegistrationStarted> {
  return dataOf(apiClient.POST("/v1/auth/register", { body }));
}

/** The code from the email: the account is created pending payment and the person is signed in. */
export function verifyRegistration(registrationId: string, code: string): Promise<RegistrationVerified> {
  return dataOf(
    apiClient.POST("/v1/auth/register/verify", {
      body: { registration_id: registrationId, code },
    }),
  );
}

/** Another code for the same registration; the server says when the next one is allowed. */
export function resendRegistration(registrationId: string): Promise<RegistrationStarted> {
  return dataOf(apiClient.POST("/v1/auth/register/resend", { body: { registration_id: registrationId } }));
}

/** The owner's pending account, so a returning person can finish its payment. */
export function pendingRegistration(): Promise<PendingRegistration> {
  return dataOf(apiClient.GET("/v1/billing/registration/pending"));
}

/** Start the 5 000 ₽ invoice and open the T-Bank page. */
export function startRegistrationPayment(accountId: string): Promise<RegistrationCheckout> {
  return dataOf(apiClient.POST("/v1/billing/registration/checkout", { body: { account_id: accountId } }));
}

/** The latest invoice of the pending account. */
export function registrationPayment(accountId: string): Promise<RegistrationPayment> {
  return dataOf(
    apiClient.GET("/v1/billing/registration/payment", {
      params: { query: { account_id: accountId } },
    }),
  );
}
