"use client";

import { useEffect, useId, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { signIn, useSession } from "next-auth/react";

import { requestAuthCode } from "@/lib/api";
import { sanitizeAdminCallbackUrl } from "@/lib/protected-routes";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { ShieldIcon } from "@/components/icons";

type AccessStep = "email" | "code";

export function AdminAccessPanel() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { data: session, status } = useSession();
  const callbackUrl = sanitizeAdminCallbackUrl(searchParams.get("callbackUrl"));
  const emailHintId = useId();
  const codeHintId = useId();

  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [requesting, setRequesting] = useState(false);
  const [signingIn, setSigningIn] = useState(false);
  const [step, setStep] = useState<AccessStep>("email");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (status === "authenticated" && session?.user?.isAdmin) {
      router.replace(callbackUrl);
    }
  }, [callbackUrl, router, session, status]);

  async function handleRequestCode() {
    setRequesting(true);
    setError(null);
    setMessage(null);
    try {
      const response = await requestAuthCode({ email });
      setStep("code");
      setMessage(response.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo solicitar el codigo.");
    } finally {
      setRequesting(false);
    }
  }

  async function handleSignIn() {
    setSigningIn(true);
    setError(null);
    setMessage(null);
    try {
      const result = await signIn("credentials", {
        email,
        code,
        redirect: false,
        callbackUrl,
      });
      if (result?.error) {
        setError("Codigo invalido o acceso no autorizado.");
        return;
      }
      router.replace(callbackUrl);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo iniciar sesion.");
    } finally {
      setSigningIn(false);
    }
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (step === "email") {
      await handleRequestCode();
      return;
    }
    await handleSignIn();
  }

  return (
    <section className="mx-auto flex min-h-[70vh] max-w-5xl items-center justify-center px-4 py-10 sm:px-6">
      <div className="grid w-full gap-6 lg:grid-cols-[1.15fr_0.85fr]">
        <Card variant="default" padding="lg" className="space-y-6 overflow-hidden">
          <div className="inline-flex h-14 w-14 items-center justify-center rounded-[1.35rem] border border-accent/24 bg-accent/10 text-accent">
            <ShieldIcon size={26} />
          </div>
          <div className="space-y-3">
            <p className="text-xs font-semibold uppercase tracking-[0.28em] text-accent/80">Acceso Privado</p>
            <h1 className="max-w-2xl text-3xl font-semibold leading-tight text-text-primary sm:text-4xl">
              Entra al area admin con un flujo corto, claro y seguro.
            </h1>
            <p className="max-w-xl text-sm leading-6 text-text-secondary">
              Ajustes, observabilidad, evaluacion y carga manual quedan protegidos. Solo los correos en allowlist
              pueden pedir codigo y entrar.
            </p>
          </div>
          <div className="grid gap-3 text-sm text-text-secondary sm:grid-cols-2">
            <Card padding="sm" className="min-h-[132px]">
              <div className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-accent/20 bg-accent/10 text-xs font-semibold text-accent">
                1
              </div>
              <p className="mt-3 font-semibold text-text-primary">Solicita el codigo</p>
              <p className="mt-1 leading-6">Introduce tu email allowlisted. Si esta autorizado, el codigo llega en segundos.</p>
            </Card>
            <Card padding="sm" className="min-h-[132px]">
              <div className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-accent/20 bg-accent/10 text-xs font-semibold text-accent">
                2
              </div>
              <p className="mt-3 font-semibold text-text-primary">Valida y entra</p>
              <p className="mt-1 leading-6">El codigo caduca rapido. Al validarlo, te redirigimos a tu zona admin.</p>
            </Card>
          </div>
        </Card>

        <Card padding="lg" className="space-y-5">
          <div className="space-y-2">
            <p className="text-xs font-semibold uppercase tracking-[0.18em] text-text-muted">Login admin</p>
            <h2 className="text-xl font-bold text-text-primary">Identificacion con codigo</h2>
            <p className="text-sm leading-6 text-text-secondary">
              Usa tu correo allowlisted. Si ya tienes sesion admin abierta, te llevamos directo al destino protegido.
            </p>
          </div>

          <form className="space-y-4" onSubmit={handleSubmit}>
            <Input
              id="admin-email"
              type="email"
              autoComplete="email"
              label="Email"
              required
              placeholder="tu@email.com"
              hint="Debe coincidir con la allowlist configurada para administracion."
              aria-describedby={emailHintId}
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              disabled={requesting || signingIn || step === "code"}
            />
            <p id={emailHintId} className="sr-only">
              Email autorizado para administracion.
            </p>

            {step === "code" ? (
              <>
                <Input
                  id="admin-code"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  label="Codigo"
                  required
                  placeholder="123456"
                  hint="Introduce el codigo de seis digitos recibido por correo."
                  aria-describedby={codeHintId}
                  value={code}
                  onChange={(event) => setCode(event.target.value)}
                  disabled={signingIn}
                />
                <p id={codeHintId} className="sr-only">
                  Codigo temporal de acceso admin.
                </p>
              </>
            ) : null}

            <div aria-live="polite" className="space-y-2">
              {message ? (
                <p className="rounded-2xl border border-accent/20 bg-accent/8 px-3 py-2 text-sm leading-6 text-accent">
                  {message}
                </p>
              ) : null}
              {error ? (
                <p className="rounded-2xl border border-danger/20 bg-danger/10 px-3 py-2 text-sm leading-6 text-danger">
                  {error}
                </p>
              ) : null}
            </div>

            <div className="flex flex-wrap gap-3 pt-1">
              {step === "email" ? (
                <Button loading={requesting} disabled={!email.trim()} type="submit">
                  Enviar codigo
                </Button>
              ) : (
                <>
                  <Button loading={signingIn} disabled={!code.trim()} type="submit">
                    Entrar
                  </Button>
                  <Button
                    variant="secondary"
                    type="button"
                    disabled={requesting || signingIn}
                    onClick={() => {
                      setStep("email");
                      setCode("");
                      setMessage(null);
                      setError(null);
                    }}
                  >
                    Cambiar email
                  </Button>
                </>
              )}
            </div>
          </form>

          <div className="surface-content rounded-[1.35rem] px-4 py-3 text-xs leading-6 text-text-dim">
            Si ya estas dentro y quieres volver al producto publico, puedes ir a{" "}
            <Link href="/dashboard" className="font-medium text-accent transition-colors hover:text-accent-hover">
              dashboard
            </Link>
            .
          </div>
        </Card>
      </div>
    </section>
  );
}
