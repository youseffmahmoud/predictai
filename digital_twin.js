import * as THREE from 'three';
import { OrbitControls } from './vendor/OrbitControls.js';
import { GLTFLoader } from './vendor/loaders/GLTFLoader.js';
import { RoomEnvironment } from './vendor/RoomEnvironment.js';
const $ = id => document.getElementById(id);
// shape: [kind, size..., x, y, z]  X/Y/Z = cylinder axis, b = box, t = ring
const T = 'temperature_c', V = 'vibration_mm_s', I = 'current_a', R = 'rpm', P = 'pressure_bar', Q = 'torque_nm', W = 'tool_wear_min';
const motor = (x, y = 0) => ['motor', 'Drive motor', [T, I], [['X', .65, 1.4, x, y, 0], ['b', .5, .3, .6, x, y + .75, 0]]];
const MODELS = {
  motor: [['housing', 'Motor housing', [T], [['X', 1.1, 2.6, 0, 0, 0]], .35], ['stator', 'Stator', [T, I], [['t', .85, .14, -.7, 0, 0], ['t', .85, .14, 0, 0, 0], ['t', .85, .14, .7, 0, 0]]], ['rotor', 'Rotor', [R], [['X', .6, 1.9, 0, 0, 0], ['b', 1.9, .1, 1.3, 0, 0, 0]], 1, 'x'], ['shaft', 'Output shaft', [Q], [['X', .17, 4.4, .3, 0, 0]], 1, 'x'], ['bde', 'Drive-end bearing', [V], [['t', .35, .13, 1.4, 0, 0]]], ['bnde', 'Non-drive-end bearing', [V], [['t', .35, .13, -1.4, 0, 0]]], ['fan', 'Cooling fan', [], [['b', .15, 1.5, .25, -1.8, 0, 0], ['b', .15, .25, 1.5, -1.8, 0, 0]], 1, 'x'], ['terminal', 'Terminal box', [I], [['b', 1, .45, .8, 0, 1.35, 0]]]],
  pump: [motor(-1.6), ['shaft', 'Coupling and shaft', [V, Q], [['X', .16, 1.6, -.2, 0, 0]], 1, 'x'], ['volute', 'Pump casing', [P, T], [['X', 1.15, .8, 1, 0, 0]], .5], ['impeller', 'Impeller', [R, V], [['b', .3, 1.7, .2, 1, 0, 0], ['b', .3, .2, 1.7, 1, 0, 0]], 1, 'x'], ['inlet', 'Suction pipe', [P], [['X', .35, 1.1, 1.9, 0, 0]]], ['outlet', 'Discharge pipe', [P], [['Y', .3, 1.2, 1, 1.5, 0]]], ['base', 'Base plate', [], [['b', 4.4, .2, 1.8, 0, -1.3, 0]]]],
  compressor: [['tank', 'Air receiver tank', [P], [['X', .8, 3.6, 0, -.8, 0]]], motor(-.9, .55), ['head', 'Compressor head', [T, P], [['b', 1, .9, 1, 1, .5, 0], ['b', 1.2, .1, 1.2, 1, 1.05, 0], ['b', 1.2, .1, 1.2, 1, .8, 0]]], ['wheel', 'Flywheel and drive', [R, V], [['t', .6, .1, .25, .55, 0], ['b', .1, 1.2, .12, .25, .55, 0]], 1, 'x'], ['pipe', 'Discharge line', [P], [['Y', .09, 1.3, 1.7, .1, 0]]]],
  conveyor: [['belt', 'Belt', [V], [['b', 4.4, .1, 1.4, 0, .45, 0], ['b', 4.4, .1, 1.4, 0, -.25, 0]]], ['rollers', 'Drive and tail rollers', [R, V], [['Z', .35, 1.6, -2.2, .1, 0], ['Z', .35, 1.6, 2.2, .1, 0]]], ['frame', 'Frame', [], [['b', 4.4, .15, .1, 0, .1, .85], ['b', 4.4, .15, .1, 0, .1, -.85], ['b', .15, 1.4, 1.7, -1.6, -.8, 0], ['b', .15, 1.4, 1.7, 1.6, -.8, 0]]], ['motor', 'Drive motor and gearbox', [T, I, Q], [['Z', .4, .9, 2.2, .1, 1.4]]], ['load', 'Product on belt', [], [['b', .6, .5, .6, -.7, .8, 0], ['b', .6, .5, .6, .9, .8, 0]]]],
  cnc: [['bed', 'Machine bed', [], [['b', 4, .7, 2.2, 0, -1.1, 0]]], ['table', 'Work table', [V], [['b', 2.2, .2, 1.4, 0, -.6, 0]]], ['column', 'Column', [], [['b', .8, 2.8, 1, 0, .6, -1]]], ['spindle', 'Spindle motor', [T, I, R], [['Y', .45, 1.2, 0, 1.2, 0], ['b', .6, .6, .8, 0, 1.2, -.4]]], ['tool', 'Cutting tool', [W, Q, V], [['Y', .1, .8, 0, .2, 0], ['b', .3, .1, .06, 0, -.2, 0]], 1, 'y'], ['part', 'Workpiece', [], [['b', .8, .3, .6, 0, -.35, 0]]]],
  fan: [['duct', 'Fan casing', [], [['t', 1.5, .12, 0, 0, 0], ['t', 1.5, .12, .6, 0, 0]]], ['blades', 'Impeller blades', [R, V], [['b', .12, 2.8, .45, .3, 0, 0], ['b', .12, .45, 2.8, .3, 0, 0]], 1, 'x'], ['hub', 'Hub and bearing', [V], [['X', .35, .6, .2, 0, 0]]], motor(-1), ['stand', 'Support stand', [], [['b', .3, 1.6, .3, 0, -2, 0], ['b', 2, .15, 1.4, 0, -2.8, 0]]]]
};
const host = $('view');
const renderer = new THREE.WebGLRenderer({ antialias: true }); host.append(renderer.domElement);
const scene = new THREE.Scene(); scene.background = new THREE.Color('#091321');
const camera = new THREE.PerspectiveCamera(42, 1, .1, 100), controls = new OrbitControls(camera, renderer.domElement);
const home = () => { camera.position.set(4.5, 3, 6.5); controls.target.set(0, -.2, 0); controls.update(); }; home(); $('reset').onclick = home;
scene.add(new THREE.HemisphereLight(0xdbe8ff, 0x1a2538, 2.4)); const sun = new THREE.DirectionalLight(0xffffff, 2.2); sun.position.set(4, 7, 5); scene.add(sun);
scene.environment = new THREE.PMREMGenerator(renderer).fromScene(new RoomEnvironment(), .04).texture;
renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = .85;
scene.add(new THREE.GridHelper(14, 28, 0x28415f, 0x16273d).translateY(-3));
// cooling fins around an X-axis body, and bolt circles on its end faces
const fins = (r, len, x = 0, y = 0) => Array.from({ length: 24 }, (_, i) => ['b', len, .2, .045, x, y + Math.cos(i * Math.PI / 12) * r, Math.sin(i * Math.PI / 12) * r, i * Math.PI / 12]);
const bolts = (r, x, y = 0) => Array.from({ length: 8 }, (_, i) => ['X', .07, .16, x, y + Math.cos(i * Math.PI / 4) * r, Math.sin(i * Math.PI / 4) * r]);
MODELS.motor[0][3].push(...fins(1.17, 2.2), ...bolts(.95, 1.34), ...bolts(.95, -1.34), ['b', .6, .3, 2.2, -.9, -1.25, 0], ['b', .6, .3, 2.2, .9, -1.25, 0]);
for (const k of Object.keys(MODELS)) for (const p of MODELS[k]) if (k !== 'motor' && p[0] === 'motor' && p[3][0][1] === .65) p[3].push(...fins(.7, 1.1, p[3][0][3], p[3][0][4]));
const PAINT = { housing: 0x1f5f99, motor: 0x1f5f99, volute: 0x2f7d5b, tank: 0xa8322d, head: 0x4a5563, bed: 0x4b5563, column: 0xd1d5db, belt: 0x202428, duct: 0x6b7280, terminal: 0x2b3440, base: 0x374151, frame: 0xb7791f, stator: 0xb87333, load: 0x9a6b3f, part: 0xb08d57 };
const root = new THREE.Group(); scene.add(root);
let parts = [], data = null, selected = null, request = 0, loaded = '';
function build(type) {
  const k = type.toLowerCase(), key = ['pump', 'compressor', 'conveyor', 'cnc', 'fan'].find(n => k.includes(n)) || 'motor';
  if (key === loaded) return;
  loaded = key; root.clear(); $('cad').textContent = 'Model: simplified drawing, not manufacturer CAD'; selected = null;
  parts = MODELS[key].map(([id, name, sensors, shapes, opacity = 1, spin], n) => {
    const g = new THREE.Group(), pivot = new THREE.Group(), mat = new THREE.MeshStandardMaterial({ color: PAINT[id] ?? 0xaeb8c4, metalness: .7, roughness: .38, transparent: opacity < 1, opacity, depthWrite: opacity === 1 });
    const first = shapes[0], c = spin ? (first[0] === 'b' ? first.slice(4, 7) : first.slice(-3)) : [0, 0, 0];
    pivot.position.set(...c); g.add(pivot); root.add(g);
    for (const s of shapes) {
      const [kind] = s, at = kind === 'b' ? s.slice(4, 7) : s.slice(-3);
      let geo = kind === 'b' ? new THREE.BoxGeometry(s[1], s[2], s[3]) : kind === 't' ? new THREE.TorusGeometry(s[1], s[2], 16, 48).rotateY(Math.PI / 2) : new THREE.CylinderGeometry(s[1], s[1], s[2], 40);
      if (kind === 'X') geo.rotateZ(Math.PI / 2); if (kind === 'Z') geo.rotateX(Math.PI / 2);
      const mesh = new THREE.Mesh(geo, mat); mesh.position.set(...at.map((v, i) => v - c[i])); mesh.userData.n = n; if (kind === 'b') mesh.rotation.x = s[7] || 0; pivot.add(mesh);
    }
    const centre = shapes[0][0] === 'b' ? first.slice(4, 7) : first.slice(-3);
    return { id, base: PAINT[id] ?? 0xaeb8c4, name, sensors, g, pivot, mat, spin, dir: new THREE.Vector3(centre[0] * .5, centre[1] * .5 + (n % 2 ? .6 : 0), centre[2] * .5 + (n - 3) * .25) };
  });
  loadCad(key);
}
// A real CAD export placed at static/cad/<type>.glb replaces the drawn model.
// Meshes or groups named after a part id (e.g. "rotor") stay clickable and colour-coded.
async function loadCad(key) {
  const url = `/static/cad/${key}.glb`;
  if (!(await fetch(url, { method: 'HEAD' })).ok) return;
  new GLTFLoader().load(url, gltf => {
    if (loaded !== key) return;
    const model = gltf.scene, box = new THREE.Box3().setFromObject(model), size = box.getSize(new THREE.Vector3());
    const scale = 4 / Math.max(size.x, size.y, size.z);
    model.scale.setScalar(scale); model.position.copy(box.getCenter(new THREE.Vector3()).multiplyScalar(-scale));
    model.traverse(o => {
      if (!o.isMesh) return;
      for (let a = o; a; a = a.parent) {
        const n = parts.findIndex(p => p.id === a.name.toLowerCase());
        if (n >= 0) { o.userData.n = n; o.material = parts[n].mat; parts[n].mat.transparent = false; parts[n].mat.opacity = 1; parts[n].mat.depthWrite = true; break; }
      }
    });
    root.clear(); root.add(model); $('cad').textContent = 'Model: imported CAD file';
  });
}
const el = (tag, text, parent) => { const e = document.createElement(tag); e.textContent = text; parent.append(e); return e; };
const list = (id, rows, empty) => { $(id).replaceChildren(); if (!rows.length) el('p', empty, $(id)); rows.forEach(r => el('p', r, $(id))); };
const reading = () => data?.readings[+$('time').value];
function level(p) {
  const r = reading(); if (!r) return 0;
  const latest = +$('time').value === data.readings.length - 1;
  const open = latest ? data.alerts.filter(a => a.status !== 'resolved' && p.sensors.includes(a.sensor_key)) : [];
  if (open.some(a => a.severity === 'critical')) return 2;
  return open.length || r.breaches.some(k => p.sensors.includes(k)) ? 1 : 0;
}
function show() {
  const r = reading();
  parts.forEach(p => { const l = level(p); p.mat.color.set(l === 2 ? '#ef4444' : l === 1 ? '#f59e0b' : p.base); p.mat.emissive.set(p === selected ? '#1d4ed8' : '#000'); });
  list('vals', r ? Object.entries(r.values).map(([k, v]) => `${k}: ${v}`) : [], 'No readings.');
  $('stamp').textContent = r ? `${new Date(r.time).toLocaleString()} · source: ${r.source}` : 'No data';
  if (!selected) return;
  $('pname').textContent = selected.name;
  const rows = selected.sensors.filter(k => r?.values[k] !== undefined).map(k => `${k}: ${r.values[k]}${r.breaches.includes(k) ? ' (outside limit)' : ''}`);
  data.alerts.filter(a => a.status !== 'resolved' && selected.sensors.includes(a.sensor_key)).forEach(a => rows.push(`${a.severity} alert: ${a.description}`));
  list('pinfo', rows, 'No sensor data is mapped to this part.');
}
function order(title, alert, parent) {
  if (!CAN_EDIT) return;
  const b = el('button', 'Create work order', parent); b.className = 'btn secondary';
  b.onclick = () => { const f = $('wo'); f.action = `/twin/${$('m').value}/work-order`; f.elements.title.value = title; f.alert_id.value = alert; f.submit(); };
}
const ADVICE = { temperature_c: 'Check cooling, airflow and load.', vibration_mm_s: 'Inspect bearings, alignment and mounting.', current_a: 'Check electrical supply and mechanical load.', pressure_bar: 'Check valves, seals and piping for blockage or leaks.', rpm: 'Check speed control and drive.', torque_nm: 'Check for overload or jamming.', tool_wear_min: 'Inspect the tool and plan replacement.' };
function summary() {
  const { health, risk, ai, alerts } = data;
  $('health').textContent = health === null ? 'Health score: not enough data' : `Health ${health}/100 · ${risk} risk`;
  $('why').textContent = 'Rule-based from limits, anomaly result and open alerts. It is not a failure probability.';
  const box = $('ai'); box.replaceChildren();
  el('p', !ai ? 'Anomaly detection needs at least 30 complete readings.' : ai.anomalous ? 'The latest reading is unusual for this machine.' : 'The latest reading matches the usual pattern.', box);
  const keys = new Set(data.readings.at(-1)?.breaches || []);
  if (ai?.anomalous) ai.factors.slice(0, 2).forEach(f => keys.add(f[0]));
  keys.forEach(k => { const p = el('p', `${k}: ${ADVICE[k] || 'Inspect the related system.'} `, box); order(`Inspect ${k}`, 0, p); });
  if (ai) el('p', 'Top factors (SHAP): ' + ai.factors.slice(0, 3).map(f => `${f[0]} ${f[2] > 0 ? '+' : ''}${f[2].toFixed(2)}`).join(', '), box);
  list('alerts', [], 'No alerts recorded.'); if (alerts.length) $('alerts').replaceChildren();
  alerts.forEach(a => { const p = el('p', `${a.severity} · ${a.status} · ${a.title}. ${a.description} `, $('alerts')); if (a.status !== 'resolved' && !data.orders.length) order(a.title, a.id, p); });
  list('orders', data.orders.map(o => `#${o.id} ${o.title} · ${o.status} · ${o.created_at}`), 'No work orders yet.');
  const series = { health: data.readings.map(x => x.health) };
  data.readings.forEach(x => Object.entries(x.values).forEach(([k, v]) => (series[k] ||= []).push(v)));
  $('live').innerHTML = Object.entries(series).map(([k, a]) => {
    const v = a.filter(Number.isFinite); if (!v.length) return '';
    const lo = Math.min(...v), span = Math.max(...v) - lo || 1, d = v.at(-1) - v[0];
    return `<div><small>${k.replace(/\W/g, '')}</small><b>${v.at(-1)} (${d >= 0 ? '+' : ''}${d.toFixed(1)})</b><svg viewBox="0 0 200 60"><polyline fill="none" stroke="#38bdf8" stroke-width="2" points="${v.map((y, i) => `${i * 200 / (v.length - 1 || 1)},${55 - (y - lo) / span * 50}`).join(' ')}"/></svg></div>`;
  }).join('');
}
async function load() {
  const mine = ++request;
  try {
    const res = await fetch(`/api/twin/${$('m').value}`); if (!res.ok) throw 0;
    const next = await res.json(); if (mine !== request) return;
    const atEnd = !data || +$('time').value >= data.readings.length - 1;
    data = next; build(data.type); $('time').max = Math.max(0, data.readings.length - 1); if (atEnd) $('time').value = $('time').max;
    summary(); show();
  } catch { build('motor'); $('stamp').textContent = 'Telemetry unavailable'; }
}
$('m').value = new URLSearchParams(location.search).get('machine_id') || $('m').value;
$('m').onchange = () => { data = null; load(); }; $('time').oninput = show;
load(); setInterval(load, 10000);
const ray = new THREE.Raycaster(); let down;
renderer.domElement.onpointerdown = e => down = [e.clientX, e.clientY];
renderer.domElement.onpointerup = e => {
  if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 5) return;
  const r = renderer.domElement.getBoundingClientRect();
  ray.setFromCamera({ x: (e.clientX - r.left) / r.width * 2 - 1, y: 1 - (e.clientY - r.top) / r.height * 2 }, camera);
  const hits = ray.intersectObjects(root.children, true), hit = hits.find(h => !h.object.material.transparent) || hits[0];
  if (hit && parts[hit.object.userData.n]) { selected = parts[hit.object.userData.n]; show(); }
};
let angle = 0;
renderer.setAnimationLoop(now => {
  const w = host.clientWidth; if (renderer.domElement.clientWidth !== w) { renderer.setSize(w, 440); camera.aspect = w / 440; camera.updateProjectionMatrix(); }
  const v = reading()?.values || {};
  if ($('spin').checked) angle += (v.rpm || 0) / 60000;
  root.position.y = $('spin').checked ? Math.sin(now / 18) * Math.min(v.vibration_mm_s || 0, 12) * .003 : 0;
  parts.forEach(p => { p.g.position.lerp($('ex').checked ? p.dir : new THREE.Vector3(), .1); if (p.spin) p.pivot.rotation[p.spin] = angle * 4; });
  controls.update(); renderer.render(scene, camera);
});
