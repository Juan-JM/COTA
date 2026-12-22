export function nearest(times: number[], instant: number) {
  let lo = 0,
    hi = times.length - 1;
  while (lo < hi) {
    const mid = Math.floor((lo + hi + 1) / 2);
    if (times[mid] <= instant + 0.000001) lo = mid;
    else hi = mid - 1;
  }
  return lo;
}
export function region(
  x: number,
  y: number,
  width: number,
  height: number,
  zoom: number,
) {
  const w = Math.max(1, Math.round(width / (3 * zoom))),
    h = Math.max(1, Math.round(height / (3 * zoom)));
  return [
    Math.min(width - w, Math.max(0, Math.round(x * width - w / 2))),
    Math.min(height - h, Math.max(0, Math.round(y * height - h / 2))),
    w,
    h,
  ];
}
