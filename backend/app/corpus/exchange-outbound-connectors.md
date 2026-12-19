---
repo: MicrosoftDocs/microsoft-365-docs
path: microsoft-365/exchange/mail-flow/use-connectors-to-configure-mail-flow.md
version: demo-snapshot-2026-12-18
title: Configure mail flow using connectors in Exchange Online
product: Exchange Online
license: CC-BY-4.0
url: https://learn.microsoft.com/exchange/mail-flow-best-practices/use-connectors-to-configure-mail-flow/use-connectors-to-configure-mail-flow
---
## Outbound connectors
An outbound connector controls how Exchange Online routes mail to partner organizations or to an on-premises server. View connector settings with `Get-OutboundConnector -Identity "<ConnectorName>"`.

## Change an outbound connector
Update the smart host and routing of an existing connector with `Set-OutboundConnector -Identity "<ConnectorName>" -SmartHosts <host> -UseMXRecord $false`. Scope a connector to specific recipient domains with `Set-OutboundConnector -Identity "<ConnectorName>" -RecipientDomains <domain>`. Require TLS by setting `Set-OutboundConnector -Identity "<ConnectorName>" -TlsSettings EncryptionOnly`.

## Validate a connector
Run `Validate-OutboundConnector -Identity "<ConnectorName>" -Recipients <address>` to send a test message through the connector and confirm delivery. Validation results appear in the connector properties.
