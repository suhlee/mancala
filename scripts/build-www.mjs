#!/usr/bin/env node
/**
 * www/ 를 만든다 — 플레이스토어용 Capacitor 앱이 담는 웹 자산.
 *
 * index.html 은 미니앱과 똑같은 한 파일이고, sounds/ 의 mp3 들이 그 옆에 같이 들어간다.
 * 앱은 네트워크 없이 이 폴더만으로 돌아야 하므로, 밖에서 불러오는 것이 하나라도 있으면
 * 조용히 넘어가지 않고 여기서 실패한다(플레이스토어 심사·오프라인 실행 모두 같은 이유).
 *
 *   node scripts/build-www.mjs
 */
import { cp, mkdir, readdir, readFile, rm, stat, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const WWW = path.join(ROOT, 'www');
const PAGE = path.join(ROOT, 'index.html');
const SOUNDS = path.join(ROOT, 'sounds');

/** 앱 안에서는 이 표시가 있어 원격 대전(서버 필요) 카드를 아예 감춘다. */
const STANDALONE_FLAG = '  <script>window.MANCALA_STANDALONE = true;</script>\n';

function fail(message) {
  console.error('✗ ' + message);
  process.exit(1);
}

const html = await readFile(PAGE, 'utf8');

// 1) 밖에서 불러오는 자원이 없는지 — 앱은 오프라인이라 하나라도 있으면 빈칸으로 보인다.
const external = html.match(/(?:src|href)\s*=\s*["'](?:https?:)?\/\/[^"']+/gi) || [];
if (external.length) fail('index.html 이 바깥 주소를 불러옵니다: ' + external.join(', '));

// 2) 표시를 넣는다(이미 있으면 그대로).
let out = html;
if (!out.includes('window.MANCALA_STANDALONE = true')) {
  const head = out.match(/<head[^>]*>\n/);
  if (!head) fail('index.html 에서 <head> 를 찾지 못했습니다');
  out = out.replace(head[0], head[0] + STANDALONE_FLAG);
}

await rm(WWW, { recursive: true, force: true });
await mkdir(WWW, { recursive: true });
await writeFile(path.join(WWW, 'index.html'), out, 'utf8');

// 3) 사운드 — 페이지가 부르는 파일이 전부 있는지 확인하고 함께 복사한다.
const used = [...html.matchAll(/new Audio\('([^']+)'\)/g)].map((m) => m[1]);
const missing = [];
for (const rel of used) {
  try {
    await stat(path.join(ROOT, rel));
  } catch {
    missing.push(rel);
  }
}
if (missing.length) fail('페이지가 부르는데 없는 사운드: ' + missing.join(', '));

const files = (await readdir(SOUNDS)).filter((f) => f.endsWith('.mp3'));
await cp(SOUNDS, path.join(WWW, 'sounds'), { recursive: true });

const size = (await stat(path.join(WWW, 'index.html'))).size;
console.log(`✓ www/ — index.html ${(size / 1024).toFixed(1)} KB, 사운드 ${files.length}개`);
console.log(`  ${files.join(' ')}`);
