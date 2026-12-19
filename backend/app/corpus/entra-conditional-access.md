---
repo: MicrosoftDocs/azure-docs
path: articles/active-directory/conditional-access/troubleshoot-conditional-access.md
version: demo-snapshot-2026-12-18
title: Troubleshoot sign-in problems with Conditional Access
product: Entra ID
license: CC-BY-4.0
url: https://learn.microsoft.com/entra/identity/conditional-access/troubleshoot-conditional-access
---
## Identify the blocking policy
When a Conditional Access policy blocks sign-in, the sign-in log entry lists the policy name and result under Conditional Access. List the tenant policies with `Get-MgIdentityConditionalAccessPolicy | Format-Table DisplayName,State`.

## Use the What If tool
Use the Conditional Access What If tool to evaluate which policies apply to a user, app, location, and device platform before changing a policy.

## Resolution
1. Open the failed sign-in event and record the policy that returned Failure.
2. Run the What If tool with the same user, app, and location to confirm the policy applies.
3. Adjust the named location or exclusion group of that policy, then retest sign-in.
