#!/usr/bin/env node
/**
 * Zero-dependency static site builder for canlive (GitHub Pages).
 *
 * Copies public/ -> site/ and data/ -> site/data/, writes .nojekyll, and
 * emits site/data/manifest.json with SHA-256 checksums, raw/gzip byte sizes,
 * and per-metro area and school coverage counts.
 */

import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT = path.resolve(__dirname, '..');
const PUBLIC_DIR = path.join(ROOT, 'public');
const DATA_DIR = path.join(ROOT, 'data');
const OUT_DIR = path.join(ROOT, 'site');

function copyDirRecursive(src, dest) {
  fs.mkdirSync(dest, { recursive: true });
  for (const entry of fs.readdirSync(src, { withFileTypes: true })) {
    const srcPath = path.join(src, entry.name);
    const destPath = path.join(dest, entry.name);
    if (entry.isDirectory()) {
      copyDirRecursive(srcPath, destPath);
    } else if (entry.isFile()) {
      fs.copyFileSync(srcPath, destPath);
    }
  }
}

function listFilesRecursive(dir, baseDir = dir) {
  const results = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true }).sort((a, b) => a.name.localeCompare(b.name))) {
    const fullPath = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      results.push(...listFilesRecursive(fullPath, baseDir));
    } else if (entry.isFile()) {
      results.push(path.relative(baseDir, fullPath).split(path.sep).join('/'));
    }
  }
  return results;
}

function formatKB(bytes) {
  return `${(bytes / 1024).toFixed(1)} KB`;
}

// 1. Clean and recreate ./site/
fs.rmSync(OUT_DIR, { recursive: true, force: true });
fs.mkdirSync(OUT_DIR, { recursive: true });

// 2. Copy public/ -> site/ and data/ -> site/data/
copyDirRecursive(PUBLIC_DIR, OUT_DIR);
const outDataDir = path.join(OUT_DIR, 'data');
copyDirRecursive(DATA_DIR, outDataDir);

// 3. Remove any stale manifest before hashing so manifest never self-references
const manifestPath = path.join(outDataDir, 'manifest.json');
fs.rmSync(manifestPath, { force: true });

// 4. Write empty .nojekyll for GitHub Pages
fs.writeFileSync(path.join(OUT_DIR, '.nojekyll'), '');

// 5. Compute SHA-256, raw bytes, and gzipped bytes for every JSON/GeoJSON file in site/data/
const dataFiles = listFilesRecursive(outDataDir).filter((rel) =>
  rel.endsWith('.json') || rel.endsWith('.geojson')
);

let totalRawBytes = 0;
let totalGzipBytes = 0;
const files = {};

for (const rel of dataFiles) {
  const fullPath = path.join(outDataDir, rel);
  const buf = fs.readFileSync(fullPath);
  const sha256 = crypto.createHash('sha256').update(buf).digest('hex');
  const gzipBytes = zlib.gzipSync(buf, { level: 9 }).length;
  totalRawBytes += buf.length;
  totalGzipBytes += gzipBytes;
  files[rel] = {
    rawBytes: buf.length,
    gzipBytes,
    sha256
  };
}

// 6. Compute per-metro area counts and school coverage counts
const config = JSON.parse(fs.readFileSync(path.join(outDataDir, 'config.json'), 'utf8'));
const metros = [];
let totalAreas = 0;

for (const m of config.metros) {
  const relData = m.id === 'gta' ? 'gta-real.json' : `metros/${m.id}-real.json`;
  const raw = JSON.parse(fs.readFileSync(path.join(outDataDir, relData), 'utf8'));
  const areas = raw.neighbourhoods || [];
  const elemScoredAreas = areas.filter((a) => a.schools && a.schools.eqaoAvgPct != null).length;
  const hsScoredAreas = areas.filter((a) => a.highSchools && a.highSchools.eqaoAvgPct != null).length;

  const elemOverlayRel = `overlays/schools-${m.id}.geojson`;
  const hsOverlayRel = `overlays/high-schools-${m.id}.geojson`;
  const elemOverlayPath = path.join(outDataDir, elemOverlayRel);
  const hsOverlayPath = path.join(outDataDir, hsOverlayRel);

  const elemOverlayCount = fs.existsSync(elemOverlayPath)
    ? (JSON.parse(fs.readFileSync(elemOverlayPath, 'utf8')).features || []).length
    : 0;
  const hsOverlayCount = fs.existsSync(hsOverlayPath)
    ? (JSON.parse(fs.readFileSync(hsOverlayPath, 'utf8')).features || []).length
    : 0;

  totalAreas += areas.length;
  metros.push({
    id: m.id,
    label: m.label,
    province: m.province,
    areaCount: areas.length,
    schoolProvince: (raw.meta && raw.meta.schoolMetrics && raw.meta.schoolMetrics.province) || m.province,
    hasSchoolScores: raw.meta && raw.meta.schoolMetrics ? Boolean(raw.meta.schoolMetrics.hasScores) : true,
    elemScoredAreas,
    hsScoredAreas,
    elemOverlayCount,
    hsOverlayCount
  });
}

const manifest = {
  name: 'canlive',
  generatedAtUtc: new Date().toISOString(),
  totalAreas,
  fileCount: dataFiles.length,
  totalRawBytes,
  totalGzipBytes,
  metros,
  files
};

fs.writeFileSync(manifestPath, JSON.stringify(manifest, null, 2) + '\n');

console.log(
  `Built ./site/ — ${dataFiles.length} data files, ${totalAreas} areas across ${metros.length} metros ` +
  `(${formatKB(totalRawBytes)} raw / ${formatKB(totalGzipBytes)} gzip)`
);
for (const m of metros) {
  console.log(
    `  - ${m.label.padEnd(10)} (${m.province}): ${String(m.areaCount).padStart(3)} areas | ` +
    `elem ${m.elemScoredAreas}/${m.areaCount} (${m.elemOverlayCount} pins) | ` +
    `hs ${m.hsScoredAreas}/${m.areaCount} (${m.hsOverlayCount} pins)`
  );
}
console.log(`Manifest written to site/data/manifest.json`);
