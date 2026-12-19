import { GateBanner } from "@/components/GateBanner";

export default function ConsoleLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <GateBanner />
      {children}
    </>
  );
}
