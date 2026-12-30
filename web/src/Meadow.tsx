import { useEffect, useRef } from "react";

// Small original pixel landscape, drawn at its native resolution.
function draw(canvas: HTMLCanvasElement, frame = 0) {
  const c = canvas.getContext("2d")!;
  const w = canvas.width,
    h = canvas.height;
  const rect = (x: number, y: number, a: number, b: number, color: string) => {
    c.fillStyle = color;
    c.fillRect(Math.round(x), Math.round(y), a, b);
  };
  let seed = 21;
  const rand = () => {
    seed = (seed * 16807) % 2147483647;
    return seed / 2147483647;
  };
  const disk = (x: number, y: number, r: number, color: string) => {
    for (let i = -r; i <= r; i++) {
      const d = Math.floor(Math.sqrt(r * r - i * i));
      rect(x - d, y + i, d * 2 + 1, 1, color);
    }
  };
  const sky = c.createLinearGradient(0, 0, 0, 68);
  sky.addColorStop(0, "#99cdfb");
  sky.addColorStop(1, "#fff2c6");
  c.fillStyle = sky;
  c.fillRect(0, 0, w, h);
  disk(279, 27, 14, "#ffedb0");
  disk(279, 27, 12, "#fff7d4");
  for (const [origin, y, s] of [
    [26, 22, 1],
    [110, 36, 0.52],
    [208, 15, 0.55],
    [346, 37, 1.35],
    [246, 46, 0.55],
    [76, 10, 0.32],
  ] as const) {
    const x = origin + 8 * Math.sin(frame / 46) * s;
    for (const [dx, dy, r] of [
      [0, 0, 9],
      [12, -5, 12],
      [27, -1, 9],
      [37, 2, 5],
      [-8, 3, 6],
    ] as const)
      disk(x + dx * s, y + dy * s, Math.round(r * s), "#fffdf2");
    rect(x - 21 * s, y + 5 * s, Math.round(74 * s), 2, "#fffdf2");
    rect(x - 7 * s, y + 8 * s, Math.round(45 * s), 2, "#eaf2f4");
  }
  for (const [x, y] of [
    [146, 14],
    [155, 10],
    [310, 26],
    [320, 21],
  ] as const) {
    rect(x, y, 2, 1, "#587391");
    rect(x + 2, y + 1, 1, 1, "#587391");
    rect(x + 3, y, 2, 1, "#587391");
  }
  for (let x = 0; x < w; x++) {
    const a = 43 + Math.abs(((x + 20) % 78) - 39) * 0.56 + 4 * Math.sin(x * 0.08) + rand() * 2;
    rect(x, a, 1, h, "#94b5ce");
    if (a < 50) rect(x, a, 1, Math.ceil(rand() * 4 + 1), "#edf3f7");
    rect(x, 55 + 7 * Math.cos(x * 0.096) + 4 * Math.sin(x * 0.05) + rand() * 3, 1, h, "#739da6");
    rect(x, 63 + 5 * Math.sin(x * 0.071) + rand() * 3, 1, h, "#527e82");
    rect(x, 69, 1, h, "#86c4cf");
    if (rand() < 0.2) rect(x, 70 + rand() * 6, 5, 1, "#d4ede4");
  }
  function pine(x: number, y: number, r: number) {
    rect(x - 1, y - r, 2, r, "#5d4c46");
    for (let j = 0; j < 3; j++)
      for (let i = 0; i < r * 0.4; i++) {
        const d = Math.floor(i * 0.45 + j);
        const b = y - r * (1.12 - j * 0.24) + i;
        rect(x - d, b, 2 * d + 1, 1, "#2a6058");
        rect(x - d, b, d, 1, "#45866a");
      }
  }
  for (let i = 0; i < 65; i++) {
    const x = rand() * w;
    if (x < 100 || x > 298) pine(x, 76, 9 + rand() * 25);
  }
  rect(294, 60, 16, 13, "#ffebbb");
  rect(295, 61, 5, 12, "#e4ad77");
  rect(306, 51, 3, 9, "#8d5553");
  for (let i = 0; i < 10; i++) {
    rect(302 - i, 52 + i, 1 + i * 2, 1, "#b74d3d");
    rect(302 - i, 52 + i, i, 1, "#fb8950");
  }
  rect(300, 65, 4, 8, "#875044");
  rect(306, 64, 2, 3, "#ffb546");
  const hill = (x: number) => Math.floor(74 + 4 * Math.cos((x - 25) / 18) + 3 * Math.sin(x / 38));
  for (let x = 0; x < w; x++) {
    const y = hill(x);
    rect(x, y, 1, h, "#88b95b");
    rect(x, y, 1, 4 + Math.floor(rand() * 4), "#c1d967");
    rect(x, 87 + 3 * Math.sin(x / 24) + rand() * 3, 1, h, "#548e54");
  }
  for (let j = 0; j < 840; j++) {
    const x = rand() * w,
      y = hill(x) + rand() * 25;
    rect(x, y, rand() < 0.6 ? 1 : 2, 2, rand() < 0.5 ? "#669f4d" : "#c0d963");
    if (j % 10 === 0) {
      rect(x, y, 1, 4, "#408556");
      rect(x - 1, y, 3, 1, j % 30 === 0 ? "#ff9450" : "#fff5c7");
      rect(x, y - 1, 1, 2, "#ffd356");
    }
  }
  // A little cloud with a field notebook.
  const x = 194,
    y = 61;
  rect(x - 17, 82, 37, 2, "#598946");
  for (const k of [-10, 10]) {
    rect(x + k - 3, 76, 6, 6, "#304660");
    rect(x + k - 3, 81, 7, 2, "#27394c");
  }
  for (const [radius, offset, shade] of [
    [2, 0, "#354a67"],
    [0, 0, "#cedff4"],
    [0, -3, "#fffef5"],
  ] as const) {
    for (const [dx, dy, r] of [
      [-14, 3, 10],
      [14, 3, 10],
      [-7, -5, 11],
      [6, -8, 12],
      [0, 4, 12],
    ] as const)
      disk(x + dx, y + dy + offset, r + radius, shade);
    rect(x - 15, y + 5 + offset, 31, 9, shade);
  }
  for (const j of [-8, 8]) {
    if (frame % 43 === 39) rect(x + j - 1, y - 1, 4, 1, "#22364c");
    else {
      rect(x + j, y - 4, 2, 5, "#22364c");
      rect(x + j - 1, y - 3, 4, 3, "#22364c");
    }
    rect(x + j * 1.6, y + 2, 5, 2, "#ffaba0");
  }
  rect(x - 2, y, 1, 2, "#22364c");
  rect(x + 3, y, 1, 2, "#22364c");
  rect(x - 1, y + 2, 4, 1, "#22364c");
  for (let i = -11; i <= 11; i++) {
    const b = y + 9 - Math.floor(Math.abs(i) / 4);
    rect(x + i, b, 1, 11, "#7e4836");
    rect(x + i, b + 1, 1, 2, "#fff1bd");
    rect(x + i, b + 3, 1, 7, i < 0 ? "#ed6943" : "#ff9257");
  }
  disk(x - 13, y + 10, 3, "#fffdf5");
  disk(x + 13, y + 10, 3, "#fffdf5");
}
export function Meadow() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current!;
    let frame = 0;
    let timer: number | undefined;
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    function play() {
      clearInterval(timer);
      draw(canvas);
      if (!document.hidden && !motion.matches)
        timer = window.setInterval(() => draw(canvas, ++frame), 150);
    }
    play();
    motion.addEventListener("change", play);
    document.addEventListener("visibilitychange", play);
    return () => {
      clearInterval(timer);
      motion.removeEventListener("change", play);
      document.removeEventListener("visibilitychange", play);
    };
  }, []);
  return (
    <div className="scene">
      <canvas
        ref={ref}
        width="388"
        height="96"
        role="img"
        aria-label="A little cloud reading on a sunny hillside"
      />
    </div>
  );
}
export function Folk() {
  return (
    <svg width="34" height="29" viewBox="0 0 32 26" aria-hidden="true" shapeRendering="crispEdges">
      <path fill="#3970c7" d="M2 11h3V7h5V4h4V2h8v3h4v5h3v3h2v8h-3v2H4v-2H1v-8h1z" />
      <path fill="#b8dcff" d="M3 13h4V9h5V6h4V4h4v3h4v5h3v3h2v4h-3v2H5v-2H3z" />
      <path fill="white" d="M5 13h2V9h5V6h4V4h4v3h4v5h-6v-2h-5v2H9v3H5z" />
      <path fill="#234475" d="M10 13h2v4h-2zm10 0h2v4h-2zm-6 4h4v2h-4z" />
    </svg>
  );
}
