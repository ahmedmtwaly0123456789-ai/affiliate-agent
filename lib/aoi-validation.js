export function validateSmallAoiDimensions(sideMeters, bufferMeters) {
  const side = Number(sideMeters);
  const buffer = Number(bufferMeters);
  return Number.isFinite(side) && side >= 1 && side <= 10 &&
    Number.isFinite(buffer) && buffer >= 0 && buffer <= 1000;
}
