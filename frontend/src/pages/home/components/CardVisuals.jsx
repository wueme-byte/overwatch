import { pepePaths, capPaths, bunnyPaths } from '../../../assets/giftPaths'

// Картинки карточек главной: Search и Themes (у Equipment — EquipmentVisual.jsx). Вынесены из index.jsx, чтобы
// данные карточек читались отдельно от рисунков (аудит, шаг 14, 09.12.2026).

export function SearchVisual() {
  return (
    <div style={{ position: 'absolute', inset: 0, overflow: 'hidden' }}>
      <div style={{
        position: 'absolute', inset: 0,
        background: 'radial-gradient(ellipse at 50% 30%, rgba(109,40,217,0.35) 0%, transparent 70%)',
      }}/>

      {/* search results preview */}
      <svg style={{ position: 'absolute', inset: 0, width: '100%', height: '100%' }}
        viewBox="0 0 240 180" preserveAspectRatio="xMidYMid meet" style={{transform:'scale(0.82)', transformOrigin:'center top'}}>
        {/* card container */}
        <rect x="20" y="12" width="200" height="110" rx="12"
          fill="rgba(15,5,40,0.6)" stroke="rgba(139,92,246,0.15)" strokeWidth="1"/>

        {/* header row */}
        <rect x="32" y="22" width="60" height="6" rx="3" fill="rgba(167,139,250,0.25)"/>
        <rect x="100" y="22" width="40" height="6" rx="3" fill="rgba(167,139,250,0.12)"/>
        <rect x="170" y="22" width="36" height="6" rx="3" fill="rgba(167,139,250,0.12)"/>

        {/* divider */}
        <line x1="32" y1="36" x2="208" y2="36" stroke="rgba(139,92,246,0.1)" strokeWidth="0.8"/>

        {/* row 1 — highlighted (best match) */}
        <rect x="20" y="38" width="200" height="24" rx="0"
          fill="rgba(109,40,217,0.2)">
          <animate attributeName="opacity" values="0.8;1;0.8" dur="2.5s" repeatCount="indefinite"/>
        </rect>
        <rect x="20" y="38" width="200" height="24" rx="0"
          fill="none" stroke="rgba(167,139,250,0.2)" strokeWidth="0"/>
        {/* left dot — active */}
        <circle cx="32" cy="50" r="3.5" fill="#a78bfa">
          <animate attributeName="opacity" values="1;0.5;1" dur="2.5s" repeatCount="indefinite"/>
        </circle>
        <rect x="42" y="46" width="55" height="5" rx="2.5" fill="rgba(221,214,254,0.8)"/>
        <rect x="42" y="53" width="30" height="3.5" rx="1.8" fill="rgba(167,139,250,0.4)"/>
        <rect x="162" y="47" width="46" height="7" rx="3.5" fill="rgba(167,139,250,0.7)"/>

        {/* row 2 */}
        <circle cx="32" cy="74" r="2.5" fill="rgba(139,92,246,0.3)"/>
        <rect x="42" y="70" width="45" height="4.5" rx="2" fill="rgba(255,255,255,0.15)"/>
        <rect x="42" y="76" width="28" height="3" rx="1.5" fill="rgba(255,255,255,0.07)"/>
        <rect x="168" y="71" width="38" height="6" rx="3" fill="rgba(255,255,255,0.1)"/>

        {/* row 3 */}
        <circle cx="32" cy="98" r="2.5" fill="rgba(139,92,246,0.3)"/>
        <rect x="42" y="94" width="50" height="4.5" rx="2" fill="rgba(255,255,255,0.12)"/>
        <rect x="42" y="100" width="22" height="3" rx="1.5" fill="rgba(255,255,255,0.06)"/>
        <rect x="165" y="95" width="42" height="6" rx="3" fill="rgba(255,255,255,0.08)"/>

        {/* dividers between rows */}
        <line x1="32" y1="62" x2="208" y2="62" stroke="rgba(139,92,246,0.07)" strokeWidth="0.6"/>
        <line x1="32" y1="86" x2="208" y2="86" stroke="rgba(139,92,246,0.07)" strokeWidth="0.6"/>

        {/* "best price" badge on row 1 */}
        <rect x="104" y="43" width="48" height="13" rx="4"
          fill="rgba(109,40,217,0.5)" stroke="rgba(167,139,250,0.4)" strokeWidth="0.8">
          <animate attributeName="opacity" values="0.9;0.5;0.9" dur="2.5s" repeatCount="indefinite"/>
        </rect>
        <text x="128" y="52.5" textAnchor="middle" fontSize="6.5"
          fill="#ddd6fe" fontFamily="system-ui" fontWeight="600" letterSpacing="0.3">
          BEST PRICE
        </text>
      </svg>
    </div>
  )
}

export function ThemesVisual() {
  return (
    <svg width="100%" height="55%" viewBox="0 0 240 140" preserveAspectRatio="xMidYMid meet" style={{position:'absolute', top:0, left:0}}>
      <defs>
      </defs>

      {/* connections */}
      {[
        [40,30,120,20],[120,20,200,40],[40,30,60,90],[120,20,140,75],
        [200,40,210,100],[60,90,140,75],[140,75,210,100],[60,90,90,120],
        [140,75,170,125],[90,120,170,125],[30,115,60,90]
      ].map(([x1,y1,x2,y2],i)=>(
        <line key={i} x1={x1} y1={y1} x2={x2} y2={y2}
          stroke="rgba(56,189,248,0.15)" strokeWidth="0.8"/>
      ))}

      {/* on-path nodes */}
      {[
        { cx:120, cy:20,  t:1.06 },
        { cx:210, cy:100, t:2.94 },
        { cx:90,  cy:120, t:4.61 },
        { cx:60,  cy:90,  t:5.17 },
      ].map((n,i)=>(
        <g key={i}>
          {/* base dot */}
          <circle cx={n.cx} cy={n.cy} r="2" fill="#38bdf8" opacity="0.4">
            <animate attributeName="opacity" values="0.4;1;0.4" keyTimes="0;0.06;1" dur="6s" begin={`${n.t}s`} repeatCount="indefinite"/>
            <animate attributeName="fill" values="#38bdf8;#e0f2fe;#38bdf8" keyTimes="0;0.06;1" dur="6s" begin={`${n.t}s`} repeatCount="indefinite"/>
          </circle>
          {/* expanding ring — без фильтров */}
          <circle cx={n.cx} cy={n.cy} r="2" fill="none" stroke="#7dd3fc" strokeWidth="0.8" opacity="0">
            <animate attributeName="r"       values="2;10;10"  keyTimes="0;0.12;1" dur="6s" begin={`${n.t}s`} repeatCount="indefinite"/>
            <animate attributeName="opacity" values="0;0.6;0"  keyTimes="0;0.04;0.2" dur="6s" begin={`${n.t}s`} repeatCount="indefinite"/>
          </circle>
        </g>
      ))}

      {/* off-path nodes */}
      <circle cx="140" cy="75" r="2" fill="#38bdf8" opacity="0.3">
        <animate attributeName="opacity" values="0.3;0.6;0.3" dur="4s" repeatCount="indefinite"/>
      </circle>
      <circle cx="30" cy="115" r="2" fill="#38bdf8" opacity="0.3">
        <animate attributeName="opacity" values="0.3;0.6;0.3" dur="3s" repeatCount="indefinite"/>
      </circle>

      {/* dot at (40,30) — скрывается когда появляется bunny (t=0/6s, начало петли) */}
      <circle cx="40" cy="30" r="2" fill="#38bdf8" opacity="0.4">
        <animate attributeName="opacity" values="0;0.4;0.4;1"
          keyTimes="0;0.083;0.167;1" dur="6s" repeatCount="indefinite"/>
      </circle>
      {/* expanding ring at (40,30) */}
      <circle cx="40" cy="30" r="2" fill="none" stroke="#7dd3fc" strokeWidth="0.8" opacity="0">
        <animate attributeName="r"       values="2;10;10"  keyTimes="0;0.12;1" dur="6s" begin="0s" repeatCount="indefinite"/>
        <animate attributeName="opacity" values="0;0.6;0"  keyTimes="0;0.04;0.2" dur="6s" begin="0s" repeatCount="indefinite"/>
      </circle>

      {/* bunny silhouette — появляется когда лупа в (40,30) при t=0/6s */}
      <g transform="translate(40,30) scale(0.021) translate(-1028,-574)" fill="#38bdf8" opacity="0">
        <animate attributeName="opacity" values="0.9;0.9;0;0"
          keyTimes="0;0.083;0.167;1" dur="6s" repeatCount="indefinite"/>
        {bunnyPaths.map((d,i) => <path key={i} d={d}/>)}
      </g>

      {/* dot at (200,40) — скрывается когда лупа проходит и появляется силуэт */}
      <circle cx="200" cy="40" r="2" fill="#38bdf8" opacity="0.4">
        <animate attributeName="opacity" values="0.4;0.4;0;0;0.4;0.4"
          keyTimes="0;0.317;0.383;0.617;0.733;1" dur="6s" repeatCount="indefinite"/>
      </circle>
      {/* expanding ring at (200,40) */}
      <circle cx="200" cy="40" r="2" fill="none" stroke="#7dd3fc" strokeWidth="0.8" opacity="0">
        <animate attributeName="r"       values="2;10;10"  keyTimes="0;0.12;1" dur="6s" begin="2.14s" repeatCount="indefinite"/>
        <animate attributeName="opacity" values="0;0.6;0"  keyTimes="0;0.04;0.2" dur="6s" begin="2.14s" repeatCount="indefinite"/>
      </circle>

      {/* gift silhouette — появляется когда лупа проходит через (200,40) в t=2.14s */}
      <g transform="translate(200,40) scale(0.044) translate(-590,-414)" fill="#38bdf8" opacity="0">
        <animate attributeName="opacity" values="0;0;0.9;0.9;0;0"
          keyTimes="0;0.317;0.383;0.617;0.733;1" dur="6s" repeatCount="indefinite"/>
        {pepePaths.map((d,i) => <path key={i} d={d}/>)}
      </g>

      {/* dot at (170,125) — скрывается когда появляется cigar */}
      <circle cx="170" cy="125" r="2" fill="#38bdf8" opacity="0.4">
        <animate attributeName="opacity" values="0.4;0.4;0;0;0.4;0.4"
          keyTimes="0;0.593;0.627;0.793;0.860;1" dur="6s" repeatCount="indefinite"/>
      </circle>
      {/* expanding ring at (170,125) */}
      <circle cx="170" cy="125" r="2" fill="none" stroke="#7dd3fc" strokeWidth="0.8" opacity="0">
        <animate attributeName="r"       values="2;10;10"  keyTimes="0;0.12;1" dur="6s" begin="3.56s" repeatCount="indefinite"/>
        <animate attributeName="opacity" values="0;0.6;0"  keyTimes="0;0.04;0.2" dur="6s" begin="3.56s" repeatCount="indefinite"/>
      </circle>

      {/* cigar silhouette — появляется когда лупа проходит через (170,125) в t=3.56s */}
      <g transform="translate(170,125) scale(0.024) translate(-1022,-516)" fill="#38bdf8" opacity="0">
        <animate attributeName="opacity" values="0;0;0.9;0.9;0;0"
          keyTimes="0;0.593;0.627;0.793;0.860;1" dur="6s" repeatCount="indefinite"/>
        {capPaths.map((d,i) => <path key={i} d={d}/>)}
      </g>

      {/* magnifying glass — минималистичный, в тон карточки */}
      <g opacity="0.45">
        <animateMotion
          path="M40,30 L120,20 L200,40 L210,100 L170,125 L90,120 L60,90 L40,30"
          dur="6s" repeatCount="indefinite"/>
        <circle cx="0" cy="0" r="5" fill="none" stroke="#7dd3fc" strokeWidth="0.9"/>
        <line x1="3.5" y1="3.5" x2="6.5" y2="6.5" stroke="#7dd3fc" strokeWidth="0.9" strokeLinecap="round"/>
      </g>
    </svg>
  )
}
