import { Link, go } from "../../shared/navigation";
import { useState } from "react";
import { Eye, EyeOff } from "lucide-react";
import { Action, Brand } from "../../design/Common";
import { api, change } from "../../shared/client";
import type { components } from "../../generated/http";
function Elevation() {
  return (
    <figure>
      <svg
        viewBox="0 0 580 430"
        role="img"
        aria-label="Ilustración de edificios"
      >
        <defs>
          <pattern
            id="grid"
            width="35"
            height="35"
            patternUnits="userSpaceOnUse"
          >
            <path d="M0 35V0H35" stroke="#2a464b" strokeWidth="1" fill="none" />
          </pattern>
          <pattern
            id="facade"
            width="30"
            height="35"
            patternUnits="userSpaceOnUse"
          >
            <path d="M0 35V0H30" stroke="#91aaa6" strokeWidth="2" fill="none" />
          </pattern>
        </defs>
        <rect width="580" height="430" fill="url(#grid)" />
        {[
          [40, 154, 152, "#26474a"],
          [192, 65, 202, "#33585a"],
          [394, 195, 126, "#21464a"],
        ].map(([x, y, w, color]) => (
          <g key={x}>
            <rect
              x={x}
              y={y}
              width={w}
              height={368 - Number(y)}
              fill={String(color)}
              stroke="#829b98"
            />
            <rect
              x={Number(x) + 4}
              y={Number(y) + 6}
              width={Number(w) - 8}
              height={352 - Number(y)}
              fill="url(#facade)"
            />
          </g>
        ))}
        <path d="M16 368H556" stroke="#90a5a4" />
      </svg>
    </figure>
  );
}
const titles: Record<string, [string, string, string]> = {
  login: [
    "Iniciar sesión",
    "Accede a tus inspecciones y tareas de mantenimiento.",
    "Iniciar sesión",
  ],
  register: [
    "Crear cuenta",
    "Configura tu perfil de trabajo y verifica tu correo.",
    "Crear cuenta",
  ],
  verify: [
    "Verificar correo",
    "Introduce el código del buzón local de desarrollo.",
    "Verificar cuenta",
  ],
  recover: [
    "Recuperar acceso",
    "Si existe una cuenta verificada, recibirás un código en el buzón local.",
    "Solicitar código",
  ],
  reset: [
    "Nueva contraseña",
    "Usa el código del buzón local. Caduca en 30 minutos.",
    "Guardar contraseña",
  ],
};
const localRegistration = import.meta.env.VITE_COTA_LOCAL_REGISTRATION === "1";

export function Access({ page, next }: { page: string; next?: string }) {
  const [invited, invite] = useState(false);
  const [visible, show] = useState(false);
  const [title, desc, action] = titles[page];
  const login = page === "login";
  const registerWithCode = page === "register" && !localRegistration;
  const accessPath = (destination: string) =>
    next ? destination + "?next=" + encodeURIComponent(next) : destination;
  return (
    <main className="access">
      <section className="cover">
        <Brand />
        <div className="intro">
          <h1>Inspecciones de fachadas</h1>
          <p>
            Organiza las capturas, revisa daños y da seguimiento a tus
            inmuebles.
          </p>
        </div>
        <Elevation />
      </section>
      <section className="formSide">
        <div>
          <h1>{title}</h1>
          <p>
            {page === "register" && localRegistration
              ? "Configura tu perfil de trabajo."
              : desc}
          </p>
          <Action
            label={action}
            submit={async (data) => {
              if (login) {
                const credentials: components["schemas"]["Credentials"] = {
                  email: data.email,
                  password: data.password,
                };
                await api("/auth/login", credentials);
                change("", next || "/dashboard");
                return;
              }
              await api("/auth/" + page, data);
              go(
                accessPath(
                  registerWithCode
                    ? "/verify"
                    : page === "recover"
                      ? "/reset"
                      : "/login",
                ),
              );
            }}
          >
            {page === "register" && (
              <>
                <label className="inline">
                  <input
                    type="checkbox"
                    checked={invited}
                    onChange={(e) => invite(e.target.checked)}
                  />
                  Tengo una invitación de mi empresa
                </label>
                {invited ? (
                  <small>
                    Ingresa el código de invitación al iniciar sesión por
                    primera vez.
                  </small>
                ) : (
                  <label>
                    Nombre de la empresa
                    <input
                      required
                      name="company"
                      autoComplete="organization"
                      placeholder="Ej. Inspecciones del Oriente"
                      minLength={2}
                      maxLength={120}
                    />
                  </label>
                )}
              </>
            )}
            {["login", "register", "recover"].includes(page) ? (
              <label>
                Correo electrónico
                <input
                  type="email"
                  placeholder="nombre@empresa.com"
                  name="email"
                  autoComplete="email"
                  required
                />
              </label>
            ) : (
              <label>
                Código de verificación
                <input name="token" required autoComplete="one-time-code" />
              </label>
            )}
            {["login", "register", "reset"].includes(page) && (
              <div>
                <label>
                  Contraseña
                  <span className="password">
                    <input
                      name="password"
                      type={visible ? "text" : "password"}
                      minLength={10}
                      maxLength={128}
                      autoComplete={login ? "current-password" : "new-password"}
                      required
                      placeholder={
                        login
                          ? "Introduce tu contraseña"
                          : "Mínimo 10 caracteres"
                      }
                    />
                    <button
                      type="button"
                      className="icon"
                      aria-label={
                        visible ? "Ocultar contraseña" : "Mostrar contraseña"
                      }
                      onClick={() => show(!visible)}
                    >
                      {visible ? <EyeOff /> : <Eye />}
                    </button>
                  </span>
                </label>
                {login && (
                  <Link className="forgot" href={accessPath("/recover")}>
                    Olvidé mi contraseña
                  </Link>
                )}
              </div>
            )}
          </Action>
          <footer>
            {login ? (
              <>
                <span>¿Aún no tienes cuenta?</span>
                <Link href={accessPath("/register")}>Crear cuenta</Link>
              </>
            ) : (
              <Link href={accessPath("/login")}>
                Volver al inicio de sesión
              </Link>
            )}
          </footer>
          {registerWithCode && (
            <Link href={accessPath("/verify")}>Ya tengo un código</Link>
          )}
          {page === "recover" && (
            <Link href={accessPath("/reset")}>Ya tengo un código</Link>
          )}
        </div>
      </section>
    </main>
  );
}
