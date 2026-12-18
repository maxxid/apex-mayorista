// Genera los íconos PWA de Apex Mayorista (fondo verde + letra M blanca).
// Se ejecuta a mano con `node generate-icons.cjs`; los PNG quedan en public/icons.
const fs = require('fs');
const path = require('path');
const zlib = require('zlib');

const iconsDir = path.join(__dirname, 'public', 'icons');
fs.mkdirSync(iconsDir, { recursive: true });

function crc32(buf) {
  const table = [];
  for (let i = 0; i < 256; i++) {
    let c = i;
    for (let j = 0; j < 8; j++) c = (c & 1) ? (0xEDB88320 ^ (c >>> 1)) : (c >>> 1);
    table[i] = c;
  }
  let crc = 0xFFFFFFFF;
  for (let i = 0; i < buf.length; i++) crc = table[(crc ^ buf[i]) & 0xFF] ^ (crc >>> 8);
  return (crc ^ 0xFFFFFFFF) >>> 0;
}

function createChunk(type, data) {
  const len = Buffer.alloc(4);
  len.writeUInt32BE(data.length, 0);
  const typeBuf = Buffer.from(type);
  const crcBuf = Buffer.alloc(4);
  crcBuf.writeUInt32BE(crc32(Buffer.concat([typeBuf, data])), 0);
  return Buffer.concat([len, typeBuf, data, crcBuf]);
}

function segDist(px, py, ax, ay, bx, by) {
  const dx = bx - ax, dy = by - ay;
  const len2 = dx * dx + dy * dy || 1;
  const t = Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / len2));
  const x = ax + t * dx, y = ay + t * dy;
  return Math.hypot(px - x, py - y);
}

const FONDO = [5, 150, 105]; // emerald-600 #059669
const BLANCO = [255, 255, 255];

function colorAt(nx, ny) {
  const grosor = 0.105;
  const dist = Math.min(
    segDist(nx, ny, 0.25, 0.73, 0.25, 0.27),
    segDist(nx, ny, 0.25, 0.27, 0.50, 0.58),
    segDist(nx, ny, 0.50, 0.58, 0.75, 0.27),
    segDist(nx, ny, 0.75, 0.27, 0.75, 0.73),
  );
  return dist <= grosor / 2 ? BLANCO : FONDO;
}

function createIconPNG(size) {
  const signature = Buffer.from([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]);
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(size, 0);
  ihdr.writeUInt32BE(size, 4);
  ihdr[8] = 8; ihdr[9] = 6; ihdr[10] = 0; ihdr[11] = 0; ihdr[12] = 0;

  const raw = Buffer.alloc(size * (size * 4 + 1));
  const ss = 3; // supersampling para bordes suaves
  for (let y = 0; y < size; y++) {
    const rowStart = y * (size * 4 + 1);
    raw[rowStart] = 0;
    for (let x = 0; x < size; x++) {
      let r = 0, g = 0, b = 0;
      for (let sy = 0; sy < ss; sy++) {
        for (let sx = 0; sx < ss; sx++) {
          const nx = (x + (sx + 0.5) / ss) / size;
          const ny = (y + (sy + 0.5) / ss) / size;
          const c = colorAt(nx, ny);
          r += c[0]; g += c[1]; b += c[2];
        }
      }
      const n = ss * ss;
      const p = rowStart + 1 + x * 4;
      raw[p] = Math.round(r / n);
      raw[p + 1] = Math.round(g / n);
      raw[p + 2] = Math.round(b / n);
      raw[p + 3] = 255;
    }
  }
  const idat = createChunk('IDAT', zlib.deflateSync(raw));
  return Buffer.concat([
    signature,
    createChunk('IHDR', ihdr),
    idat,
    createChunk('IEND', Buffer.alloc(0)),
  ]);
}

for (const [name, size] of [['icon-180.png', 180], ['icon-192.png', 192], ['icon-512.png', 512]]) {
  fs.writeFileSync(path.join(iconsDir, name), createIconPNG(size));
  console.log(`Created ${name} (${size}x${size})`);
}
console.log('Apex Mayorista icons created successfully!');
