---
repo: MicrosoftDocs/SupportArticles-docs
path: support/entra/entra-id/app-integration/error-code-aadsts50058-silent-sign-in.md
version: demo-snapshot-2026-12-18
title: Error AADSTS50058 - a silent sign-in request was sent but no user is signed in
product: Entra ID
license: CC-BY-4.0
url: https://learn.microsoft.com/troubleshoot/entra/entra-id/app-integration/error-code-aadsts50058-silent-sign-in
---
## Symptoms
Users receive AADSTS50058 when an application attempts silent single sign-on and no valid session is found. When many users across different tenants in the same region report AADSTS50058 at the same time, treat it as a possible service-side sign-in incident rather than a client issue.

## Cause
AADSTS50058 means a silent sign-in request was sent but no signed-in user session was found, either because session cookies were not sent or because the session service could not validate the session.

## Resolution
1. Check the Microsoft 365 Service health dashboard for an active sign-in advisory in the affected region.
2. Pull the failing sign-in events with `Get-MgAuditLogSignIn -Filter "status/errorCode eq 50058" -Top 50` and note the correlation ID and timestamp of each failure.
3. If the failures are limited to one application, confirm the app sends prompt=login when no session exists.

## Information to collect if the issue persists
Collect the correlation ID, timestamp in UTC, affected region, and the count of affected users for at least three failed sign-ins.
