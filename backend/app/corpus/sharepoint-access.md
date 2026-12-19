---
repo: MicrosoftDocs/SupportArticles-docs
path: support/sharepoint/sites/access-denied-site-locked.md
version: demo-snapshot-2026-12-18
title: Access denied because a SharePoint Online site is locked
product: SharePoint
license: CC-BY-4.0
url: https://learn.microsoft.com/troubleshoot/sharepoint/sites/access-denied-site-locked
---
## Resolution
1. Check the lock state of the site with `Get-SPOSite -Identity <SiteUrl> | Format-List Url,LockState`.
2. If the site is locked with NoAccess and the lock is no longer needed, unlock it with `Set-SPOSite -Identity <SiteUrl> -LockState Unlock`.
