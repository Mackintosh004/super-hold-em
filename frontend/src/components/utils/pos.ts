// src/components/utils/pos.ts
export function posOnEllipse(angleDeg: number, a = 45, b = 38) {
  const rad = (angleDeg * Math.PI) / 180;
  const x = 50 + a * Math.cos(rad);
  const y = 50 + b * Math.sin(rad);
  return { left: `${x}%`, top: `${y}%` };
}

export function seatAngles(total: number, heroIndex: number) {
  const arr = new Array(total).fill(0);
  arr[heroIndex] = 90;
  const others = [...Array(total).keys()].filter(i => i !== heroIndex);
  const step = 360 / total;
  let k = 0;
  for (const i of others) arr[i] = (90 + step * (++k)) % 360;
  return arr;
}
