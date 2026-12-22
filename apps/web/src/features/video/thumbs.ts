import { useEffect, useState } from "react";

export type Crop = { key: string; seconds: number; box: number[] };

/** Miniaturas recortadas del original, sin pedir nada más al servidor. */
export function useThumbs(
  url: string,
  image: boolean,
  width: number,
  crops: Crop[],
) {
  const [thumbs, set] = useState<Record<string, string>>({});
  const signature = crops.map((c) => c.key + ":" + c.box.join()).join("|");
  useEffect(() => {
    let stopped = false;
    const media = image ? new Image() : document.createElement("video");
    const once = (event: string) =>
      new Promise<void>((done, fail) => {
        media.addEventListener(event, () => done(), { once: true });
        media.addEventListener("error", () => fail(), { once: true });
      });
    async function draw() {
      const ready = once(image ? "load" : "loadeddata");
      if (!image) {
        const video = media as HTMLVideoElement;
        video.muted = true;
        video.preload = "auto";
      }
      media.src = url;
      await ready;
      const natural = image
        ? (media as HTMLImageElement).naturalWidth
        : (media as HTMLVideoElement).videoWidth;
      const scale = natural / width;
      const canvas = document.createElement("canvas");
      canvas.width = 128;
      canvas.height = 96;
      const pen = canvas.getContext("2d")!;
      for (const { key, seconds, box } of crops) {
        if (stopped) return;
        if (!image) {
          const seeked = once("seeked");
          (media as HTMLVideoElement).currentTime = seconds + 0.0001;
          await seeked;
        }
        const [x, y, w, h] = box;
        const cw = Math.max(w * 1.3, h * 1.3 * (4 / 3), 48);
        const ch = cw * 0.75;
        pen.clearRect(0, 0, 128, 96);
        pen.drawImage(
          media,
          (x + w / 2 - cw / 2) * scale,
          (y + h / 2 - ch / 2) * scale,
          cw * scale,
          ch * scale,
          0,
          0,
          128,
          96,
        );
        const picture = canvas.toDataURL("image/jpeg", 0.8);
        set((old) => ({ ...old, [key]: picture }));
      }
    }
    // Sin miniatura la fila sigue siendo utilizable.
    draw().catch(() => {});
    return () => {
      stopped = true;
    };
  }, [url, signature]);
  return thumbs;
}
