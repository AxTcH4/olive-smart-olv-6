"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Leaf, LogIn } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { ContractNotice, ErrorAlert, Field } from "@/components/common";
import { DemoBanner } from "@/components/layout/demo-banner";
import { useSession } from "@/components/layout/session";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { API_MODE } from "@/lib/config";
import { loginSchema } from "@/lib/validation";

export function LoginPage() {
  const router = useRouter();
  const session = useSession();
  const [failure, setFailure] = useState<unknown>();
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm({ resolver: zodResolver(loginSchema), defaultValues: { email: "", password: "" } });

  const submit = handleSubmit(async ({ email, password }) => {
    setFailure(undefined);
    try {
      await api.auth.login(email, password);
      reset();
      session.refresh();
      router.push("/parcelles");
    } catch (error) {
      setFailure(error);
    }
  });

  return (
    <div className="flex min-h-dvh flex-col">
      <DemoBanner />
      <main className="flex flex-1 items-center justify-center p-4">
        <Card className="w-full max-w-md">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-xl">
              <Leaf className="size-5 text-primary" /> Connexion à OliveSmart
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {!api.supports.login ? (
              <>
                <ContractNotice>
                  Le flux de connexion OAuth 2.0 / JWT n’est pas encore défini. Aucune demande de
                  connexion n’est envoyée.
                </ContractNotice>
                <Button
                  variant="outline"
                  onClick={() => {
                    session.refresh();
                    router.push("/parcelles");
                  }}
                >
                  Vérifier la session
                </Button>
              </>
            ) : (
              <form onSubmit={submit} noValidate className="space-y-4">
                <Field label="Adresse électronique" error={errors.email?.message}>
                  <Input type="email" autoComplete="username" {...register("email")} />
                </Field>
                <Field label="Mot de passe" error={errors.password?.message}>
                  <Input type="password" autoComplete="current-password" {...register("password")} />
                </Field>
                {failure ? <ErrorAlert error={failure} /> : null}
                <Button type="submit" className="w-full" disabled={isSubmitting}>
                  <LogIn /> Se connecter
                </Button>
                {API_MODE === "mock" && (
                  <p className="rounded-md bg-muted p-3 text-xs text-muted-foreground">
                    Comptes de démonstration (mot de passe libre) :<br />
                    <strong>agriculteur@olivesmart.demo</strong> (USER)
                    <br />
                    <strong>admin@olivesmart.demo</strong> (ADMIN)
                  </p>
                )}
              </form>
            )}
          </CardContent>
        </Card>
      </main>
    </div>
  );
}
