---
repo: MicrosoftDocs/SupportArticles-docs
path: support/microsoft-365/teams/teams-administration/resolve-sign-in-errors.md
version: demo-snapshot-2026-12-18
title: Resolve sign-in errors in Microsoft Teams
product: Teams
license: CC-BY-4.0
url: https://learn.microsoft.com/troubleshoot/microsoftteams/teams-sign-in/resolve-sign-in-errors
---
## Resolution
1. Confirm the user is enabled for Teams by running `Get-CsOnlineUser -Identity <user> | Format-List DisplayName,Enabled,TeamsUpgradeEffectiveMode`.
2. Clear the Teams client cache and sign in again.
3. Check the Entra ID sign-in logs for the error code returned during Teams sign-in.
