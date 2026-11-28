const fs = require('fs');

const read = path => fs.readFileSync(path, 'utf8');
const quote = value => JSON.stringify(value);
const config = read('supabase-app/config.js');
const css = read('supabase-app/style.css');
const app = read('supabase-app/app.js')
  .replace(/^import[^\n]*\n/gm, '')
  .trim();

const urlMatch = config.match(/SUPABASE_URL\s*=\s*["']([^"']+)["']/);
const keyMatch = config.match(/SUPABASE_PUBLISHABLE_KEY\s*=\s*["']([^"']+)["']/);
if (!urlMatch || !keyMatch) throw new Error('config.js missing SUPABASE_URL or SUPABASE_PUBLISHABLE_KEY');
if (app.includes('</scr' + 'ipt>')) throw new Error('app.js contains a script closing tag');

const html = `<!doctype html>
<html lang="ms" data-theme="dark">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>MIM ATTENDENCE</title>
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  <style>
${css}
  </style>
</head>
<body>
  <div id="app"></div>
  <script type="module">
import { createClient } from 'https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2/+esm';

const SUPABASE_URL = ${quote(urlMatch[1])};
const SUPABASE_PUBLISHABLE_KEY = ${quote(keyMatch[1])};

${app}
  </script>
</body>
</html>
`;

fs.mkdirSync('docs', { recursive: true });
fs.writeFileSync('supabase-app/index.html', html);
fs.writeFileSync('docs/index.html', html);
fs.writeFileSync('docs/.nojekyll', '');
process.stdout.write(`built supabase-app/index.html + docs/index.html (${html.length} bytes)\n`);
