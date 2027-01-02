export function isValidRawDimension(value) {
  if (typeof value === "number") return Number.isFinite(value);
  if (typeof value === "string") return value.trim() !== "" && Number.isFinite(Number(value));
  return false;
}

export function validateSmallAoiDimensions(sideMeters, bufferMeters) {
  if (!isValidRawDimension(sideMeters) || !isValidRawDimension(bufferMeters)) return false;
  const side = Number(sideMeters);
  const buffer = Number(bufferMeters);
  return side >= 1 && side <= 30 && buffer >= 0 && buffer <= 1000;
}
