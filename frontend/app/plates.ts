/**
 * Teller-Illustrationen (LP-24).
 *
 * Gezeichnete Platzhalter statt Fotos: prozedural erzeugte SVGs, dieselbe
 * Bildsprache wie im Design-Entwurf. Kein Bild, kein Netzwerk, kein Layout-
 * Sprung. Herkunft: Design-Paket "Sprossa Landingpage" (30.12.2026).
 */

let sd: number = 1;const R = (): number =>(sd=(sd*16807)%2147483647)/2147483647;
const sc = (n: number, r: number, f: (x: any, y: any, t: any) => string, cx = 50, cy = 50): string =>Array.from({length:n},()=>{const a=R()*6.283,q=Math.sqrt(R())*r;return f((cx+Math.cos(a)*q).toFixed(1),(cy+Math.sin(a)*q).toFixed(1),(R()*360).toFixed(0))}).join('');
const C = (x: any, y: any, r: any, f: string, e = ''): string =>`<circle cx="${x}" cy="${y}" r="${r}" fill="${f}" ${e}/>`
const E = (x: any, y: any, a: any, b: any, f: string, t: any = 0): string =>`<ellipse cx="${x}" cy="${y}" rx="${a}" ry="${b}" fill="${f}" transform="rotate(${t} ${x} ${y})"/>`;
const leaf = (x: any, y: any, t: any, k = 1, f = '#4c9a4a'): string =>`<path d="M0-${5*k}C${4*k}-${2*k} ${3*k} ${4*k} 0 ${5*k}C-${3*k} ${4*k}-${4*k}-${2*k} 0-${5*k}Z" fill="${f}" transform="translate(${x} ${y}) rotate(${t})"/>`;
const rice = (cx: number, cy: number, r: number, n = 70): string =>C(cx,cy,r,'#f1e9d6')+sc(n,r-1,(x: any, y: any, t: any) =>E(x,y,1.9,.75,'#fffdf6',t),cx,cy);
const stew = (cx: number, cy: number, r: number, n = 1): string =>C(cx,cy,r,'#a33a20')+C(cx-r*.15,cy-r*.15,r*.8,'#b84a28')+sc(20*n,r-4,(x: any, y: any, t: any) =>E(x,y,3.3,2.1,'#6d1f1c',t)+E(x-.6,y-.7,1.5,.5,'#a4504a',t),cx,cy)+sc(24*n,r-3,(x: any, y: any) =>C(x,y,1.35,'#f4c44f'),cx,cy)+sc(9*n,r-4,(x: any, y: any, t: any) =>`<rect x="${x-1.6}" y="${y-1.6}" width="3.4" height="3" rx=".8" fill="#e2572f" transform="rotate(${t} ${x} ${y})"/>`,cx,cy);
const strands = (c1: string, c2: string, n: number, r: number): string =>sc(n,r,(x: any, y: any, t: any) =>`<path d="M-9 0C-5-7 5 6 10-1" fill="none" stroke="${t%2?c1:c2}" stroke-width="1.9" stroke-linecap="round" transform="translate(${x} ${y}) rotate(${t})"/>`);
const wedge = (t: any): string =>`<g transform="rotate(${t} 50 50) translate(50 47)"><path d="M0 0 13-25Q0-33-13-25Z" fill="#a86c25" transform="translate(1 2)"/><path d="M0 0 13-25Q0-33-13-25Z" fill="#edbd68"/><path d="M0 0 13-25 11-26 0-3-11-26-13-25Z" fill="#f7d58d"/>${[[-3,-20],[4,-23],[2,-13],[-6,-25],[6,-18]].map(p=>E(p[0],p[1],2,1.2,'#b9742c',30)).join('')}</g>`;
const F: Record<string, () => string> = {quesadilla:()=>[0,72,144,216].map(wedge).join('')+C(33,34,9,'#fff')+C(33,34,7.4,'#cf4326')+sc(6,5,(x: any, y: any) =>C(x,y,1.1,'#f0a03c'),33,34)+leaf(48,50,20,1.1)+leaf(54,48,95,1),
chili:()=>C(50,50,34,'#2f5d6b')+stew(50,50,31)+E(55,45,8,6.5,'#fff8ea',20)+leaf(54,44,40,1.1)+leaf(60,47,110,.9),
chilirice:()=>rice(38,48,22,90)+stew(62,54,19,.7)+leaf(50,38,30,1.1)+leaf(56,40,100,.9),
teriyaki:()=>rice(37,45,21,90)+[0,1,2,3,4].map(i=>`<rect x="${50+i*1.5}" y="${34+i*7.4}" width="25" height="6.4" rx="3" fill="#7b3a14" transform="rotate(-14 62 50)"/><rect x="${52+i*1.5}" y="${35+i*7.4}" width="17" height="1.7" rx=".8" fill="#d08a45" transform="rotate(-14 62 50)"/>`).join('')+sc(16,13,(x: any, y: any, t: any) =>E(x,y,1,.55,'#fff1cf',t),64,51)+[[30,69],[41,72],[36,64]].map(p=>C(p[0],p[1],6,'#3f8a3e')+C(p[0]-1.6,p[1]-2,3.6,'#66ab55')).join(''),
burger:()=>sc(30,24,(x: any, y: any, t: any) =>leaf(x,y,t,1.3,'#7fbf57'),41,47)+C(41,47,23,'#5a2a17')+C(41,46,21.5,'#d98f3f')+C(38,43,16,'#e8a955')+sc(24,17,(x: any, y: any, t: any) =>E(x,y,1.3,.7,'#fff3d0',t),41,46)+[0,1,2,3,4,5,6].map(i=>`<rect x="${66+i%3*4}" y="${32+i*5}" width="20" height="3.6" rx="1" fill="${i%2?'#f4c44f':'#e9b23a'}" transform="rotate(${50+i*17} 73 ${40+i*4})"/>`).join(''),
noodles:()=>C(50,50,28,'#c98a35')+strands('#e8b45a','#f2cb7d',60,23)+sc(12,23,(x: any, y: any, t: any) =>`<rect x="${x-4}" y="${y-1}" width="8" height="2.1" rx="1" fill="#ee7a2d" transform="rotate(${t} ${x} ${y})"/>`)+sc(14,23,(x: any, y: any) =>C(x,y,1.7,'#5da646'))+sc(7,20,(x: any, y: any, t: any) =>leaf(x,y,t,.7)),
pasta:()=>C(50,50,28,'#e5b95a')+strands('#f3d384','#e9bf62',66,24)+E(50,49,16,14,'#c43c22',15)+sc(9,11,(x: any, y: any) =>C(x,y,2.1,'#dc5a35'))+leaf(47,45,-30,1.6)+leaf(55,48,60,1.6)+sc(16,15,(x: any, y: any) =>C(x,y,.8,'#fff6df')),
salad:()=>sc(46,26,(x: any, y: any, t: any) =>leaf(x,y,t,1.9,t%3?'#6fb04f':'#a5cf6b'))+sc(9,22,(x: any, y: any) =>C(x,y,3.3,'#d8432b')+C(x-.8,y-.8,1.3,'#ef7d5e'))+`<g transform="translate(6 10) scale(.86)">${wedge(118)}${wedge(168)}</g>`,
soup:()=>C(50,50,33,'#e9e0cb')+C(50,50,30,'#d9512b')+C(47,47,24,'#e56336')+`<path d="M36 50c0-12 24-14 26 0 1 9-16 11-17 2 0-5 9-6 10-1" fill="none" stroke="#fff3dd" stroke-width="2.6" stroke-linecap="round"/>`+sc(8,22,(x: any, y: any, t: any) =>`<rect x="${x-2.4}" y="${y-2.4}" width="4.8" height="4.8" rx="1" fill="#d99a4a" transform="rotate(${t} ${x} ${y})"/>`)+leaf(58,40,40,1.3)+leaf(62,45,110,1.1),
curry:()=>rice(36,42,18,70)+C(58,55,23,'#d98f1f')+C(56,53,18,'#e9a52f')+sc(15,18,(x: any, y: any) =>C(x,y,2.7,'#f3d08a')+C(x-.7,y-.7,1,'#fff0c9'),58,55)+sc(11,18,(x: any, y: any, t: any) =>leaf(x,y,t,1.2,'#3f8a3e'),58,55),
flamm:()=>C(50,50,32,'#b9732c')+C(50,50,30.5,'#e3a95a')+C(50,50,27,'#fbf0d8')+sc(18,23,(x: any, y: any, t: any) =>leaf(x,y,t,1.3,'#3f8a3e'))+sc(12,23,(x: any, y: any) =>C(x,y,2.6,'none','stroke="#b45a7c" stroke-width="1"')),
bolo:()=>C(50,50,28,'#e5b95a')+strands('#f3d384','#e9bf62',66,24)+E(50,49,17,15,'#7d2e1a',15)+sc(34,13,(x: any, y: any) =>C(x,y,1.8,x%2>1?'#a34726':'#93391f'))+leaf(50,46,20,1.6)};

const SCHALE =
  '<ellipse cx="52" cy="55" rx="47" ry="46" fill="#0b2417" opacity=".22"/>' +
  C(50, 50, 46, '#fffdf7') +
  C(50, 50, 46, 'none', 'stroke="#ddd3bd" stroke-width="1"') +
  C(50, 50, 37, '#f4ecdb') +
  C(49, 49, 36, '#fffaf0');

export const PLATE_KEYS = Object.keys(F);

/** Ein Teller als vollstaendiges SVG (selbsttragend, ohne <use>). */
export function plate(key: string): string {
  const i = Math.max(PLATE_KEYS.indexOf(key), 0);
  sd = 77 + i * 911;
  const zeichnung = (F[key] ?? F[PLATE_KEYS[0]])();
  // width/height 100 %: der Teller folgt dem Container, nicht umgekehrt.
  return `<svg viewBox="0 0 100 100" width="100%" height="100%" aria-hidden="true" focusable="false">${SCHALE}${zeichnung}</svg>`;
}

/** Der grosse Topf fuer die Szenen. */
export function pot(): string {
  sd = 5;
  return (
    `<svg viewBox="0 0 100 100" aria-hidden="true" focusable="false">` +
    '<ellipse cx="53" cy="57" rx="42" ry="41" fill="#0b2417" opacity=".22"/>' +
    '<rect x="1" y="42" width="98" height="16" rx="7" fill="#a83f22"/>' +
    '<rect x="6" y="47" width="88" height="6" rx="3" fill="#7f2c16"/>' +
    C(50, 50, 42, '#c75331') +
    C(50, 50, 38, '#8a3219') +
    stew(50, 51, 36, 1.4) +
    '<path d="M57 40 92 6" stroke="#8f5a2a" stroke-width="5" stroke-linecap="round"/>' +
    '<path d="M57 40 92 6" stroke="#c98a4a" stroke-width="2.4" stroke-linecap="round"/>' +
    E(55, 43, 8, 5.5, '#b0733a', -44) +
    `</svg>`
  );
}
