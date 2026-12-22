import { useEffect, useState } from "react";
import { useThree } from "@react-three/fiber";
import {
  BufferGeometry,
  DepthTexture,
  Matrix4,
  Mesh,
  MeshBasicMaterial,
  NearestFilter,
  PerspectiveCamera,
  Scene,
  SRGBColorSpace,
  TextureLoader,
  UnsignedIntType,
  Vector2,
  WebGLRenderTarget,
} from "three";
import { organization, request } from "../../shared/client";

export type Calibration = {
  width: number;
  height: number;
  focal: number;
  cx: number;
  cy: number;
  k: number;
};
export type PhotoSource = {
  mediaId: string;
  calibration: Calibration;
  pose: number[][];
};
type Props = {
  geometry: BufferGeometry;
  material: MeshBasicMaterial | MeshBasicMaterial[];
  matrix: Matrix4;
  photo: PhotoSource;
  onReady: () => void;
  onStatus: (status: "loading" | "ready" | "error") => void;
};

export default function PhotoSurface({
  geometry,
  material,
  matrix,
  photo,
  onReady,
  onStatus,
}: Props) {
  const gl = useThree((s) => s.gl);
  const invalidate = useThree((s) => s.invalidate);
  const [projection, setProjection] = useState<
    MeshBasicMaterial | MeshBasicMaterial[]
  >();
  const org = organization();
  useEffect(() => {
    let active = true;
    let projected: MeshBasicMaterial | MeshBasicMaterial[] | undefined;
    let target: WebGLRenderTarget | undefined;
    let texture: Awaited<ReturnType<TextureLoader["loadAsync"]>> | undefined;
    let blobUrl: string | undefined;
    setProjection(undefined);
    onStatus("loading");
    async function load() {
      const response = await request(
        "/media/" + photo.mediaId + "/stream",
        undefined,
        "GET",
        {},
        org,
      );
      const blob = await response.blob();
      if (!active || organization() !== org) return;
      blobUrl = URL.createObjectURL(blob);
      texture = await new TextureLoader().loadAsync(blobUrl);
      URL.revokeObjectURL(blobUrl);
      blobUrl = undefined;
      if (!active || organization() !== org) {
        texture.dispose();
        return;
      }
      texture.colorSpace = SRGBColorSpace;
      const { width, height, focal, cx, cy, k } = photo.calibration;
      const axes = new Matrix4().makeScale(1, -1, -1);
      const worldToPhoto = new Matrix4()
        .fromArray([...photo.pose.flat(), 0, 0, 0, 1])
        .transpose()
        .multiply(axes);
      const sourceView = axes.clone().multiply(worldToPhoto);
      const near = 0.005,
        far = 100;
      const eye = new PerspectiveCamera();
      eye.projectionMatrix.makePerspective(
        (-cx * near) / focal,
        ((width - cx) * near) / focal,
        (cy * near) / focal,
        (-(height - cy) * near) / focal,
        near,
        far,
      );
      eye.projectionMatrixInverse.copy(eye.projectionMatrix).invert();
      eye.matrix.copy(sourceView.clone().invert());
      eye.matrixAutoUpdate = false;
      eye.updateMatrixWorld(true);
      const targetWidth = Math.min(width, 2048);
      const targetHeight = Math.round((targetWidth * height) / width);
      target = new WebGLRenderTarget(targetWidth, targetHeight);
      target.depthTexture = new DepthTexture(
        targetWidth,
        targetHeight,
        UnsignedIntType,
      );
      target.depthTexture.minFilter = target.depthTexture.magFilter =
        NearestFilter;
      const depthScene = new Scene();
      const depthMaterial = new MeshBasicMaterial();
      depthScene.add(new Mesh(geometry, depthMaterial));
      const previous = gl.getRenderTarget(),
        clipping = gl.clippingPlanes;
      try {
        gl.clippingPlanes = [];
        gl.setRenderTarget(target);
        gl.clear();
        gl.render(depthScene, eye);
      } finally {
        gl.setRenderTarget(previous);
        gl.clippingPlanes = clipping;
        depthMaterial.dispose();
      }
      projected = Array.isArray(material)
        ? material.map((part) => part.clone())
        : material.clone();
      const uniforms = {
        cotaPhoto: { value: texture },
        cotaDepth: { value: target.depthTexture },
        cotaWorldToPhoto: { value: worldToPhoto },
        cotaDimensions: { value: new Vector2(width, height) },
        cotaPrincipal: { value: new Vector2(cx, cy) },
        cotaFocal: { value: focal },
        cotaRadial: { value: k },
        cotaNear: { value: near },
        cotaFar: { value: far },
      };
      for (const part of Array.isArray(projected) ? projected : [projected]) {
        part.customProgramCacheKey = () => "cota-photo-projection-v1";
        part.onBeforeCompile = (shader) => {
          Object.assign(shader.uniforms, uniforms);
          shader.vertexShader =
            "varying vec3 cotaLocal;\n" +
            shader.vertexShader.replace(
              "#include <begin_vertex>",
              "#include <begin_vertex>\ncotaLocal = position;",
            );
          shader.fragmentShader =
            `
          varying vec3 cotaLocal;
          uniform sampler2D cotaPhoto, cotaDepth;
          uniform mat4 cotaWorldToPhoto;
          uniform vec2 cotaDimensions, cotaPrincipal;
          uniform float cotaFocal, cotaRadial, cotaNear, cotaFar;
        ` +
            shader.fragmentShader.replace(
              "#include <map_fragment>",
              `
          #include <map_fragment>
          vec3 point = (cotaWorldToPhoto * vec4(cotaLocal, 1.0)).xyz;
          if (point.z > cotaNear) {
            vec2 ray = point.xy / point.z;
            vec2 pinhole = (ray * cotaFocal + cotaPrincipal) / cotaDimensions;
            vec2 photoUv = (ray * (1.0 + cotaRadial * dot(ray, ray)) * cotaFocal + cotaPrincipal) / cotaDimensions;
            if (all(greaterThan(pinhole, vec2(0.0))) && all(lessThan(pinhole, vec2(1.0))) &&
                all(greaterThan(photoUv, vec2(0.0))) && all(lessThan(photoUv, vec2(1.0)))) {
              float depth = texture2D(cotaDepth, vec2(pinhole.x, 1.0 - pinhole.y)).r;
              float distance = cotaNear * cotaFar / (cotaFar - depth * (cotaFar - cotaNear));
              float tolerance = max(0.001, 4.0 * point.z / cotaFocal);
              if (abs(point.z - distance) < tolerance) {
                diffuseColor.rgb = texture2D(cotaPhoto, vec2(photoUv.x, 1.0 - photoUv.y)).rgb;
              }
            }
          }
        `,
            );
        };
      }
      setProjection(projected);
      invalidate();
      onStatus("ready");
    }
    load().catch(() => {
      if (active) onStatus("error");
    });
    return () => {
      active = false;
      if (blobUrl) URL.revokeObjectURL(blobUrl);
      if (projected)
        for (const part of Array.isArray(projected) ? projected : [projected])
          part.dispose();
      texture?.dispose();
      target?.dispose();
    };
  }, [gl, invalidate, geometry, material, photo, org, onStatus]);
  return (
    <mesh
      geometry={geometry}
      material={projection ?? material}
      dispose={null}
      matrix={matrix}
      matrixAutoUpdate={false}
      onAfterRender={onReady}
    />
  );
}
