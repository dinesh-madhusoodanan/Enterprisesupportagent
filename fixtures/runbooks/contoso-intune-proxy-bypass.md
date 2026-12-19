---
title: Contoso Intune proxy bypass for enrollment
product: Intune
version: v1
---
## Proxy bypass for Intune enrollment
Contoso routes device traffic through an authenticated web proxy. Intune enrollment fails with error 0x80180014 or stalls at account setup when the proxy intercepts enrollment traffic.

## Resolution
1. Add the Intune enrollment endpoints enrollment.manage.microsoft.com and enterpriseenrollment.manage.microsoft.com to the proxy bypass list.
2. Exclude the Intune endpoints from TLS inspection on the proxy.
3. Run `dsregcmd /status` on an affected device to confirm the MDM URLs are populated, then restart enrollment.
