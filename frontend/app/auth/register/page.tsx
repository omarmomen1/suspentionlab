"use client";
import { useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth } from "../../../contexts/AuthContext";
import {
  registerBannerMessage,
  registerFieldErrorsFrom,
  validateRegisterForm,
  type RegisterField,
  type RegisterFieldErrors,
} from "../../../lib/registerFieldErrors";
import { Eye, EyeOff, Loader2 } from "lucide-react";

const STRENGTH_LABELS = ["", "Weak", "Fair", "Good", "Strong"];
const STRENGTH_COLORS = ["", "bg-red-500", "bg-gray-500", "bg-gray-300", "bg-signal"];

function passwordChecks(p: string) {
  return {
    length: p.length >= 12,
    upper: /[A-Z]/.test(p),
    lower: /[a-z]/.test(p),
    digit: /[0-9]/.test(p),
    special: /[!@#$%^&*(),.?":{}|<>]/.test(p),
  };
}

function passwordStrength(p: string): number {
  const checks = passwordChecks(p);
  let s = 0;
  if (checks.length) s++;
  if (checks.upper && checks.lower) s++;
  if (checks.digit) s++;
  if (checks.special) s++;
  return s;
}

const INPUT_BASE =
  "w-full bg-[#0d0d0f] border rounded-xl px-3.5 py-2.5 text-sm text-white " +
  "placeholder:text-gray-400 focus:outline-none focus:ring-1 transition-all";

/** The box turns red when its own sentence is showing, and nothing else changes. */
function inputClass(hasError: boolean, extra = ""): string {
  const border = hasError
    ? "border-red-800/70 focus:border-red-700 focus:ring-red-900/30"
    : "border-[#252525] focus:border-signal/60 focus:ring-signal/15";
  return `${INPUT_BASE} ${border} ${extra}`.trim();
}

/**
 * One sentence, under the box it belongs to. A refused signup used to arrive as a
 * single banner reading "Invalid request payload", which named no field and left the
 * person with nothing to correct.
 */
function FieldError({ id, message }: { id: string; message?: string }) {
  if (!message) return null;
  return (
    <p id={id} role="alert" className="mt-1.5 text-xs text-red-400">
      {message}
    </p>
  );
}

export default function RegisterPage() {
  const { register } = useAuth();
  const router       = useRouter();
  const [name,     setName]     = useState("");
  const [email,    setEmail]    = useState("");
  const [password, setPassword] = useState("");
  const [showPwd,  setShowPwd]  = useState(false);
  const [loading,  setLoading]  = useState(false);
  const [fieldErrors, setFieldErrors] = useState<RegisterFieldErrors>({});
  // Only for refusals that belong to no single box: a taken email, a rate limit, a
  // dropped connection. Pointing a banner at a field would blame the wrong box.
  const [formError, setFormError] = useState<string | null>(null);
  // The account exists and the page is leaving. Without this the form looked untouched for as
  // long as anything downstream took, and a second press was the obvious next move.
  const [created, setCreated] = useState(false);

  const nameRef     = useRef<HTMLInputElement>(null);
  const emailRef    = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);
  const fieldRefs: Record<RegisterField, React.RefObject<HTMLInputElement | null>> = {
    name: nameRef,
    email: emailRef,
    password: passwordRef,
  };

  const checks = passwordChecks(password);
  const strength = passwordStrength(password);

  const focusFirstInvalid = (errors: RegisterFieldErrors) => {
    const first = (["name", "email", "password"] as const).find((field) => errors[field]);
    if (first) fieldRefs[first].current?.focus();
  };

  const clearFieldError = (field: RegisterField) => {
    setFieldErrors((current) => {
      if (!current[field]) return current;
      const next = { ...current };
      delete next[field];
      return next;
    });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);

    const local = validateRegisterForm({ name, email, password });
    if (Object.keys(local).length > 0) {
      setFieldErrors(local);
      focusFirstInvalid(local);
      return;
    }

    setFieldErrors({});
    setLoading(true);
    try {
      await register(email.trim(), password, name.trim());
      setCreated(true);
      router.push("/onboarding");
    } catch (err) {
      const fields = registerFieldErrorsFrom(err);
      if (Object.keys(fields).length > 0) {
        setFieldErrors(fields);
        focusFirstInvalid(fields);
      } else {
        setFormError(registerBannerMessage(err));
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="bg-[#111113] border border-[#252525] rounded-2xl p-8 shadow-2xl">
      <h1 className="text-xl font-bold text-white mb-2 text-center">Create your account</h1>
      {/* What a new account actually gets, before the person has to ask. Both numbers are the
          server's own defaults: DEFAULT_TRIAL_DAYS and DEFAULT_SIMULATION_LIMIT in
          src/suspensionlab/backend/services/trial_service.py. */}
      <p data-testid="register-trial-note" className="text-xs text-zinc-400 text-center mb-6 leading-relaxed">
        Every new account starts with a 7-day trial and 50 solver runs. No card needed.
      </p>
      {created && (
        <p role="status" data-testid="register-created" className="text-xs text-signal text-center mb-4">
          Account created. Taking you to onboarding.
        </p>
      )}

      <form onSubmit={handleSubmit} className="space-y-4" noValidate>
        <div>
          <label htmlFor="register-name" className="block text-xs font-medium text-gray-300 mb-1.5">Full Name</label>
          <input
            id="register-name"
            ref={nameRef}
            type="text"
            required
            value={name}
            onChange={(e) => { setName(e.target.value); clearFieldError("name"); }}
            placeholder="James Hunt"
            aria-invalid={fieldErrors.name ? true : undefined}
            aria-describedby={fieldErrors.name ? "register-name-error" : undefined}
            className={inputClass(Boolean(fieldErrors.name))}
          />
          <FieldError id="register-name-error" message={fieldErrors.name} />
        </div>

        <div>
          <label htmlFor="register-email" className="block text-xs font-medium text-gray-300 mb-1.5">Work Email</label>
          <input
            id="register-email"
            ref={emailRef}
            type="email"
            required
            value={email}
            onChange={(e) => { setEmail(e.target.value); clearFieldError("email"); }}
            placeholder="you@company.com"
            aria-invalid={fieldErrors.email ? true : undefined}
            aria-describedby={fieldErrors.email ? "register-email-error" : undefined}
            className={inputClass(Boolean(fieldErrors.email))}
          />
          <FieldError id="register-email-error" message={fieldErrors.email} />
        </div>

        <div>
          <label htmlFor="register-password" className="block text-xs font-medium text-gray-300 mb-1.5">
            Password (Min 12 characters)
          </label>
          <div className="relative">
            <input
              id="register-password"
              ref={passwordRef}
              type={showPwd ? "text" : "password"}
              required
              value={password}
              onChange={(e) => { setPassword(e.target.value); clearFieldError("password"); }}
              placeholder="Min 12 characters"
              aria-describedby={
                [password.length > 0 ? "pwd-criteria" : null, fieldErrors.password ? "register-password-error" : null]
                  .filter(Boolean)
                  .join(" ") || undefined
              }
              aria-invalid={fieldErrors.password ? true : undefined}
              className={inputClass(Boolean(fieldErrors.password), "pr-12")}
            />
            <button
              type="button"
              onClick={() => setShowPwd((v) => !v)}
              aria-label={showPwd ? "Hide password" : "Show password"}
              aria-pressed={showPwd}
              className="absolute right-2 top-1/2 -translate-y-1/2 text-gray-400 hover:text-white p-2 min-w-[28px] min-h-[28px] flex items-center justify-center rounded-lg"
            >
              {showPwd ? <EyeOff size={16} /> : <Eye size={16} />}
            </button>
          </div>
          <FieldError id="register-password-error" message={fieldErrors.password} />
          {password.length > 0 && (
            <div id="pwd-criteria" className="mt-2 space-y-1.5">
              <div className="flex gap-1" role="progressbar" aria-valuenow={strength} aria-valuemin={0} aria-valuemax={4} aria-label={`Password strength: ${STRENGTH_LABELS[strength] || 'None'}`}>
                {[1, 2, 3, 4].map((i) => (
                  <div key={i} className={`h-1 flex-1 rounded-full transition-colors ${
                    strength >= i ? STRENGTH_COLORS[strength] : "bg-[#252525]"
                  }`} />
                ))}
              </div>
              <div className="grid grid-cols-2 gap-1 text-xs" role="status">
                <span className={checks.length ? "text-signal" : "text-gray-400"}>
                  {checks.length ? "✓" : "○"} 12+ characters
                </span>
                <span className={checks.upper ? "text-signal" : "text-gray-400"}>
                  {checks.upper ? "✓" : "○"} Uppercase (A-Z)
                </span>
                <span className={checks.lower ? "text-signal" : "text-gray-400"}>
                  {checks.lower ? "✓" : "○"} Lowercase (a-z)
                </span>
                <span className={checks.digit && checks.special ? "text-signal" : "text-gray-400"}>
                  {checks.digit && checks.special ? "✓" : "○"} Number & Symbol
                </span>
              </div>
            </div>
          )}
        </div>

        {formError && (
          <div
            role="alert"
            aria-live="assertive"
            className="text-xs text-red-400 bg-red-950/30 border border-red-900/30 rounded-lg px-3 py-2"
          >
            {formError}
          </div>
        )}

        <button
          type="submit"
          disabled={loading || created}
          className="w-full py-2.5 bg-signal text-carbon border border-signal text-sm font-bold rounded-xl
            hover:brightness-110 transition-colors
            disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-2"
        >
          {loading ? <><Loader2 size={14} className="animate-spin" /> Creating account…</> : "Create Account"}
        </button>

        <p className="text-xs text-gray-400 text-center">
          By registering you agree to our{" "}
          <Link href="/legal/terms" className="text-gray-300 hover:text-white underline">Terms of Service</Link>
          {" "}and{" "}
          <Link href="/legal/privacy" className="text-gray-300 hover:text-white underline">Privacy Policy</Link>.
        </p>
      </form>

      <p className="text-center text-xs text-gray-400 mt-5">
        Already have an account?{" "}
        <Link href="/auth/login" className="text-signal hover:underline font-semibold inline-flex items-center min-h-[24px]">Sign In</Link>
      </p>
    </div>
  );
}
