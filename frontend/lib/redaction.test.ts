import { describe, expect, it } from "vitest";
import { redactSecrets } from "./redaction";

const cases: Record<string, string> = {
  password: "Password: Hunter2-Corp!",
  connection: "Server=tcp:fab.database.windows.net;Database=fin;User ID=svc;Password=S3cr3t!Pass;",
  storage: "DefaultEndpointsProtocol=https;AccountName=fab;AccountKey=abcDEF123ghiJKL456+/==;",
  entraSecret: "Xy48Q~fakeFakeFake0123456789abcdEFGHijkl",
  kvSecret: "client_secret=SuperSecretValue123",
  apiKey: "sk-ant-api03-abcdefghijklmnopqrstuvwxyz0123456789",
  aws: "AKIAIOSFODNN7EXAMPLE",
  jwt: "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U",
};
const raw = ["Hunter2-Corp!", "S3cr3t!Pass", "abcDEF123ghiJKL456", "fakeFakeFake0123456789", "SuperSecretValue123",
  "abcdefghijklmnopqrstuvwxyz0123456789", "AKIAIOSFODNN7EXAMPLE", "dozjgNryP4J3jVmNHl0w5N"];

describe("redactSecrets", () => {
  it("masks every secret pattern", () => {
    for (const [name, value] of Object.entries(cases)) {
      const r = redactSecrets(`log: ${value} end`);
      expect(r.findings.length, name).toBeGreaterThan(0);
      expect(r.text, name).toContain("[REDACTED:");
    }
    const all = redactSecrets(Object.values(cases).join(" ")).text;
    for (const v of raw) expect(all).not.toContain(v);
  });

  it("keeps diagnostics such as error codes and correlation ids", () => {
    const text = "NDR 550 5.7.708 correlation 3b1f9c2e-7d44-4b8a-a1c2-9f0e8d7c6b5a AADSTS50058 0x80180014";
    expect(redactSecrets(text)).toEqual({ text, findings: [] });
  });

  it("is idempotent on already-masked text", () => {
    const once = redactSecrets(cases.password).text;
    expect(redactSecrets(once).findings).toHaveLength(0);
  });
});
