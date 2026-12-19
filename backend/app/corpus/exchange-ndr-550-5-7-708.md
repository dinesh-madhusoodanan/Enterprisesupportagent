---
repo: MicrosoftDocs/SupportArticles-docs
path: support/exchange/exchange-online/email-delivery/ndr/fix-error-code-550-5-7-708-in-exchange-online.md
version: demo-snapshot-2026-12-18
title: Fix NDR error 550 5.7.708 in Exchange Online
product: Exchange Online
license: CC-BY-4.0
url: https://learn.microsoft.com/troubleshoot/exchange/email-delivery/ndr/fix-error-code-550-5-7-708-in-exchange-online
---
## Symptoms
Outbound messages from Exchange Online bounce with the non-delivery report 550 5.7.708 Service unavailable. Access denied, traffic not accepted from this IP. Senders in the affected tenant cannot deliver external mail while internal mail keeps flowing.

## Cause
The 550 5.7.708 error means Exchange Online Protection rejected outbound traffic because the sending tenant or relay IP has low reputation. This typically affects new tenants, tenants that send through an on-premises relay that is not covered by a verified accepted domain, or tenants recently used to send outbound spam.

## Resolution
1. Confirm every sending domain is a verified accepted domain in the tenant by running `Get-AcceptedDomain | Format-Table Name,DomainName,DomainType`.
2. Review the outbound connector that relays the affected mail by running `Get-OutboundConnector -Identity "<ConnectorName>" | Format-List Name,Enabled,SmartHosts,UseMXRecord,RecipientDomains`.
3. Trace one bounced message to confirm the rejection point by running `Get-MessageTrace -SenderAddress <sender> -StartDate <start> -EndDate <end>`.
4. Check whether the sender was restricted for outbound spam by running `Get-BlockedSenderAddress`.
5. If the relay IP is new or shared, route outbound mail through a connector scoped to your verified domains before retrying delivery.

## Information to collect if the issue persists
Collect the full NDR text including the diagnostic information for administrators, the message trace output for one failed message, the outbound connector configuration, and the public IP address of any on-premises relay.
