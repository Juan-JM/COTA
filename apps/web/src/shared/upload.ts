import { sha256 } from "@noble/hashes/sha256";
import { bytesToHex } from "@noble/hashes/utils";
import { api, request } from "./client";

const partSize = 4 * 1024 * 1024;

export async function uploadOriginal<T>(
  file: File,
  startPath: string,
  uploadBase: string,
  metadata: Record<string, unknown>,
  progress: (message: string) => void,
  paused = () => false,
): Promise<T | undefined> {
  const hash = sha256.create();
  for (let offset = 0; offset < file.size; offset += partSize) {
    if (paused()) return;
    hash.update(
      new Uint8Array(await file.slice(offset, offset + partSize).arrayBuffer()),
    );
    progress(
      `Verificando archivo · ${Math.round((100 * Math.min(file.size, offset + partSize)) / file.size)} %`,
    );
  }
  const upload = await api<{ id: string }>(startPath, {
    ...metadata,
    name: file.name,
    size: file.size,
    sha256: bytesToHex(hash.digest()),
  });
  const path = uploadBase + upload.id;
  const head = await request(path, undefined, "HEAD");
  let offset = Number(head.headers.get("Upload-Offset"));
  while (offset < file.size) {
    if (paused()) return;
    const chunk = file.slice(offset, offset + partSize);
    const digest = bytesToHex(
      sha256(new Uint8Array(await chunk.arrayBuffer())),
    );
    const result = await request(path, chunk, "PATCH", {
      "Upload-Offset": String(offset),
      "Upload-Checksum": digest,
    });
    offset = (await result.json()).received;
    progress(`Transferido · ${Math.floor((100 * offset) / file.size)} %`);
  }
  progress("Validando contenido…");
  return api<T>(path + "/complete", {});
}
