import { useEffect, useState } from "react";
import { duracion } from "../../shared/time";

// Tiempo medido en la GPU de referencia: unos 30 s por vista más la lectura del video.
const seconds = (views: number) => 30 + 30 * views;
// Orientación por duración: una vista nueva cada 4 s de recorrido.
const suggested = (length: number) =>
  [2, 3, 4, 5, 6, 8].find((n) => n >= Math.round(length / 4)) ?? 8;

/** Elige cuántas vistas de cada video revisa la IA. Vacío: automático. */
export function ViewsSelect({ sources }: { sources: string[] }) {
  const [length, setLength] = useState(0);
  const key = sources.join(" ");
  useEffect(() => {
    let longest = 0;
    setLength(0);
    const probes = sources.map((src) => {
      const video = document.createElement("video");
      video.preload = "metadata";
      video.onloadedmetadata = () => {
        if (Number.isFinite(video.duration))
          setLength((longest = Math.max(longest, video.duration)));
      };
      video.src = src;
      return video;
    });
    return () =>
      probes.forEach((video) => {
        video.onloadedmetadata = null;
        video.removeAttribute("src");
      });
  }, [key]);
  const advice = length ? suggested(length) : 0;
  return (
    <label>
      Vistas a analizar en cada video
      <select name="views" defaultValue="">
        <option value="">Automático (según el movimiento de la cámara)</option>
        {[2, 3, 4, 5, 6, 8].map((n) => (
          <option key={n} value={n}>
            {n} vistas · unos {duracion(seconds(n))}
          </option>
        ))}
      </select>
      <small>
        {advice
          ? `Video de ${duracion(length)}: se recomienda Automático o ${advice} vistas. `
          : ""}
        Más vistas ayudan si la cámara recorre zonas distintas; en una toma casi
        fija solo tardan más.
      </small>
    </label>
  );
}
