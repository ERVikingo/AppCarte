import { Guscio } from "@/components/Guscio";

// Le pagine dell'app: barra laterale su PC, barra in basso su telefono.
export default function LayoutApp({ children }: { children: React.ReactNode }) {
  return <Guscio>{children}</Guscio>;
}
