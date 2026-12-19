/** Sample content for the demo flows (S-1 customer submission, S-8 runbook upload). */
export const S1_SAMPLE = {
  title: "Finance mail to customers bouncing with 550 5.7.708",
  product: "Exchange Online",
  description:
    "Since this morning every invoice email our finance mailbox sends to external customers bounces. " +
    "The NDR says 550 5.7.708 Service unavailable. Access denied, traffic not accepted from this IP. " +
    "We send through our on-premises relay connector.",
  businessImpact: "Our finance team cannot send invoices to customers before the month-end close.",
  logs:
    "Remote Server returned '550 5.7.708 Service unavailable. Access denied, traffic not accepted from this IP.'\n" +
    "Relay config: Server=relay01.fabrikam.local;Port=25;User=svc-relay;Password=Fabr1kam!Relay2026",
};

export const PROXY_RUNBOOK = `## Proxy bypass for Intune enrollment
Contoso routes device traffic through an authenticated web proxy. Intune enrollment fails with error 0x80180014 or stalls at account setup when the proxy intercepts enrollment traffic.

## Resolution
1. Add the Intune enrollment endpoints enrollment.manage.microsoft.com and enterpriseenrollment.manage.microsoft.com to the proxy bypass list.
2. Exclude the Intune endpoints from TLS inspection on the proxy.
3. Run \`dsregcmd /status\` on an affected device to confirm the MDM URLs are populated, then restart enrollment.`;
