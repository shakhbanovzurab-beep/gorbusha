# 0085 — The operator creates a supplier login

- **Status:** accepted by the owner on 2026-12-05.
- **Context:** suppliers do not register themselves (ADR 0084). The operator needs to open a
  supplier account with an email login and a password from the admin panel.

## Decision

1. `POST /v1/admin/suppliers` is an admin-session route. It takes the email, password,
   contact name, company name and data home.
2. The route creates a verified person (`email_verified_at` set), records the personal-data
   and cross-border consents with source `migration`, and creates an **active** supplier
   account with its owner membership, supplier profile and mailbox. No email code is sent;
   the operator hands the password over.
3. The email must be free in the directory; a taken address is `409 email_registered`.
4. The account is created in one transaction with the person, so a failure leaves neither a
   half-created person nor an orphan account. The directory claim is released on failure.
5. The admin panel gets a «Добавить поставщика» dialog on the Users screen. The operator
   chooses the data home; the default is Russia.

## Consequences

- New route, service and dialog; no migration.
- The created person can sign in immediately and change the password through the normal
  password reset. The operator-created account is active without a payment step; billing's
  plan can be attached later.
