'use strict';

const express = require('express');
const compression = require('compression');
const fs = require('fs');
const path = require('path');

const app = express();
const PORT = Number(process.env.PORT) || 8080;
const HOST = process.env.K_SERVICE ? '0.0.0.0' : '127.0.0.1';

app.disable('x-powered-by');
app.use(compression());
app.use(express.json());

const REAL_DATA_PATH = path.join(__dirname, 'data', 'gta-real.json');
const BOUNDARIES_PATH = path.join(__dirname, 'data', 'gta-boundaries.geojson');

const CONFIG_PATH = path.join(__dirname, 'data', 'config.json');
const {
  dimensions: DIMENSIONS,
  personas: PERSONAS,
  dealBreakers: DEAL_BREAKERS,
  metros: METROS
} = JSON.parse(fs.readFileSync(CONFIG_PATH, 'utf8'));
const METRO_MAP = new Map(METROS.map((m) => [m.id, m]));

const metroDataCache = new Map();
const metroGeoCache = new Map();

function resolveMetroId(req) {
  const m = String(req.query.metro || 'gta').toLowerCase();
  return METRO_MAP.has(m) ? m : 'gta';
}

function getMetroData(metroId) {
  if (!metroDataCache.has(metroId)) {
    const filePath = metroId === 'gta'
      ? REAL_DATA_PATH
      : path.join(__dirname, 'data', 'metros', `${metroId}-real.json`);
    metroDataCache.set(metroId, JSON.parse(fs.readFileSync(filePath, 'utf8')));
  }
  return metroDataCache.get(metroId);
}

function getMetroBoundaries(metroId) {
  if (!metroGeoCache.has(metroId)) {
    const filePath = metroId === 'gta'
      ? BOUNDARIES_PATH
      : path.join(__dirname, 'data', 'metros', `${metroId}-boundaries.geojson`);
    metroGeoCache.set(metroId, fs.readFileSync(filePath, 'utf8'));
  }
  return metroGeoCache.get(metroId);
}

// Live Environment Canada AQHI cache per metro (30-min TTL, zero API key)
const aqhiCaches = new Map();

async function getLiveAqhi(metroId) {
  const now = Date.now();
  const prev = aqhiCaches.get(metroId);
  if (prev && now - prev.fetchedAt < 30 * 60 * 1000 && prev.stations.length > 0) {
    return prev;
  }
  const bbox = (METRO_MAP.get(metroId) || METROS[0]).aqhiBbox;
  let result = prev || { fetchedAt: 0, stations: [] };
  try {
    const url = `https://api.weather.gc.ca/collections/aqhi-observations-realtime/items?f=json&bbox=${bbox}&limit=250`;
    const resp = await fetch(url, {
      headers: { 'User-Agent': 'canlive/1.0' },
      signal: AbortSignal.timeout(6000)
    });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const json = await resp.json();
    const latestByName = new Map();
    for (const ft of json.features || []) {
      const p = ft.properties || {};
      const coords = ft.geometry?.coordinates;
      if (!coords || p.aqhi == null) continue;
      const name = p.location_name_en || p.location_id;
      const dt = p.observation_datetime || '';
      const existing = latestByName.get(name);
      if (!existing || dt > existing.observedAt) {
        latestByName.set(name, {
          name,
          aqhi: Number(Number(p.aqhi).toFixed(1)),
          observedAt: dt,
          lng: coords[0],
          lat: coords[1]
        });
      }
    }
    const stations = Array.from(latestByName.values());
    if (stations.length > 0) {
      result = { fetchedAt: now, stations };
      aqhiCaches.set(metroId, result);
    }
  } catch (err) {
    console.warn(`Live ECCC AQHI fetch skipped (${metroId}):`, err.message);
  }
  return result;
}

app.use(
  '/data',
  express.static(path.join(__dirname, 'data'), {
    maxAge: 0,
    etag: true,
    setHeaders: (res) => {
      res.setHeader('Cache-Control', 'no-cache');
    }
  })
);

app.use(
  express.static(path.join(__dirname, 'public'), {
    maxAge: 0,
    etag: true,
    setHeaders: (res) => {
      res.setHeader('Cache-Control', 'no-cache');
    }
  })
);

app.get('/api/health', (_req, res) => {
  const d = getMetroData('gta');
  res.json({ ok: true, metros: METROS.length, gtaAreas: d.neighbourhoods.length, openData: true });
});

app.get('/api/data', (req, res) => {
  const metroId = resolveMetroId(req);
  const d = getMetroData(metroId);
  res.json({
    metroId,
    metros: METROS.map(({ id, label, full, province }) => ({ id, label, full, province })),
    meta: d.meta,
    dimensions: DIMENSIONS,
    personas: PERSONAS,
    dealBreakers: DEAL_BREAKERS,
    neighbourhoods: d.neighbourhoods
  });
});

app.get('/api/boundaries', (req, res) => {
  const metroId = resolveMetroId(req);
  res.setHeader('Content-Type', 'application/geo+json; charset=utf-8');
  res.setHeader('Cache-Control', 'no-cache');
  res.send(getMetroBoundaries(metroId));
});

const ALLOWED_OVERLAYS = new Set([
  'transit-lines',
  'transit-stations',
  'transit-lines-vancouver',
  'transit-stations-vancouver',
  'transit-lines-montreal',
  'transit-stations-montreal',
  'transit-lines-calgary',
  'transit-stations-calgary',
  'transit-lines-ottawa',
  'transit-stations-ottawa',
  'transit-lines-halifax',
  'transit-stations-halifax',
  'transit-lines-edmonton',
  'transit-stations-edmonton',
  'transit-lines-hamilton',
  'transit-stations-hamilton',
  'transit-lines-quebec',
  'transit-stations-quebec',
  'transit-lines-winnipeg',
  'transit-stations-winnipeg',
  'risk-corridors',
  'schools-gta',
  'schools-ottawa',
  'schools-vancouver',
  'schools-calgary',
  'schools-hamilton',
  'high-schools-gta',
  'high-schools-vancouver',
  'high-schools-montreal',
  'high-schools-calgary',
  'high-schools-ottawa',
  'high-schools-halifax',
  'high-schools-edmonton',
  'high-schools-hamilton',
  'high-schools-quebec',
  'high-schools-winnipeg'
]);
const overlayCache = new Map();

app.get('/api/overlays/:name', (req, res) => {
  const name = req.params.name;
  if (!ALLOWED_OVERLAYS.has(name)) {
    return res.status(404).json({ error: 'Unknown overlay' });
  }
  if (!overlayCache.has(name)) {
    const filePath = path.join(__dirname, 'data', 'overlays', `${name}.geojson`);
    if (!fs.existsSync(filePath)) {
      return res.status(404).json({ error: 'Overlay not generated' });
    }
    overlayCache.set(name, fs.readFileSync(filePath, 'utf8'));
  }
  res.setHeader('Content-Type', 'application/geo+json; charset=utf-8');
  res.setHeader('Cache-Control', 'no-cache');
  res.send(overlayCache.get(name));
});

app.get('/api/aqhi', async (req, res) => {
  const metroId = resolveMetroId(req);
  const live = await getLiveAqhi(metroId);
  res.json({
    metroId,
    source: 'Environment and Climate Change Canada (api.weather.gc.ca)',
    fetchedAt: live.fetchedAt ? new Date(live.fetchedAt).toISOString() : null,
    stations: live.stations
  });
});

app.get('*', (_req, res) => {
  res.sendFile(path.join(__dirname, 'public', 'index.html'));
});

app.listen(PORT, HOST, () => {
  console.log(`canlive listening on http://localhost:${PORT}`);
});
