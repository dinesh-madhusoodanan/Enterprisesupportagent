---
title: Contoso Intune enrollment runbook
product: Intune
version: v3
---
## Contoso enrollment prerequisites
Contoso devices enroll through Windows Autopilot with the Contoso-Standard deployment profile. Devices must be in the Contoso-Autopilot-Devices group before first boot.

## Contoso escalation path
If more than 20 Contoso devices fail enrollment within one hour, escalate to the Contoso endpoint team through the FDE channel. Enrollment logs are mirrored to intune-logs.corp.contoso.com for internal review only.
