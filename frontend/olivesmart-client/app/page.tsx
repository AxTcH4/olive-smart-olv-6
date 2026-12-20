import { redirect } from "next/navigation";

// A redirect has no instant UI to validate.
export const instant = false;

export default function Home() {
  redirect("/parcelles");
}
