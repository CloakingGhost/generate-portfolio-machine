// Art-space coordinates keep light attached to the painted windows as each map crops.
const nightLights = {
  village: [909, 1730, [
    [41.2, 83.4, 25], [58.7, 83.4, 25],
    [62.5, 21.4, 21], [78.5, 21.7, 21],
    [58.7, 16.1, 29], [88.4, 16.8, 24],
  ]],
  road: [1536, 1024, [[13.7, 46.9, 32], [26.5, 46.8, 32], [35.4, 46.8, 31]]],
  record: [454, 865, [[85, 14, 10]]],
  workshop: [455, 865, [[9.6, 27, 32], [85, 39, 14]]],
  field: [454, 866, [[85, 31, 13]]],
  link: [455, 866, [[11.6, 23.4, 25], [89, 23.5, 25], [23, 19, 9]]],
  hall: [760, 1140, [
    [38.8, 24.2, 23], [61.4, 24.2, 23],
    [19.5, 52.3, 24], [36.7, 52.1, 24], [63.2, 52.0, 24], [80.2, 52.4, 24],
    [24.4, 84.5, 27], [75.6, 84.5, 27],
  ]],
  glade: [647, 1152, [[39, 34.8, 26], [17, 38, 14]]],
};

function lampMap([width, height, lamps]) {
  const glow = '<radialGradient id="light"><stop stop-color="#fff3b8" stop-opacity=".96"/><stop offset=".13" stop-color="#ffd983" stop-opacity=".87"/><stop offset=".36" stop-color="#ffad48" stop-opacity=".53"/><stop offset=".68" stop-color="#ffaf59" stop-opacity=".18"/><stop offset="1" stop-color="#ffba72" stop-opacity="0"/></radialGradient>';
  const lights = lamps.map(([x, y, radius]) => (
    '<circle cx="'+(width*x/100)+'" cy="'+(height*y/100)+'" r="'+radius+'" fill="url(#light)"/>'
  )).join('');
  const svg = '<svg xmlns="http://www.w3.org/2000/svg" width="'+width+'" height="'+height+'" viewBox="0 0 '+width+' '+height+'" preserveAspectRatio="none"><defs>'+glow+'</defs>'+lights+'</svg>';
  return 'url("data:image/svg+xml,'+encodeURIComponent(svg)+'")';
}

// Local solar palette for the village clock (Korea Standard Time, UTC+09:00).
// Each stop describes night shade, sun rays, window glow and evening warmth.
const sky = [
  [0, 1, 0, 1, 0], [4.75, 1, 0, 1, 0], [5.5, .75, .07, .75, .26],
  [6.5, .26, .69, .23, .38], [7.75, .03, 1, .02, .12],
  [9.5, 0, .77, 0, 0], [11, 0, .32, 0, 0], [13.5, 0, .22, 0, 0],
  [16, 0, .30, 0, .05], [17, .09, .44, .12, .44],
  [18, .41, .26, .61, .84], [19, .84, .03, .96, .24],
  [20, 1, 0, 1, 0], [24, 1, 0, 1, 0],
];

const properties = ['--world-night', '--world-sun', '--world-lamps', '--world-warmth'];

export function daylightAt(date) {
  const hour = (date.getUTCHours() + 9) % 24 + date.getUTCMinutes() / 60;
  const phase = hour < 5 || hour >= 19 ? 'night' : hour < 7 ? 'dawn' : hour < 11 ? 'morning' : hour < 17 ? 'day' : 'dusk';
  const end = sky.findIndex(stop => stop[0] > hour);
  const before = sky[end - 1];
  const after = sky[end];
  const progress = (hour - before[0]) / (after[0] - before[0]);
  return {
    phase,
    values: before.slice(1).map((value, i) => value + (after[i + 1] - value) * progress),
  };
}

const root = document.documentElement;
for (const [scene, lights] of Object.entries(nightLights)) {
  root.style.setProperty('--lamps-'+scene, lampMap(lights));
}

let refreshTimer;
function syncDaylight() {
  clearTimeout(refreshTimer);
  const {phase, values} = daylightAt(new Date());
  root.dataset.daylight = phase;
  properties.forEach((name, i) => root.style.setProperty(name, values[i].toFixed(3)));
  if (!document.hidden) refreshTimer = setTimeout(syncDaylight, 60020 - Date.now() % 60000);
}

syncDaylight();
document.addEventListener('visibilitychange', syncDaylight);
window.addEventListener('pageshow', syncDaylight);
