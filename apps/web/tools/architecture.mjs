// Geometría original de demostración. Una sola malla de colores por vértice por edificio.
import * as T from "three";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";
import { GLTFExporter } from "three/addons/exporters/GLTFExporter.js";

function building(style) {
  const parts = [];
  const ivory = 0xeee9dc,
    sandstone = 0xd4c4a5,
    slate = 0x30444d,
    bronze = 0xb27347;
  const windows = [0x477281, 0x294e60, 0x65909b, 0x365765, 0x86a5ab];
  function solid(g, x, y, z, color, angle = 0) {
    g.rotateY(angle).translate(x, y, z);
    const rgb = new T.Color(color);
    const attribute = new T.Float32BufferAttribute(
      new Float32Array(g.attributes.position.count * 3),
      3,
    );
    for (let i = 0; i < attribute.count; i++)
      attribute.setXYZ(i, rgb.r, rgb.g, rgb.b);
    g.setAttribute("color", attribute);
    g.deleteAttribute("uv");
    parts.push(g.index ? g.toNonIndexed() : g);
  }
  const box = (x, y, z, w, h, d, c, a) =>
    solid(new T.BoxGeometry(w, h, d), x, y, z, c, a);
  // Plinto, paseo perimetral y parterres.
  box(0, -0.33, 0, 32, 0.55, 25, slate);
  box(0, -0.08, 0, 31.8, 0.16, 24.8, 0xc3c4ba);
  for (let i = -7; i <= 7; i++)
    box(i * 2, 0.006, 0, 0.025, 0.01, 24.8, 0x899492);
  for (let i = -5; i <= 5; i++)
    box(0, 0.006, i * 2, 31.8, 0.01, 0.025, 0x899492);
  for (const side of [-1, 1]) {
    box(13.5 * side, 0.15, 0, 3, 0.3, 21, ivory);
    box(13.5 * side, 0.32, 0, 2.7, 0.12, 20.7, 0x7d9958);
    for (let i = -2; i <= 2; i++) {
      const x = side * 13.5,
        z = i * 4,
        y = 2.7 + Math.cos(i * 3 + side) * 0.48;
      box(x, 1.4, z, 0.19, 2.3, 0.19, 0x775941);
      solid(
        new T.IcosahedronGeometry(1.22, 1).scale(0.92, 1.35, 0.92),
        x,
        y,
        z,
        i % 2 ? 0x578863 : 0x306853,
        i,
      );
      solid(
        new T.IcosahedronGeometry(0.82),
        x + 0.38,
        y + 0.65,
        z + 0.24,
        0x82a65c,
        i,
      );
    }
    for (let i = 0; i < 3; i++)
      box(side * (7 + i * 1.4), 0.25, 9, 0.16, 0.5, 0.16, slate);
  }
  function wing(x, z, w, d, base, floors, kind) {
    const step = 2.95,
      h = step * floors;
    const trim = kind === 1 ? ivory : kind === 2 ? 0xb85b39 : slate;
    box(x, base + h / 2, z, w, h, d, kind === 2 ? 0xd08b64 : slate);
    for (let floor = 0; floor < floors; floor++) {
      const y = base + floor * step;
      const ledge = kind === 1 ? 1.42 : 0.4;
      box(x, y + 0.14, z, w + ledge, 0.28, d + ledge, trim);
      for (let side = 0; side < 4; side++) {
        const a = (side * Math.PI) / 2,
          width = side % 2 ? d : w,
          half = (side % 2 ? w : d) / 2;
        const count = Math.round(width / (kind === 0 ? 1.58 : 2.75)),
          bay = width / count;
        function face(u, v, t, b, height, depth, c) {
          box(
            x + Math.cos(a) * u + Math.sin(a) * (half + t),
            y + v,
            z - Math.sin(a) * u + Math.cos(a) * (half + t),
            b,
            height,
            depth,
            c,
            a,
          );
        }
        for (let i = 0; i < count; i++) {
          const u = -width / 2 + bay * (i + 0.5);
          const glass =
            windows[
              (i * 13 + side * 3 + floor * 7 + Math.floor(floor / 2)) % 5
            ];
          face(u, 1.55, 0.035, bay - 0.07, 2.59, 0.08, glass);
          face(u, 2.31, 0.097, bay, 0.07, 0.08, slate);
          const fin = kind === 2 ? 0.48 : kind === 1 ? 0.24 : 0.085;
          face(
            u - bay / 2,
            1.55,
            0.135,
            fin,
            2.79,
            0.32,
            kind === 0 ? 0x99acaa : trim,
          );
          if (kind === 1) {
            face(u, 1.13, 0.64, bay, 0.08, 0.09, slate);
            for (let j = 0; j < 6; j++)
              face(
                u + bay * (j / 6 - 0.5),
                0.7,
                0.64,
                0.036,
                0.86,
                0.04,
                slate,
              );
            if ((floor + i) % 3 === 0) {
              face(u, 0.44, 0.4, bay * 0.64, 0.32, 0.44, sandstone);
              face(u, 0.73, 0.4, bay * 0.56, 0.3, 0.38, 0x628a51);
            }
          }
          if (kind === 2) {
            face(u, 2.69, 0.29, bay, 0.23, 0.5, sandstone);
            face(u, 0.48, 0.19, bay, 0.52, 0.29, trim);
            face(u, 1.58, 0.14, 0.09, 2.1, 0.12, bronze);
          }
        }
      }
    }
    box(x, base + h, z, w + 1.1, 0.36, d + 1.1, kind === 0 ? ivory : trim);
    box(x, base + h + 0.22, z, w - 0.15, 0.12, d - 0.15, 0x899795);
  }
  let height;
  if (style === 0) {
    wing(0, 0, 19, 12, 0, 2, 0);
    wing(-1, -1, 12, 9, 5.9, 8, 0);
    wing(-2, -1, 10, 8, 29.5, 2, 0);
    for (const x of [-7.12, 5.12])
      for (const z of [-5.6, 3.6]) box(x, 18, z, 0.55, 24.6, 0.72, ivory);
    for (let i = 0; i < 5; i++)
      box(-5.8 + i * 0.6, 17.9, 3.96, 0.23, 24, 0.72, bronze);
    box(-2, 36, -2, 5, 1.6, 4, slate);
    box(-2, 38.7, -2, 0.14, 4, 0.14, ivory);
    height = 36;
  } else if (style === 1) {
    wing(0, -1, 21, 11, 0, 4, 1);
    wing(-3, -2, 15, 9, 11.8, 2, 1);
    wing(-5, -3, 11, 7, 17.7, 1, 1);
    box(2, 7, 5.39, 2.6, 14, 0.8, bronze);
    for (let i = 0; i < 7; i++)
      box(1 + i * 0.34, 7, 5.86, 0.12, 14, 0.25, 0x794735);
    for (let i = 0; i < 4; i++)
      box(6 + i * 1.25, 12.45, 0, 1, 0.8, 5, 0x739056);
    height = 21;
  } else {
    wing(-6.6, 0, 8, 13, 0, 3, 2);
    wing(6.6, 0, 8, 13, 0, 3, 2);
    wing(0, -1, 4.9, 9, 0, 4, 0);
    for (let i = -3; i <= 3; i++) box(i * 0.78, 6, 3.95, 0.15, 12, 0.7, bronze);
    for (const x of [-6.6, 6.6]) {
      for (let i = 0; i < 5; i++)
        box(x - 2.8 + 1.4 * i, 9.4, -1, 1.16, 0.28, 6, 0x304e61);
      box(x, 9.14, 6.85, 9, 0.23, 0.9, ivory);
    }
    height = 12;
  }
  box(0, 1.65, 5.25, 4.7, 3.3, 4, slate);
  for (let i = -1; i <= 1; i++)
    box(i * 1.42, 1.49, 7.29, 1.3, 2.85, 0.12, 0x6491a0);
  box(0, 3.25, 7.4, 6.1, 0.26, 3.6, bronze);
  for (const side of [-1, 1])
    box(side * 2.74, 1.62, 8.69, 0.18, 3.24, 0.18, slate);
  const geometry = mergeGeometries(parts);
  geometry.translate(0, -height * 0.46, 0);
  const mesh = new T.Mesh(
    geometry,
    new T.MeshStandardMaterial({ vertexColors: true, roughness: 0.87 }),
  );
  mesh.name = "Simulación arquitectónica";
  return { mesh, distance: [68, 52, 46][style] };
}

window.prepare = async function (style) {
  const { mesh, distance } = building(style);
  const world = new T.Scene();
  mesh.castShadow = mesh.receiveShadow = true;
  world.add(mesh);
  const renderer = new T.WebGLRenderer({
    antialias: true,
    preserveDrawingBuffer: true,
  });
  renderer.setSize(1280, 720);
  renderer.setClearColor(0xe3eae9);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFSoftShadowMap;
  const sun = new T.DirectionalLight(0xfff4e3, 2.6);
  sun.position.set(28, 46, 33);
  Object.assign(sun.shadow.camera, {
    left: -26,
    right: 26,
    top: 26,
    bottom: -26,
    near: 1,
    far: 110,
  });
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.normalBias = 0.025;
  sun.castShadow = true;
  world.add(new T.HemisphereLight(0xf2fbff, 0xffebd7, 1.72), sun);
  const camera = new T.PerspectiveCamera(46, 16 / 9, 0.1, 180);
  const poses = [];
  window.frame = (i) => {
    const a = 0.56 + (Math.PI * 2 * i) / 240,
      el = 0.31 + 0.135 * Math.sin((i * Math.PI) / 120);
    const p = [
      distance * Math.cos(el) * Math.sin(a),
      distance * Math.sin(el),
      distance * Math.cos(el) * Math.cos(a),
    ];
    camera.position.set(...p);
    camera.lookAt(0, 0, 0);
    if (i % 20 === 0) poses.push({ ordinal: i, position: p });
    renderer.render(world, camera);
    return renderer.domElement.toDataURL("image/jpeg", 0.94).split(",")[1];
  };
  window.finish = () => ({
    poses,
    triangles: mesh.geometry.attributes.position.count / 3,
  });
  const bytes = await new GLTFExporter().parseAsync(mesh, { binary: true });
  return new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(",")[1]);
    reader.readAsDataURL(new Blob([bytes]));
  });
};
