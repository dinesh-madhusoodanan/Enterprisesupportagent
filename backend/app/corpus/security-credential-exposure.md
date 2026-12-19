---
repo: MicrosoftDocs/azure-docs
path: articles/active-directory/develop/howto-create-service-principal-portal.md
version: demo-snapshot-2026-12-18
title: Respond to an exposed application client secret
product: Security
license: CC-BY-4.0
url: https://learn.microsoft.com/entra/identity-platform/howto-create-service-principal-portal
---
## Rotate an exposed client secret
If an application client secret was shared outside a secure channel, treat it as compromised. Add a new client secret to the app registration, update the application to use it, then delete the exposed secret.

## Revoke active sessions
For a user account whose credentials were exposed, revoke refresh tokens with `Revoke-MgUserSignInSession -UserId <user>` and require a password reset at next sign-in.
